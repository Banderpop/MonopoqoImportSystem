# SPDX-License-Identifier: GPL-3.0-or-later
"""Monopoqo Order Bridge - receive web orders and import them into Blender."""

from __future__ import annotations

import queue
import secrets
import traceback

import bpy

from . import bridge_server, importer, operators, ui
from .preferences import MPQ_AddonPreferences

ADDON_VERSION = "0.2.0"

bl_info = {
    "name": "Monopoqo Order Bridge",
    "author": "Monopoqo Bridge Contributors",
    "version": (0, 2, 0),
    "blender": (4, 2, 0),
    "location": "3D Viewport > Sidebar (N) > Monopoqo",
    "description": "Import Monopoqo orders and upload modified models from Edge",
    "category": "Import-Export",
}

classes = (
    MPQ_AddonPreferences,
    *operators.classes,
    *ui.classes,
)

_server = None
_timer_registered = False
_start_timer_registered = False


def get_prefs(context=None):
    context = context or bpy.context
    addon = context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


def start_bridge() -> bool:
    global _server
    prefs = get_prefs()
    if prefs is None:
        bridge_server.set_state(
            running=False,
            status="error",
            message="Add-on preferences are not available",
        )
        return False
    if _server is not None and _server.running:
        if _server.port == prefs.bridge_port and _server.token == prefs.bridge_token:
            return True
        stop_bridge()

    token = prefs.bridge_token or secrets.token_urlsafe(24)
    prefs.bridge_token = token
    server = bridge_server.BridgeServer(prefs.bridge_port, token)
    try:
        server.start()
    except OSError as exc:
        bridge_server.set_state(
            running=False,
            port=prefs.bridge_port,
            status="error",
            message=f"Could not start bridge: {exc}",
        )
        return False
    _server = server
    return True


def stop_bridge():
    global _server
    server = _server
    _server = None
    if server is not None:
        server.stop()


def restart_bridge() -> bool:
    stop_bridge()
    return start_bridge()


def _poll_jobs():
    server = _server
    prefs = get_prefs()
    if server is None:
        return 0.5
    while True:
        try:
            job = server.jobs.get_nowait()
        except queue.Empty:
            break
        try:
            importer.import_job(
                job,
                replace_existing=prefs.replace_existing if prefs else True,
                image_size=prefs.image_size if prefs else 0.35,
                pack_images=prefs.pack_images if prefs else True,
            )
        except Exception as exc:
            traceback.print_exc()
            bridge_server.set_state(
                status="error",
                order=job.get("order_number", ""),
                message=f"Import failed: {type(exc).__name__}: {exc}",
            )
    return 0.5


def _deferred_start():
    global _start_timer_registered
    prefs = get_prefs()
    if prefs is None:
        # During extension enable the preferences entry can appear a moment
        # after register(); retry briefly instead of silently staying offline.
        return 0.5
    _start_timer_registered = False
    if prefs.auto_start:
        start_bridge()
    return None


def register():
    global _timer_registered, _start_timer_registered
    for cls in classes:
        bpy.utils.register_class(cls)
    ui.register()

    if not _timer_registered:
        bpy.app.timers.register(_poll_jobs, first_interval=0.5, persistent=True)
        _timer_registered = True
    if not _start_timer_registered:
        bpy.app.timers.register(_deferred_start, first_interval=0.5)
        _start_timer_registered = True


def unregister():
    global _timer_registered, _start_timer_registered
    ui.unregister()
    stop_bridge()
    if _timer_registered:
        try:
            bpy.app.timers.unregister(_poll_jobs)
        except ValueError:
            pass
        _timer_registered = False
    if _start_timer_registered:
        try:
            bpy.app.timers.unregister(_deferred_start)
        except ValueError:
            pass
        _start_timer_registered = False
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

