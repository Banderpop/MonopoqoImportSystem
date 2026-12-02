# SPDX-License-Identifier: GPL-3.0-or-later
"""Localhost bridge that receives order manifests from the Edge extension."""

from __future__ import annotations

import hmac
import json
import queue
import re
import secrets
import shutil
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSION = "0.2.0"
MAX_BODY = 8 * 1024 * 1024
MAX_UPLOAD = 1024 * 1024 * 1024
MAX_FILES = 500

_state_lock = threading.Lock()
_state = {
    "running": False,
    "port": 0,
    "status": "idle",
    "order": "",
    "message": "",
    "models": 0,
    "images": 0,
    "collection": "",
    "upload_status": "idle",
    "upload_file": "",
    "upload_message": "",
    "updated": 0.0,
}


def get_state():
    with _state_lock:
        return dict(_state)


def set_state(**values):
    with _state_lock:
        _state.update(values)
        _state["updated"] = time.time()


def _safe_name(value: str, fallback: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value or ""))
    value = re.sub(r"_+", "_", value).strip("._-")
    return value[:120] or fallback


class BridgeServer:
    def __init__(self, port: int, token: str):
        self.port = int(port)
        self.token = token
        self.jobs: queue.Queue = queue.Queue()
        self._uploads = {}
        self._uploads_lock = threading.Lock()
        self._httpd = None
        self._thread = None

    @property
    def running(self) -> bool:
        return self._httpd is not None

    def start(self):
        if self.running:
            return
        handler = _make_handler(self)
        self._httpd = ThreadingHTTPServer(("127.0.0.1", self.port), handler)
        self._httpd.daemon_threads = True
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            name="monopoqo-bridge",
            daemon=True,
        )
        self._thread.start()
        set_state(
            running=True,
            port=self.port,
            status="ready",
            message="Bridge is listening",
            order="",
        )

    def stop(self):
        httpd = self._httpd
        self._httpd = None
        if httpd is not None:
            try:
                httpd.shutdown()
                httpd.server_close()
            except Exception:
                pass
        set_state(running=False, status="stopped", message="Bridge stopped")

    def health(self):
        data = get_state()
        data.update({"ok": True, "version": VERSION})
        return data

    def submit(self, payload):
        order_number = str(payload.get("order_number") or "").strip()
        order_id = payload.get("order_id")
        items = payload.get("items")
        if not order_number:
            raise ValueError("Missing order_number")
        if not isinstance(items, list) or not items:
            raise ValueError("No order items in payload")
        if len(items) > 100:
            raise ValueError("Too many order items")
        token = self.token

        job_id = secrets.token_hex(4)
        self._set_state(
            status="downloading",
            order=order_number,
            message="Downloading order files...",
            models=0,
            images=0,
            collection="",
        )
        thread = threading.Thread(
            target=self._prepare,
            args=(job_id, order_number, order_id, items, token),
            name=f"monopoqo-download-{job_id}",
            daemon=True,
        )
        thread.start()
        return job_id

    def _set_state(self, **values):
        set_state(**values)

    def submit_upload(self, order_id, item_id, file_name, data):
        if not order_id or not item_id:
            raise ValueError("Missing order_id or item_id")
        if not file_name:
            raise ValueError("Missing file_name")
        if not data:
            raise ValueError("Uploaded file is empty")
        upload_id = secrets.token_hex(4)
        upload_dir = Path(tempfile.gettempdir()) / "monopoqo_bridge" / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        safe_name = _safe_name(Path(str(file_name)).stem, "model") + ".obj"
        path = upload_dir / f"{upload_id}_{safe_name}"
        path.write_bytes(data)
        with self._uploads_lock:
            self._uploads[upload_id] = {
                "id": upload_id,
                "order_id": order_id,
                "item_id": item_id,
                "file_name": file_name,
                "path": str(path),
                "created": time.time(),
            }
        self._set_state(
            upload_status="pending",
            upload_file=str(file_name),
            upload_message="Waiting for the Edge extension to upload...",
        )
        return upload_id

    def pending_uploads(self):
        with self._uploads_lock:
            uploads = list(self._uploads.values())
        uploads.sort(key=lambda item: item["created"])
        return [
            {
                "id": item["id"],
                "order_id": item["order_id"],
                "item_id": item["item_id"],
                "file_name": item["file_name"],
            }
            for item in uploads
        ]

    def get_upload(self, upload_id):
        with self._uploads_lock:
            item = self._uploads.get(upload_id)
            return dict(item) if item else None

    def complete_upload(self, upload_id, success, message=""):
        with self._uploads_lock:
            item = self._uploads.pop(upload_id, None)
        if item is None:
            return False
        path = Path(item.get("path", ""))
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        if success:
            self._set_state(
                upload_status="done",
                upload_file=item["file_name"],
                upload_message=message or "Uploaded to Monopoqo",
            )
        else:
            self._set_state(
                upload_status="error",
                upload_file=item["file_name"],
                upload_message=message or "Upload failed",
            )
        return True

    def _prepare(self, job_id, order_number, order_id, items, token):
        try:
            staging = Path(tempfile.gettempdir()) / "monopoqo_bridge" / f"{_safe_name(order_number, 'order')}_{job_id}"
            staging.mkdir(parents=True, exist_ok=True)

            prepared_items = []
            model_count = 0
            image_count = 0
            for item_index, item in enumerate(items, start=1):
                if not isinstance(item, dict):
                    continue
                item_id = item.get("id")
                models = item.get("models") or []
                images = item.get("images") or []
                if not isinstance(models, list) or not isinstance(images, list):
                    continue

                prepared_models = []
                for file_index, file_info in enumerate(models, start=1):
                    prepared_models.append(
                        self._download_entry(
                            file_info,
                            staging,
                            f"model_{item_index:02d}_{file_index:02d}",
                            token,
                            item_id,
                            "model",
                        )
                    )
                    model_count += 1

                prepared_images = []
                for file_index, file_info in enumerate(images, start=1):
                    if image_count >= MAX_FILES:
                        break
                    prepared_images.append(
                        self._download_entry(
                            file_info,
                            staging,
                            f"image_{item_index:02d}_{file_index:02d}",
                            token,
                            item_id,
                            "image",
                        )
                    )
                    image_count += 1

                prepared_items.append(
                    {
                        "id": item_id,
                        "product_name": item.get("product_name") or "",
                        "models": prepared_models,
                        "images": prepared_images,
                    }
                )
                self._set_state(
                    models=model_count,
                    images=image_count,
                    message=f"Downloaded {model_count} model(s), {image_count} image(s)",
                )

            if not any(item["models"] for item in prepared_items):
                raise RuntimeError("No selected white-model files were found in this order")

            job = {
                "job_id": job_id,
                "order_number": order_number,
                "order_id": order_id,
                "staging": str(staging),
                "items": prepared_items,
            }
            self._set_state(
                status="queued",
                models=model_count,
                images=image_count,
                message="Waiting for Blender to import...",
            )
            self.jobs.put(job)
        except Exception as exc:
            self._set_state(
                status="error",
                order=order_number,
                message=f"{type(exc).__name__}: {exc}",
            )

    def _download_entry(self, file_info, staging, prefix, token, item_id, kind):
        if not isinstance(file_info, dict):
            raise ValueError(f"Invalid {kind} entry")
        file_id = file_info.get("file_id") or file_info.get("id")
        file_name = (
            file_info.get("file_name")
            or file_info.get("original_file_name")
            or f"{kind}-{file_id or prefix}"
        )
        suffix = Path(str(file_name)).suffix
        safe = _safe_name(Path(str(file_name)).stem, prefix) + suffix
        destination = staging / f"{prefix}_{safe}"
        download_url = str(file_info.get("download_url") or "").strip()
        fallback_url = str(file_info.get("fallback_url") or "").strip()
        if not download_url:
            raise ValueError(f"Missing download URL for {file_name}")
        self._download(download_url, destination, token, fallback_url)
        if not destination.is_file() or destination.stat().st_size == 0:
            raise RuntimeError(f"Downloaded file is empty: {file_name}")
        return {
            "file_id": file_id,
            "file_name": str(file_name),
            "path": str(destination),
            "item_id": item_id,
        }

    def _download(self, url, destination, token, fallback_url=""):
        candidates = [url]
        if fallback_url and fallback_url != url:
            candidates.append(fallback_url)
        last_error = None
        for candidate in candidates:
            try:
                self._download_one(candidate, destination, token)
                return
            except Exception as exc:
                last_error = exc
                try:
                    Path(destination).unlink(missing_ok=True)
                except OSError:
                    pass
        raise last_error or RuntimeError("Download failed")

    def _download_one(self, url, destination, token):
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            raise ValueError(f"Unsupported download URL: {url[:80]}")
        headers = {"User-Agent": "Monopoqo-Blender-Bridge/0.1"}
        api_host = parsed.hostname in {"alb.monopoqo.com", "order.monopoqo.com"}
        if token and api_host:
            if parsed.path.endswith("/download"):
                # The admin download endpoint accepts the token in the query
                # string; this also survives CDN redirects without forwarding
                # the Authorization header to third-party storage.
                if "token=" not in parsed.query:
                    separator = "&" if parsed.query else "?"
                    url = f"{url}{separator}token={urllib.parse.quote(token)}"
            else:
                headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=180) as response:
            if response.status >= 400:
                raise RuntimeError(f"Download failed with HTTP {response.status}")
            with open(destination, "wb") as handle:
                shutil.copyfileobj(response, handle)


