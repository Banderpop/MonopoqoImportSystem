# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender client for the Monopoqo Hub."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

DEFAULT_HUB_URL = "http://127.0.0.1:8790"


def normalize_url(value):
    return str(value or DEFAULT_HUB_URL).rstrip("/")


def _request(url, path, payload=None, method=None, timeout=4):
    data = None
    headers = {"User-Agent": "Monopoqo-Blender-Addon/0.1"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        normalize_url(url) + path,
        data=data,
        method=method or ("POST" if data is not None else "GET"),
        headers=headers,
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            if response.status == 204 or not body:
                return None
            return json.loads(body)
    except urllib.error.HTTPError as exc:
        if exc.code == 204:
            return None
        try:
            message = json.loads(exc.read().decode("utf-8")).get("error")
        except Exception:
            message = str(exc)
        raise RuntimeError(message or f"Hub HTTP {exc.code}") from exc


def heartbeat(url, version=""):
    return _request(url, "/api/blender/heartbeat", {"version": version})


def next_job(url):
    response = _request(url, "/api/blender/next")
    if isinstance(response, dict):
        return response.get("job")
    return None


def complete(url, job_id, success, message=""):
    return _request(
        url,
        "/api/blender/complete",
        {"job_id": job_id, "success": bool(success), "message": message},
    )


def upload_modified(url, payload):
    return _request(
        url,
        "/api/upload-modified",
        payload,
        timeout=300,
    )
