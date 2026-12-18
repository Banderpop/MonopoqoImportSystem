# SPDX-License-Identifier: GPL-3.0-or-later
"""Monopoqo Hub A - local transfer service for the Edge extension and Blender."""

from __future__ import annotations

import glob
import http.client
import json
import ssl
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

API_BASE = os.environ.get(
    "MONOPOQO_API_BASE", "https://alb.monopoqo.com:3003/api/admin"
)
PORT = int(os.environ.get("MONOPOQO_HUB_PORT", "8790"))
ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "hub_config.json"
LOG_PATH = ROOT / "hub.log"
DASHBOARD = ROOT / "dashboard.html"
PUBLIC_BRIDGE = Path(
    os.environ.get("PUBLIC", r"C:\Users\Public")
) / "Documents" / "MonopoqoHub"
ZBRUSH_PLUGIN_NAME = "MonopoqoImport.zsc"

logging.basicConfig(
    filename=str(LOG_PATH),
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    encoding="utf-8",
)
log = logging.getLogger("monopoqo-hub")

CONFIG = {"root_dir": "", "port": PORT, "zbrush_exe": ""}
JOBS = {}
JOBS_LOCK = threading.Lock()
JOBS_PATH = ROOT / "hub_jobs.json"
BLENDER = {"last_seen": 0.0, "version": "", "source": ""}
BLENDER_LOCK = threading.Lock()
SESSION = {"token": "", "updated": 0.0}
SESSION_LOCK = threading.Lock()
TOKEN_TTL = 8 * 60 * 60


def load_config():
    if CONFIG_PATH.is_file():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            CONFIG["root_dir"] = str(data.get("root_dir") or "")
            CONFIG["port"] = int(data.get("port") or PORT)
            CONFIG["zbrush_exe"] = str(data.get("zbrush_exe") or "")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            log.warning("config load failed: %s", exc)
    return CONFIG


def save_config():
    CONFIG_PATH.write_text(json.dumps(CONFIG, ensure_ascii=False, indent=2), encoding="utf-8")


def blender_online():
    with BLENDER_LOCK:
        return time.time() - float(BLENDER.get("last_seen") or 0) < 6.0


def find_zbrush():
    configured = str(CONFIG.get("zbrush_exe") or "").strip()
    candidates = [
        configured,
        r"D:\zbrush\ZBrush.exe",
        r"C:\Program Files\Pixologic\ZBrush 2022\ZBrush.exe",
        r"C:\Program Files\Maxon ZBrush 2022\ZBrush.exe",
        r"C:\Program Files\Pixologic\ZBrush 2021\ZBrush.exe",
        r"C:\Program Files\Maxon ZBrush 2021\ZBrush.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    for pattern in (
        r"C:\Program Files\Pixologic\ZBrush*\ZBrush.exe",
        r"C:\Program Files\Maxon ZBrush*\ZBrush.exe",
        r"D:\zbrush\ZBrush.exe",
    ):
        for candidate in glob.glob(pattern):
            if Path(candidate).is_file():
                return Path(candidate)
    return None


def zbrush_plugin_path(zbrush_exe):
    if not zbrush_exe:
        return None
    return Path(zbrush_exe).parent / "ZStartup" / "ZPlugs64" / ZBRUSH_PLUGIN_NAME


def zbrush_ready():
    exe = find_zbrush()
    plugin = zbrush_plugin_path(exe)
    return exe, plugin if plugin and plugin.is_file() else None


def touch_blender(source="", version=""):
    with BLENDER_LOCK:
        BLENDER["last_seen"] = time.time()
        if source:
            BLENDER["source"] = source
        if version:
            BLENDER["version"] = version


def remember_token(token):
    token = str(token or "")
    if not token or token == "null":
        return
    with SESSION_LOCK:
        SESSION["token"] = token
        SESSION["updated"] = time.time()


def cached_token():
    with SESSION_LOCK:
        if not SESSION["token"]:
            return ""
        if time.time() - SESSION["updated"] > TOKEN_TTL:
            return ""
        return SESSION["token"]


def safe_name(value, fallback="order"):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", str(value or ""))
    value = re.sub(r"\s+", " ", value).strip(" .")
    return value[:160] or fallback


