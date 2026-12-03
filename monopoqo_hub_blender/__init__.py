# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender 4.5 add-on that imports Monopoqo orders from the local Hub."""

from __future__ import annotations

import queue
import threading
import time
import webbrowser
from pathlib import Path

import bpy

from . import client, exporter, importer, operators, ui, uploader
from .preferences import MPQ_AddonPreferences

ADDON_VERSION = "0.3.5"

bl_info = {
    "name": "Monopoqo Hub Import",
    "author": "Monopoqo Hub Contributors",
    "version": (0, 3, 5),
    "blender": (4, 2, 0),
    "location": "3D Viewport > Sidebar (N) > Monopoqo",
    "description": "Receive Monopoqo order imports from the local Hub",
    "category": "Import-Export",
}

classes = (
    MPQ_AddonPreferences,
    *operators.classes,
    *ui.classes,
)

_state_lock = threading.Lock()
_state = {
    "online": False,
    "busy": False,
    "root": "",
    "message": "Starting Hub connection...",
    "last_job": "",
    "uploading": False,
    "upload_message": "",
    "upload_ok": None,
}
_jobs = queue.Queue()
_wake = threading.Event()
_stop = threading.Event()
_thread = None
_upload_thread = None
_upload_dirty = False
_timer_registered = False
_hub_url = client.DEFAULT_HUB_URL


def get_prefs(context=None):
    context = context or bpy.context
    addon = context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


def get_state():
    with _state_lock:
        return dict(_state)


def set_state(**values):
    with _state_lock:
        _state.update(values)


def _redraw():
    try:
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                area.tag_redraw()
    except Exception:
        pass


def _upload_worker(order_id, item_id, order_number, model_name, zip_path, hub_url):
    global _upload_dirty
    try:
        message, final_path = uploader.upload_zip(
            order_id, item_id, order_number, model_name, zip_path, hub_url
        )
        _upload_dirty = True
        set_state(
            uploading=False,
            upload_ok=True,
            upload_message=message,
            message=f"Uploaded: {final_path.name}",
        )
        print("Monopoqo upload:", message)
    except Exception as exc:
        _upload_dirty = True
        set_state(
            uploading=False,
            upload_ok=False,
            upload_message=f"{type(exc).__name__}: {exc}",
        )
        print("Monopoqo upload failed:", exc)


def start_upload(obj, hub_url):
    global _upload_thread
    if get_state().get("uploading"):
        raise RuntimeError("已有上传任务正在进行")
    order_id = obj.get("monopoqo_order_id")
    item_id = obj.get("monopoqo_item_id")
    if order_id is None or item_id is None:
        raise RuntimeError("当前模型没有关联订单，请重新从 Hub 导入")
    model_name = obj.get("monopoqo_model_name") or obj.name
    order_number = obj.get("monopoqo_order") or ""
    zip_path = uploader.build_zip(obj)
    set_state(
        uploading=True,
        upload_ok=None,
        upload_message="正在上传修改后模型...",
        message=f"Uploading {Path(zip_path).name}...",
    )
    global _upload_dirty
    _upload_dirty = True
    _upload_thread = threading.Thread(
        target=_upload_worker,
        args=(order_id, item_id, order_number, model_name, zip_path, hub_url),
        name="monopoqo-upload",
        daemon=True,
    )
    _upload_thread.start()


def _tick_upload():
    global _upload_dirty
    if get_state().get("uploading") or _upload_dirty:
        _redraw()
        _upload_dirty = False
    return 0.5


def _worker():
    while not _stop.is_set():
        hub_url = _hub_url
        try:
            health = client.heartbeat(hub_url, ADDON_VERSION)
            set_state(
                online=True,
                root=str((health or {}).get("root_dir") or ""),
                message="Hub connected",
            )
            if not get_state().get("busy"):
                job = client.next_job(hub_url)
                if job:
                    set_state(busy=True, last_job=str(job.get("job_id") or ""))
                    _jobs.put((job, hub_url))
        except Exception as exc:
            set_state(
                online=False,
                busy=False,
                message=f"Hub offline: {exc}",
            )
        _wake.wait(2.0)
        _wake.clear()


def _process_queue():
    global _hub_url
    prefs = get_prefs()
    if prefs is not None:
        _hub_url = prefs.hub_url
    if _jobs.empty():
        return 0.2
    job, hub_url = _jobs.get()
    try:
        summary = importer.import_job(job)
        client.complete(hub_url, job.get("job_id", ""), True, summary)
        set_state(busy=False, message=summary)
        print("Monopoqo Hub:", summary)
    except Exception as exc:
        message = f"{type(exc).__name__}: {exc}"
        try:
            client.complete(hub_url, job.get("job_id", ""), False, message)
        except Exception:
            pass
        set_state(busy=False, message=message)
        print("Monopoqo Hub import failed:", message)
    return 0.2


def register():
    global _thread, _timer_registered, _hub_url
    for cls in classes:
        bpy.utils.register_class(cls)
    ui.register()
    prefs = get_prefs()
    if prefs is not None:
        _hub_url = prefs.hub_url
    _stop.clear()
    _thread = threading.Thread(target=_worker, name="monopoqo-hub-client", daemon=True)
    _thread.start()
    if not _timer_registered:
        bpy.app.timers.register(_process_queue, first_interval=0.2, persistent=True)
        bpy.app.timers.register(_tick_upload, first_interval=0.5, persistent=True)
        _timer_registered = True


def unregister():
    global _thread, _timer_registered
    _stop.set()
    _wake.set()
    if _thread is not None:
        _thread.join(timeout=2.0)
        _thread = None
    if _timer_registered:
        try:
            bpy.app.timers.unregister(_process_queue)
        except ValueError:
            pass
        try:
            bpy.app.timers.unregister(_tick_upload)
        except ValueError:
            pass
        _timer_registered = False
    ui.unregister()
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