def _make_handler(bridge: BridgeServer):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"MonopoqoBridge/{VERSION}"

        def log_message(self, fmt, *args):
            # Keep the Blender console clean; errors are reported in the panel.
            return

        def _cors(self):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Bridge-Token")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Private-Network", "true")

        def _json(self, status, payload):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self._cors()
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            self.send_response(204)
            self._cors()
            self.end_headers()

        def _authorized(self):
            supplied = self.headers.get("X-Bridge-Token") or ""
            return hmac.compare_digest(str(supplied), bridge.token)

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path in {"/api/health", "/health"}:
                self._json(200, bridge.health())
                return
            if not self._authorized():
                self._json(403, {"ok": False, "error": "Invalid bridge token"})
                return
            if parsed.path == "/api/uploads/pending":
                self._json(200, {"ok": True, "uploads": bridge.pending_uploads()})
                return
            if parsed.path.startswith("/api/uploads/") and parsed.path.endswith("/file"):
                upload_id = parsed.path.split("/")[3]
                item = bridge.get_upload(upload_id)
                if item is None:
                    self._json(404, {"ok": False, "error": "Upload not found"})
                    return
                try:
                    data = Path(item["path"]).read_bytes()
                except OSError as exc:
                    self._json(500, {"ok": False, "error": str(exc)})
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Content-Disposition", f'inline; filename="{item["id"]}.obj"')
                self._cors()
                self.end_headers()
                self.wfile.write(data)
                return
            self._json(404, {"ok": False, "error": "Not found"})

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            query = urllib.parse.parse_qs(parsed.query)
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                self._json(400, {"ok": False, "error": "Invalid Content-Length"})
                return

            if parsed.path == "/api/upload":
                if not self._authorized():
                    self._json(403, {"ok": False, "error": "Invalid bridge token"})
                    return
                if length <= 0 or length > MAX_UPLOAD:
                    self._json(413, {"ok": False, "error": "Upload is too large"})
                    return
                try:
                    data = self.rfile.read(length)
                    order_id = query.get("order_id", [""])[0]
                    item_id = query.get("item_id", [""])[0]
                    file_name = query.get("file_name", [""])[0]
                    upload_id = bridge.submit_upload(order_id, item_id, file_name, data)
                except Exception as exc:
                    self._json(400, {"ok": False, "error": str(exc)})
                    return
                self._json(202, {"ok": True, "upload_id": upload_id})
                return

            if parsed.path.startswith("/api/uploads/") and parsed.path.endswith("/complete"):
                if not self._authorized():
                    self._json(403, {"ok": False, "error": "Invalid bridge token"})
                    return
                upload_id = parsed.path.split("/")[3]
                if length <= 0 or length > MAX_BODY:
                    self._json(413, {"ok": False, "error": "Invalid completion body"})
                    return
                try:
                    payload = json.loads(self.rfile.read(length).decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    self._json(400, {"ok": False, "error": f"Invalid JSON: {exc}"})
                    return
                success = bool(payload.get("success"))
                message = str(payload.get("message") or "")
                if not bridge.complete_upload(upload_id, success, message):
                    self._json(404, {"ok": False, "error": "Upload not found"})
                    return
                self._json(200, {"ok": True})
                return

            if parsed.path != "/api/import":
                self._json(404, {"ok": False, "error": "Not found"})
                return
            if length <= 0 or length > MAX_BODY:
                self._json(413, {"ok": False, "error": "Request body is too large"})
                return
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._json(400, {"ok": False, "error": f"Invalid JSON: {exc}"})
                return

            header_token = self.headers.get("X-Bridge-Token") or ""
            payload_token = payload.get("token") if isinstance(payload, dict) else ""
            supplied = header_token or payload_token or ""
            if not hmac.compare_digest(str(supplied), bridge.token):
                self._json(403, {"ok": False, "error": "Invalid bridge token"})
                return

            try:
                job_id = bridge.submit(payload)
            except PermissionError:
                self._json(403, {"ok": False, "error": "Invalid bridge token"})
                return
            except Exception as exc:
                self._json(400, {"ok": False, "error": str(exc)})
                return

            self._json(202, {"ok": True, "job_id": job_id, "message": "Import job queued"})

    return Handler