def json_response(handler, status, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler._cors()
    handler.end_headers()
    handler.wfile.write(body)


def read_json(handler):
    length = int(handler.headers.get("Content-Length") or 0)
    if length <= 0 or length > 4 * 1024 * 1024:
        raise ValueError("Invalid request body")
    return json.loads(handler.rfile.read(length).decode("utf-8"))


def is_transient_error(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in {429, 500, 502, 503, 504}
    return isinstance(
        exc,
        (
            urllib.error.URLError,
            TimeoutError,
            ConnectionError,
            ssl.SSLError,
            http.client.HTTPException,
            EOFError,
        ),
    )


def api_get(path, token, timeout=60):
    last_error = None
    for attempt in range(3):
        request = urllib.request.Request(
            API_BASE + path,
            headers={
                "Authorization": f"Bearer {token}",
                "User-Agent": "Monopoqo-Hub/1.0",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                text = response.read().decode("utf-8")
            data = json.loads(text)
            return data.get("data", data)
        except urllib.error.HTTPError as exc:
            last_error = exc
            if not is_transient_error(exc) or attempt == 2:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, ssl.SSLError,
                http.client.HTTPException, EOFError, json.JSONDecodeError) as exc:
            last_error = exc
            if attempt == 2:
                raise
        log.warning(
            "api_get retry %s/3 path=%s error=%s",
            attempt + 1,
            path,
            last_error,
        )
        time.sleep(0.6 * (attempt + 1))
    raise last_error


def file_download_url(order_id, item_id, file):
    direct = file.get("file_url") or file.get("file_path") or file.get("url")
    if direct and re.match(r"^https?://", str(direct), re.I):
        primary = str(direct)
    else:
        primary = ""
    api_url = ""
    file_id = file.get("file_id") or file.get("id")
    if file_id is not None:
        if file.get("_source") == "production":
            api_url = (
                f"{API_BASE}/orders/{order_id}/items/{item_id}/"
                f"production-files/{file_id}/download"
            )
        else:
            api_url = f"{API_BASE}/orders/{order_id}/items/{item_id}/files/{file_id}/download"
    return primary or api_url, api_url


def file_sort_key(file):
    """Sort production files whose ids look like 'production-mesh-123'."""
    raw_id = str(file.get("id") or file.get("file_id") or "")
    digits = re.sub(r"\D+", "", raw_id)
    return (
        str(file.get("created_at") or ""),
        int(digits) if digits else 0,
        raw_id,
    )


def download_file(url, token, destination):
    parsed = urllib.parse.urlparse(url)
    headers = {"User-Agent": "Monopoqo-Hub/1.0"}
    if parsed.hostname in {"alb.monopoqo.com", "order.monopoqo.com"}:
        headers["Authorization"] = f"Bearer {token}"
    if parsed.path.endswith("/download") and "token=" not in parsed.query:
        separator = "&" if parsed.query else "?"
        url = f"{url}{separator}token={urllib.parse.quote(token)}"
    request = urllib.request.Request(url, headers=headers)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(request, timeout=180) as response:
        with open(destination, "wb") as handle:
            shutil.copyfileobj(response, handle)
    if destination.stat().st_size == 0:
        raise RuntimeError(f"empty download: {destination.name}")


def validate_zip(path):
    with zipfile.ZipFile(path) as archive:
        names = [
            name.replace("\\", "/")
            for name in archive.namelist()
            if not name.endswith("/")
        ]
        obj = [name for name in names if name.lower().endswith(".obj")]
        mtl = [name for name in names if name.lower().endswith(".mtl")]
        image = [
            name
            for name in names
            if name.lower().endswith((".jpg", ".jpeg", ".png"))
        ]
        if len(obj) != 1 or len(mtl) != 1 or len(image) != 1:
            raise RuntimeError(
                f"ZIP must contain exactly one OBJ, one MTL and one JPG/PNG; found {names}"
            )
    return obj[0], mtl[0], image[0]


def extract_zip(path, target):
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            if member.is_dir():
                continue
            name = member.filename.replace("\\", "/")
            if name.startswith("/") or ".." in name.split("/"):
                raise RuntimeError(f"unsafe ZIP path: {name}")
            destination = target / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, open(destination, "wb") as handle:
                shutil.copyfileobj(source, handle)


def prepare_order_dir(root, name, preserve=("_zbrush",)):
    """Replace an existing order folder while keeping destination folders."""
    order_dir = Path(root) / name
    if order_dir.exists():
        for child in order_dir.iterdir():
            if child.name in preserve:
                continue
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
    else:
        order_dir.mkdir(parents=True, exist_ok=True)
    return order_dir


def unique_order_dir(root, name):
    candidate = Path(root) / name
    if not candidate.exists():
        return candidate, 1
    index = 2
    while (Path(root) / f"{name} ({index})").exists():
        index += 1
    return Path(root) / f"{name} ({index})", index


def save_jobs():
    with JOBS_LOCK:
        jobs = sorted(JOBS.values(), key=lambda item: item.get("created", 0), reverse=True)[:100]
        snapshot = json.loads(json.dumps(jobs, ensure_ascii=False))
    try:
        temp = JOBS_PATH.with_suffix(".tmp")
        temp.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(JOBS_PATH)
    except Exception:
        log.exception("could not persist jobs")


def load_jobs():
    if not JOBS_PATH.is_file():
        return
    try:
        jobs = json.loads(JOBS_PATH.read_text(encoding="utf-8"))
    except Exception:
        log.exception("could not load jobs")
        return
    if not isinstance(jobs, list):
        return
    with JOBS_LOCK:
        for job in jobs:
            if not isinstance(job, dict) or not job.get("id"):
                continue
            if job.get("status") in {"downloading", "queued", "delivering"}:
                job["status"] = "error"
                job["message"] = "Hub 重启，任务中断；请在 Edge 重新发起"
            JOBS[job["id"]] = job


def update_job(job_id, **values):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job:
            job.update(values)
    save_jobs()


def is_zbrush_model_file(file):
    name = (
        file.get("original_file_name")
        or file.get("file_name")
        or file.get("stored_filename")
        or ""
    )
    return Path(str(name)).suffix.lower() == ".obj"


def collect_order_models(order_id, token, destination="blender"):
    started = time.time()
    order = api_get(f"/orders/{order_id}", token, timeout=20)
    order_number = str(order.get("order_number") or order_id)
    items = api_get(f"/orders/{order_id}/items", token, timeout=20)
    if not isinstance(items, list):
        raise RuntimeError(f"order {order_number} items missing")

    def load_item(entry):
        item_index, item = entry
        item_id = item.get("id")
        files = []
        production = []
        errors = []
        try:
            files = api_get(
                f"/orders/{order_id}/items/{item_id}/files", token, timeout=15
            )
        except Exception as exc:
            errors.append(f"files: {exc}")
        try:
            production_url = f"/orders/{order_id}/items/{item_id}/production-files"
            if destination == "zbrush":
                production_url += "?fileType=MODIFIED_MESH"
            production = api_get(production_url, token, timeout=15)
        except Exception as exc:
            errors.append(f"production: {exc}")
        merged = []
        seen = set()
        for source, entries in (
            ("order", files),
            ("production", production if isinstance(production, list) else []),
        ):
            for file in entries:
                if not isinstance(file, dict):
                    continue
                key = file.get("id") or file.get("file_id")
                if key in seen:
                    continue
                seen.add(key)
                entry = dict(file)
                entry["_source"] = source
                if source == "production" and destination == "zbrush":
                    entry["category"] = "MODIFIED_MESH"
                    entry["file_category"] = "MODIFIED_MESH"
                merged.append(entry)
        categories = (
            {"SELECTED_MESH", "MODIFIED_MESH", "DESIGN"}
            if destination == "zbrush"
            else {
                "EXTRACTED_MODEL",
                "ORIGINAL_MODEL",
                "3D_MODEL",
                "MODIFIED_MODEL",
            }
        )
        candidates = [
            file
            for file in merged
            if str(file.get("category") or file.get("file_category") or "").upper()
            in categories
            and (destination != "zbrush" or is_zbrush_model_file(file))
        ]
        candidates.sort(key=file_sort_key)
        item_name = (
            item.get("product_name")
            or item.get("name")
            or item.get("sku")
            or item.get("item_no")
            or f"商品 {item_index}"
        )
        return {
            "item_id": item_id,
            "item_index": item_index,
            "has_files": bool(merged),
            "name": str(item_name),
            "candidates": [
                {
                    "file_id": file.get("id") or file.get("file_id"),
                    "source": file.get("_source"),
                    "category": str(
                        file.get("category") or file.get("file_category") or ""
                    ).upper(),
                    "file_name": file.get("original_file_name")
                    or file.get("file_name")
                    or str(file.get("id") or ""),
                    "created_at": file.get("created_at") or "",
                    "size": file.get("file_size")
                    or file.get("size")
                    or file.get("file_size_bytes")
                    or 0,
                }
                for file in candidates
            ],
            "error": "; ".join(errors),
        }

    workers = max(1, min(4, len(items)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        result = list(pool.map(load_item, enumerate(items, start=1)))
    import_index = 0
    for item in result:
        if item.get("has_files"):
            import_index += 1
            item["import_index"] = import_index
    multi = import_index > 1
    for item in result:
        if item.get("import_index"):
            item["import_suffix"] = (
                f"-{item['import_index']}" if multi else ""
            )
            item["import_multi"] = multi
    log.info(
        "models order=%s items=%s elapsed=%.1fs errors=%s",
        order_number,
        len(items),
        time.time() - started,
        sum(1 for item in result if item.get("error")),
    )
    return {"order_number": order_number, "items": result}


class AuthExpired(Exception):
    pass


class UploadConflict(Exception):
    pass


def modified_file_names(order_id, item_id, token):
    files = api_get(f"/orders/{order_id}/items/{item_id}/files", token)
    production = []
    try:
        production = api_get(
            f"/orders/{order_id}/items/{item_id}/production-files", token
        )
    except Exception:
        production = []
    names = []
    for entries in (files, production if isinstance(production, list) else []):
        for file in entries:
            if not isinstance(file, dict):
                continue
            category = str(
                file.get("category") or file.get("file_category") or ""
            ).upper()
            if category != "MODIFIED_MODEL":
                continue
            name = file.get("original_file_name") or file.get("file_name")
            if name:
                names.append(str(name))
    return names


def next_modified_name(base_name, existing_names):
    base = safe_name(base_name, "model")
    if base.lower().endswith(".zip"):
        base = base[:-4]
    base_zip = f"{base}.zip"
    if not existing_names:
        return base_zip
    max_prefix = 0
    for name in existing_names:
        stem = str(name)
        if stem.lower().endswith(".zip"):
            stem = stem[:-4]
        if stem == base:
            continue
        match = re.match(r"^(\d+)-(.+)$", stem)
        # Only count a numeric prefix when it wraps this exact model name.
        # Order numbers also start with digits (e.g. 1021-...), so a bare
        # ^(\d+)- match would incorrectly turn 1021 into an upload prefix.
        if match and match.group(2) == base:
            max_prefix = max(max_prefix, int(match.group(1)))
    if max_prefix == 0:
        return f"2-{base_zip}"
    return f"{max_prefix + 1}-{base_zip}"


def upload_modified_zip(order_id, item_id, zip_path, token, model_name, expected_order_number=""):
    zip_path = Path(zip_path)
    if not zip_path.is_file() or zip_path.stat().st_size == 0:
        raise RuntimeError("ZIP file not found or empty")
    validate_zip(zip_path)
    if expected_order_number:
        order = api_get(f"/orders/{order_id}", token)
        if str(order.get("order_number") or "") != str(expected_order_number):
            raise RuntimeError(
                f"Order mismatch: selected object is {expected_order_number}, "
                f"target order is {order.get('order_number')}"
            )
    items = api_get(f"/orders/{order_id}/items", token)
    if not any(str(item.get("id")) == str(item_id) for item in items):
        raise RuntimeError("Selected item does not belong to this order")

    sources = api_get(
        f"/orders/{order_id}/items/{item_id}/texture-modification-sources", token
    )
    if not isinstance(sources, list) or not sources:
        raise RuntimeError("该商品没有可用的原始模型，无法上传修改后模型")
    sources.sort(key=file_sort_key)
    source_id = sources[-1].get("id") or sources[-1].get("file_id")
    if source_id is None:
        raise RuntimeError("原始模型缺少 ID，无法建立上传绑定")

    final_name = next_modified_name(
        model_name or zip_path.stem,
        modified_file_names(order_id, item_id, token),
    )
    request_id = str(uuid.uuid4())
    file_bytes = zip_path.read_bytes()
    url = (
        f"{API_BASE}/orders/{order_id}/items/{item_id}/"
        "modified-texture-files"
    )
    last_error = None

    def upload_exists():
        try:
            return final_name in modified_file_names(order_id, item_id, token)
        except Exception:
            return False

    def success(recovered=False):
        verified = upload_exists()
        return {
            "file_name": final_name,
            "verified": verified,
            "recovered": recovered,
            "request_id": request_id,
            "size": zip_path.stat().st_size,
        }

    for attempt in range(3):
        boundary = f"----Monopoqo{uuid.uuid4().hex}"
        chunks = []
        for field, value in (
            ("category", "MODIFIED_MODEL"),
            ("userVisible", "false"),
            ("requestId", request_id),
            ("modelBindings", json.dumps([str(source_id)])),
        ):
            chunks.append(
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{field}"\r\n\r\n'
                f"{value}\r\n".encode("utf-8")
            )
        chunks.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="files"; '
                f'filename="{final_name}"\r\n'
                "Content-Type: application/zip\r\n\r\n"
            ).encode("utf-8")
        )
        chunks.append(file_bytes)
        chunks.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
        request = urllib.request.Request(
            url,
            data=b"".join(chunks),
            method="POST",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "User-Agent": "Monopoqo-Hub/1.5",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=600) as response:
                text = response.read().decode("utf-8", errors="ignore")
            try:
                payload = json.loads(text) if text else {}
            except json.JSONDecodeError:
                payload = {}
            if isinstance(payload, dict) and payload.get("success") is False:
                detail = json.dumps(payload, ensure_ascii=False)
                if upload_exists():
                    return success(recovered=True)
                raise RuntimeError(
                    payload.get("message")
                    or payload.get("error")
                    or f"Upload rejected: {detail}"
                )
            return success()
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code == 401:
                raise AuthExpired("登录已过期，请重新打开订单页面登录") from exc
            if upload_exists():
                return success(recovered=True)
            if exc.code == 409:
                final_name = next_modified_name(
                    model_name or zip_path.stem,
                    modified_file_names(order_id, item_id, token),
                )
                request_id = str(uuid.uuid4())
                if attempt < 2:
                    time.sleep(0.8)
                    continue
            if is_transient_error(exc) and attempt < 2:
                log.warning("upload retry %s/3 HTTP %s", attempt + 1, exc.code)
                time.sleep(1.0 * (attempt + 1))
                continue
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="ignore")
            except Exception:
                pass
            raise RuntimeError(f"Upload HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, ConnectionError, ssl.SSLError,
                http.client.HTTPException, EOFError) as exc:
            last_error = exc
            log.warning("upload network error attempt %s/3: %s", attempt + 1, exc)
            time.sleep(1.0 * (attempt + 1))
            if upload_exists():
                return success(recovered=True)
            if attempt < 2:
                continue
            break

    if upload_exists():
        return success(recovered=True)
    raise RuntimeError(f"Upload failed after retries: {last_error}")

def process_import(job_id, orders, token, selections=None):
    update_job(job_id, status="downloading", message="Downloading order files...")
    try:
        root = Path(CONFIG["root_dir"]).expanduser()
        if not root.is_dir():
            raise RuntimeError("Hub root folder is not configured")
        prepared_orders = []
        selection_by_item = {}
        for selection in selections or []:
            if isinstance(selection, dict) and selection.get("item_id") is not None:
                selection_by_item[str(selection["item_id"])] = selection
        for request_order in orders:
            order_id = request_order.get("orderId") or request_order.get("id")
            order_number = str(request_order.get("orderNumber") or request_order.get("number") or "").strip()
            if order_id:
                order = api_get(f"/orders/{order_id}", token)
            elif order_number:
                found = api_get(f"/orders/by-number/{urllib.parse.quote(order_number)}", token)
                order_id = found.get("id")
                if not order_id:
                    raise RuntimeError(f"order not found: {order_number}")
                order = api_get(f"/orders/{order_id}", token)
            else:
                raise RuntimeError("order id/number missing")
            order_number = str(order.get("order_number") or order_number or order_id)
            items = api_get(f"/orders/{order_id}/items", token)
            if not isinstance(items, list) or not items:
                raise RuntimeError(f"order {order_number} has no items")

            order_dir = prepare_order_dir(
                root, safe_name(order_number, "order"), preserve={"_zbrush", "_exports"}
            )
            source_dir = order_dir / "_source"
            source_dir.mkdir(exist_ok=True)
            manifest_items = []
            blender_items = []
            skipped_items = []
            records = []
            product_index = 0

            for item_index, item in enumerate(items, start=1):
                item_id = item.get("id")
                files = api_get(f"/orders/{order_id}/items/{item_id}/files", token)
                production_files = []
                production_all = []
                try:
                    production_files = api_get(
                        f"/orders/{order_id}/items/{item_id}/production-files"
                        f"?fileType=EXTRACTED_MODEL",
                        token,
                    )
                except Exception:
                    production_files = []
                try:
                    production_all = api_get(
                        f"/orders/{order_id}/items/{item_id}/production-files",
                        token,
                    )
                except Exception:
                    production_all = []
                merged = []
                seen = set()
                for source, entries in (
                    ("order", files),
                    ("production", production_files if isinstance(production_files, list) else []),
                    ("production", production_all if isinstance(production_all, list) else []),
                ):
                    for file in entries:
                        if not isinstance(file, dict):
                            continue
                        key = (source, file.get("id") or file.get("file_id"))
                        if key in seen:
                            continue
                        seen.add(key)
                        entry = dict(file)
                        entry["_source"] = source
                        merged.append(entry)
                if not merged:
                    log.info("order %s item %s is empty; skipped from numbering", order_number, item_id)
                    continue
                product_index += 1
                selection = selection_by_item.get(str(item_id))
                selected = None
                if selection and selection.get("skip"):
                    skipped_items.append(f"item {item_id} (skip)")
                    continue
                if selection:
                    wanted_id = str(selection.get("file_id") or selection.get("id") or "")
                    wanted_source = str(selection.get("source") or "")
                    for file in merged:
                        if str(file.get("id") or file.get("file_id") or "") != wanted_id:
                            continue
                        if wanted_source and file.get("_source") != wanted_source:
                            continue
                        selected = file
                        break
                    if selected is None:
                        skipped_items.append(
                            f"item {item_id} (selected file missing: {wanted_id})"
                        )
                        continue
                else:
                    candidates = [
                        file
                        for file in merged
                        if str(file.get("category") or file.get("file_category") or "").upper()
                        in {"EXTRACTED_MODEL", "ORIGINAL_MODEL", "3D_MODEL"}
                    ]
                    if not candidates:
                        detail = ", ".join(
                            f"{file.get('category') or file.get('file_category') or '?'}:"
                            f"{file.get('original_file_name') or file.get('file_name') or file.get('id')}"
                            for file in merged
                        )
                        skipped_items.append(
                            f"item {item_id} (files: {detail or 'none'})"
                        )
                        log.warning(
                            "order %s item %s has no original model ZIP; available: %s",
                            order_number,
                            item_id,
                            detail or "none",
                        )
                        continue
                    candidates.sort(key=file_sort_key, reverse=True)
                    selected = candidates[0]
                records.append((product_index, item, selected))

            if not records:
                raise RuntimeError(
                    f"order {order_number} has no item with an 原始模型 ZIP; "
                    + "; ".join(skipped_items)
                )

            # Only products that actually have an original-model ZIP count here.
            # One importable product -> <order>; multiple -> <order>-1, <order>-2.
            multi = product_index > 1

            for product_index, item, selected in records:
                item_id = item.get("id")
                zip_name = safe_name(
                    selected.get("original_file_name")
                    or selected.get("file_name")
                    or f"original-{item_id}.zip",
                    "original.zip",
                )
                if not zip_name.lower().endswith(".zip"):
                    zip_name += ".zip"
                zip_path = source_dir / f"item-{product_index}-{zip_name}"
                primary, fallback = file_download_url(order_id, item_id, selected)
                if not primary:
                    raise RuntimeError(f"no download URL for item {item_id}")
                try:
                    download_file(primary, token, zip_path)
                except Exception:
                    if not fallback:
                        raise
                    download_file(fallback, token, zip_path)
                validate_zip(zip_path)

                if multi:
                    model_name = f"{order_number}-{product_index}"
                    extract_dir = order_dir / model_name
                else:
                    model_name = order_number
                    extract_dir = order_dir
                extract_zip(zip_path, extract_dir)
                obj_name, mtl_name, image_name = validate_zip(zip_path)
                obj_path = extract_dir / obj_name
                manifest_items.append(
                    {
                        "item_id": item_id,
                        "model_name": model_name,
                        "folder": str(extract_dir),
                        "obj": str(obj_path),
                        "mtl": str(extract_dir / mtl_name),
                        "image": str(extract_dir / image_name),
                        "source_zip": str(zip_path),
                        "category": "EXTRACTED_MODEL",
                    }
                )
                blender_items.append(
                    {
                        "item_id": item_id,
                        "model_name": model_name,
                        "obj_path": str(obj_path),
                    }
                )

            if not blender_items:
                raise RuntimeError(
                    f"order {order_number} has no item with an 原始模型 ZIP; "
                    + "; ".join(skipped_items)
                )

            manifest = {
                "order_number": order_number,
                "order_id": order_id,
                "root": str(order_dir),
                "items": manifest_items,
                "skipped_items": skipped_items,
            }
            (order_dir / "manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            prepared_orders.append(
                {
                    "order_number": order_number,
                    "order_id": order_id,
                    "collection": order_number,
                    "folder": str(order_dir),
                    "items": blender_items,
                }
            )

        payload = {"job_id": job_id, "orders": prepared_orders}
        update_job(
            job_id,
            status="queued",
            message="Downloaded; waiting for Blender",
            payload=payload,
        )
    except Exception as exc:
        log.exception("import failed")
        update_job(job_id, status="error", message=f"{type(exc).__name__}: {exc}")


def process_zbrush_import(job_id, orders, token, selections=None):
    update_job(job_id, status="downloading", message="Downloading selected meshes...")
    try:
        root = Path(CONFIG["root_dir"]).expanduser()
        if not root.is_dir():
            raise RuntimeError("Hub root folder is not configured")
        PUBLIC_BRIDGE.mkdir(parents=True, exist_ok=True)
        selection_by_item = {}
        for selection in selections or []:
            if isinstance(selection, dict) and selection.get("item_id") is not None:
                selection_by_item[str(selection["item_id"])] = selection

        all_orders = []
        for request_order in orders:
            order_id = request_order.get("orderId") or request_order.get("id")
            order_number = str(
                request_order.get("orderNumber") or request_order.get("number") or ""
            ).strip()
            if not order_id and order_number:
                found = api_get(
                    f"/orders/by-number/{urllib.parse.quote(order_number)}", token
                )
                order_id = found.get("id")
            if not order_id:
                raise RuntimeError("order id/number missing")
            order = api_get(f"/orders/{order_id}", token)
            order_number = str(order.get("order_number") or order_number or order_id)
            items = api_get(f"/orders/{order_id}/items", token)
            if not isinstance(items, list) or not items:
                raise RuntimeError(f"order {order_number} has no items")

            records = []
            skipped = []
            product_index = 0
            for item_index, item in enumerate(items, start=1):
                item_id = item.get("id")
                files = api_get(f"/orders/{order_id}/items/{item_id}/files", token)
                production = []
                try:
                    production = api_get(
                        f"/orders/{order_id}/items/{item_id}/production-files"
                        "?fileType=MODIFIED_MESH",
                        token,
                    )
                except Exception:
                    production = []
                merged = []
                seen_ids = set()
                for source, entries in (
                    ("order", files),
                    ("production", production if isinstance(production, list) else []),
                ):
                    for file in entries:
                        if not isinstance(file, dict):
                            continue
                        file_id = file.get("id") or file.get("file_id")
                        if file_id in seen_ids:
                            continue
                        seen_ids.add(file_id)
                        entry = dict(file)
                        entry["_source"] = source
                        if source == "production":
                            entry["category"] = "MODIFIED_MESH"
                            entry["file_category"] = "MODIFIED_MESH"
                        merged.append(entry)
                if not merged:
                    log.info("order %s item %s is empty; skipped from numbering", order_number, item_id)
                    continue
                product_index += 1
                selection = selection_by_item.get(str(item_id))
                if selection and selection.get("skip"):
                    skipped.append(f"item {item_id} (skip)")
                    continue
                selected = None
                if selection:
                    wanted_id = str(selection.get("file_id") or selection.get("id") or "")
                    wanted_source = str(selection.get("source") or "")
                    for file in merged:
                        if str(file.get("id") or file.get("file_id") or "") != wanted_id:
                            continue
                        if wanted_source and file.get("_source") != wanted_source:
                            continue
                        selected = file
                        break
                    if selected is None:
                        skipped.append(f"item {item_id} (selected file missing)")
                        continue
                else:
                    candidates = [
                        file
                        for file in merged
                        if str(file.get("category") or file.get("file_category") or "").upper()
                        in {"SELECTED_MESH", "MODIFIED_MESH", "DESIGN"}
                        and is_zbrush_model_file(file)
                    ]
                    if not candidates:
                        skipped.append(f"item {item_id}")
                        continue
                    candidates.sort(key=file_sort_key, reverse=True)
                    selected = candidates[0]
                records.append((product_index, item, selected))
            if not records:
                raise RuntimeError(
                    f"order {order_number} has no item with a selected mesh; "
                    + "; ".join(skipped)
                )

            order_dir = root / safe_name(order_number, "order")
            order_dir.mkdir(parents=True, exist_ok=True)
            zbrush_dir = order_dir / "_zbrush"
            if zbrush_dir.exists():
                shutil.rmtree(zbrush_dir)
            zbrush_dir.mkdir()
            multi = product_index > 1
            script_lines = ["[If,1,"]
            job_items = []
            for product_index, item, selected in records:
                model_name = (
                    f"{order_number}-{product_index}" if multi else order_number
                )
                target = zbrush_dir / f"{model_name}.obj"
                primary, fallback = file_download_url(
                    order_id, item.get("id"), selected
                )
                if not primary:
                    raise RuntimeError(f"no download URL for item {item.get('id')}")
                try:
                    download_file(primary, token, target)
                except Exception:
                    if not fallback:
                        raise
                    download_file(fallback, token, target)
                if job_items:
                    script_lines.append("[IPress,Tool:SimpleBrush]")
                    script_lines.append(f'[FileNameSetNext,"{target}"]')
                    script_lines.append("[IPress,Tool:Import]")
                    script_lines.append("[VarSet,newTool,[IGetTitle,Tool:Current Tool,0]]")
                    script_lines.append("[ToolSelect,[Var,mainTool]]")
                    script_lines.append("[IPress,Tool:SubTool:Append]")
                    script_lines.append('[IPress,[StrMerge,"PopUp:",[Var,newTool]]]')
                else:
                    script_lines.append("[IPress,Tool:SimpleBrush]")
                    script_lines.append(f'[FileNameSetNext,"{target}"]')
                    script_lines.append("[IPress,Tool:Import]")
                    script_lines.append("[VarSet,mainTool,[ToolGetActiveIndex]]")
                job_items.append(
                    {
                        "item_id": item.get("id"),
                        "model_name": model_name,
                        "obj_path": str(target),
                    }
                )
            script_lines.append("]")
            script_text = "\n".join(script_lines)
            (zbrush_dir / "zbrush_current.txt").write_text(
                script_text, encoding="utf-8"
            )
            (PUBLIC_BRIDGE / "zbrush_current.txt").write_text(
                script_text, encoding="utf-8"
            )
            job_data = {
                "order_number": order_number,
                "order_id": order_id,
                "items": job_items,
            }
            (PUBLIC_BRIDGE / "zbrush_current.json").write_text(
                json.dumps(job_data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            all_orders.append(job_data)

        update_job(
            job_id,
            status="waiting_zbrush",
            message="打开 ZBrush，点击 ZPlugin > Monopoqo > Import",
            payload={"orders": all_orders},
        )
    except Exception as exc:
        log.exception("zbrush import failed")
        update_job(job_id, status="error", message=f"{type(exc).__name__}: {exc}")


def start_zbrush_import(orders, token, selections=None):
    job_id = uuid.uuid4().hex[:10]
    with JOBS_LOCK:
        JOBS[job_id] = {
            "id": job_id,
            "status": "downloading",
            "message": "Downloading selected meshes...",
            "created": time.time(),
            "orders": len(orders),
            "payload": None,
        }
    save_jobs()
    threading.Thread(
        target=process_zbrush_import,
        args=(job_id, orders, token, selections),
        name=f"monopoqo-zbrush-{job_id}",
        daemon=True,
    ).start()
    return job_id


def start_import(orders, token, selections=None):
    job_id = uuid.uuid4().hex[:10]
    job = {
        "id": job_id,
        "status": "downloading",
        "message": "Downloading order files...",
        "created": time.time(),
        "orders": len(orders),
        "payload": None,
    }
    with JOBS_LOCK:
        JOBS[job_id] = job
    save_jobs()
    threading.Thread(
        target=process_import,
        args=(job_id, orders, token, selections),
        name=f"monopoqo-import-{job_id}",
        daemon=True,
    ).start()
    return job_id


class Handler(BaseHTTPRequestHandler):
    server_version = "MonopoqoHub/1.0"

    def log_message(self, fmt, *args):
        return

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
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

    def _html(self, text):
        body = text.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path in {"/", "/index.html"}:
            self._html(DASHBOARD.read_text(encoding="utf-8") if DASHBOARD.is_file() else "<h1>Monopoqo Hub</h1>")
            return
        if parsed.path == "/api/health":
            zbrush_exe, zbrush_plugin = zbrush_ready()
            self._json(
                200,
                {
                    "ok": True,
                    "root_dir": CONFIG.get("root_dir", ""),
                    "blender_connected": blender_online(),
                    "blender": dict(BLENDER),
                    "zbrush_exe": str(zbrush_exe) if zbrush_exe else "",
                    "zbrush_plugin": str(zbrush_plugin) if zbrush_plugin else "",
                    "port": CONFIG.get("port"),
                },
            )
            return
        if parsed.path == "/api/jobs":
            with JOBS_LOCK:
                jobs = sorted(JOBS.values(), key=lambda job: job["created"], reverse=True)
            self._json(200, {"ok": True, "jobs": jobs[:20]})
            return
        if parsed.path == "/api/blender/next":
            touch_blender(source="next")
            with JOBS_LOCK:
                job = next(
                    (
                        item
                        for item in sorted(JOBS.values(), key=lambda item: item["created"])
                        if item["status"] == "queued"
                    ),
                    None,
                )
                if job:
                    job["status"] = "delivering"
                    job["delivered_at"] = time.time()
            if not job:
                self._json(204, {})
                return
            self._json(200, {"ok": True, "job": job["payload"]})
            return
        self._json(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        try:
            if parsed.path == "/api/set-root":
                payload = read_json(self)
                root = Path(str(payload.get("path") or "")).expanduser()
                root.mkdir(parents=True, exist_ok=True)
                if not root.is_dir():
                    raise RuntimeError("path is not a directory")
                CONFIG["root_dir"] = str(root)
                save_config()
                self._json(200, {"ok": True, "root_dir": str(root)})
                return
            if parsed.path == "/api/browse":
                root = browse_folder()
                if not root:
                    self._json(200, {"ok": False, "error": "cancelled"})
                    return
                CONFIG["root_dir"] = root
                save_config()
                self._json(200, {"ok": True, "root_dir": root})
                return
            if parsed.path == "/api/models":
                payload = read_json(self)
                token = str(payload.get("token") or "")
                order_id = payload.get("orderId") or payload.get("order_id")
                if not token or not order_id:
                    self._json(400, {"ok": False, "error": "order/token missing"})
                    return
                remember_token(token)
                destination = str(payload.get("destination") or "blender")
                data = collect_order_models(order_id, token, destination)
                self._json(200, {"ok": True, **data})
                return
            if parsed.path == "/api/session":
                payload = read_json(self)
                token = str(payload.get("token") or "")
                if not token or token == "null":
                    self._json(400, {"ok": False, "error": "token missing"})
                    return
                remember_token(token)
                self._json(200, {"ok": True})
                return
            if parsed.path == "/api/upload-modified":
                payload = read_json(self)
                order_id = payload.get("order_id") or payload.get("orderId")
                item_id = payload.get("item_id") or payload.get("itemId")
                zip_path = payload.get("zip_path")
                model_name = str(payload.get("model_name") or "")
                expected_order_number = str(payload.get("order_number") or "")
                if not order_id or not item_id or not zip_path:
                    self._json(400, {"ok": False, "error": "order/item/zip_path missing"})
                    return
                root = Path(CONFIG.get("root_dir") or "").expanduser().resolve()
                zip_resolved = Path(zip_path).expanduser().resolve()
                if not root.is_dir():
                    self._json(409, {"ok": False, "error": "Hub 根目录未设置"})
                    return
                try:
                    zip_resolved.relative_to(root)
                except ValueError:
                    self._json(
                        400,
                        {"ok": False, "error": "ZIP 不在 Hub 订单根目录内，拒绝上传"},
                    )
                    return
                token = cached_token()
                if not token:
                    self._json(
                        401,
                        {
                            "ok": False,
                            "code": "AUTH_REQUIRED",
                            "error": "没有可用的登录状态，请打开一次订单页面登录",
                        },
                    )
                    return
                try:
                    result = upload_modified_zip(
                        order_id,
                        item_id,
                        zip_path,
                        token,
                        model_name,
                        expected_order_number,
                    )
                    self._json(200, {"ok": True, **result})
                except AuthExpired as exc:
                    self._json(
                        401,
                        {"ok": False, "code": "AUTH_EXPIRED", "error": str(exc)},
                    )
                except Exception as exc:
                    log.exception("modified model upload failed")
                    self._json(
                        400,
                        {"ok": False, "code": "UPLOAD_FAILED", "error": str(exc)},
                    )
                return
            if parsed.path == "/api/import":
                payload = read_json(self)
                destination = str(payload.get("destination") or "")
                if destination not in {"blender", "zbrush"}:
                    self._json(400, {"ok": False, "error": "Unknown destination"})
                    return
                root = Path(CONFIG.get("root_dir") or "").expanduser()
                if not root.is_dir():
                    self._json(409, {"ok": False, "error": "Hub 根目录未设置，请先在 Hub 面板选择目录"})
                    return
                orders = payload.get("orders")
                token = str(payload.get("token") or "")
                if not token or not isinstance(orders, list) or not orders:
                    self._json(400, {"ok": False, "error": "orders/token missing"})
                    return
                remember_token(token)
                if not payload.get("confirmOverwrite"):
                    existing = []
                    for request_order in orders:
                        number = str(
                            request_order.get("orderNumber")
                            or request_order.get("number")
                            or ""
                        ).strip()
                        order_id = request_order.get("orderId") or request_order.get("id")
                        if not number and order_id:
                            try:
                                order_data = api_get(f"/orders/{order_id}", token)
                                number = str(order_data.get("order_number") or "")
                            except Exception:
                                number = ""
                        if not number:
                            continue
                        folder = root / safe_name(number, "order")
                        if folder.exists():
                            existing.append(str(folder))
                    if existing:
                        self._json(
                            409,
                            {
                                "ok": False,
                                "code": "ORDER_EXISTS",
                                "error": "订单文件夹已存在，是否覆盖？",
                                "existing": existing,
                            },
                        )
                        return
                if destination == "blender":
                    if not blender_online():
                        self._json(
                            409,
                            {
                                "ok": False,
                                "error": "Blender 未打开或 Monopoqo 插件未启用；本次不会下载",
                            },
                        )
                        return
                    job_id = start_import(orders, token, payload.get("selections"))
                else:
                    zbrush_exe, plugin = zbrush_ready()
                    if not zbrush_exe:
                        self._json(
                            409,
                            {
                                "ok": False,
                                "error": "未找到 ZBrush 2022。请确认 ZBrush.exe 路径。",
                            },
                        )
                        return
                    if not plugin:
                        self._json(
                            409,
                            {
                                "ok": False,
                                "error": "ZBrush Monopoqo 插件未安装；请先安装 MonopoqoImport.zsc",
                            },
                        )
                        return
                    job_id = start_zbrush_import(orders, token, payload.get("selections"))
                self._json(202, {"ok": True, "job_id": job_id})
                return
            if parsed.path == "/api/blender/heartbeat":
                payload = read_json(self) if self.headers.get("Content-Length") else {}
                touch_blender(source="addon", version=str(payload.get("version") or ""))
                self._json(200, {"ok": True, "root_dir": CONFIG.get("root_dir", "")})
                return
            if parsed.path == "/api/blender/complete":
                payload = read_json(self)
                job_id = str(payload.get("job_id") or "")
                success = bool(payload.get("success"))
                message = str(payload.get("message") or "")
                update_job(
                    job_id,
                    status="done" if success else "error",
                    message=message or ("Imported into Blender" if success else "Blender import failed"),
                )
                with JOBS_LOCK:
                    job = JOBS.get(job_id)
                    payload_data = job.get("payload") if job else None
                if payload_data:
                    payload_data = None
                self._json(200, {"ok": True})
                return
            self._json(404, {"ok": False, "error": "not found"})
        except Exception as exc:
            log.exception("request failed")
            self._json(400, {"ok": False, "error": str(exc)})


def browse_folder():
    if os.name != "nt":
        return ""
    script = r"""
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = "选择 Monopoqo 订单根目录"
$dialog.ShowNewFolderButton = $true
if ($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
  [Console]::Write($dialog.SelectedPath)
}
"""
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", script],
            capture_output=True,
            text=True,
            timeout=180,
        )
        return result.stdout.strip()
    except Exception:
        log.exception("folder dialog failed")
        return ""


def main():
    load_config()
    load_jobs()
    log.info("starting Hub root=%s port=%s", CONFIG.get("root_dir"), CONFIG.get("port"))
    try:
        server = ThreadingHTTPServer(("127.0.0.1", int(CONFIG.get("port") or PORT)), Handler)
        print(f"Monopoqo Hub: http://127.0.0.1:{CONFIG.get('port') or PORT}/")
        server.serve_forever()
    except Exception:
        error = traceback.format_exc()
        log.exception("Hub failed to start")
        try:
            (ROOT / "hub_error.txt").write_text(error, encoding="utf-8")
        except OSError:
            pass
        raise


if __name__ == "__main__":
    main()
