# SPDX-License-Identifier: GPL-3.0-or-later
"""Operators for the Monopoqo Hub Blender client."""

from __future__ import annotations

import sys
import webbrowser
from pathlib import Path

import bpy
from bpy.types import Operator

from . import client, exporter


def _root():
    return sys.modules.get(__package__)


class MPQ_OT_check_now(Operator):
    bl_idname = "monopoqo.check_now"
    bl_label = "Check Hub Now"
    bl_description = "Ask the Hub for a new import job immediately"

    def execute(self, context):
        root = _root()
        if root is None:
            return {"CANCELLED"}
        root._wake.set()
        self.report({"INFO"}, "Checking Monopoqo Hub...")
        return {"FINISHED"}


class MPQ_OT_open_dashboard(Operator):
    bl_idname = "monopoqo.open_dashboard"
    bl_label = "Open Hub Dashboard"
    bl_description = "Open the local Monopoqo Hub dashboard"

    def execute(self, context):
        addon = context.preferences.addons.get(__package__)
        prefs = addon.preferences if addon else None
        if prefs is None:
            return {"CANCELLED"}
        webbrowser.open(client.normalize_url(prefs.hub_url) + "/")
        return {"FINISHED"}


class MPQ_OT_open_root(Operator):
    bl_idname = "monopoqo.open_root"
    bl_label = "Open Order Root"
    bl_description = "Open the order root folder configured in the Hub"

    def execute(self, context):
        root = _root()
        state = root.get_state() if root else {}
        path = str(state.get("root") or "")
        if not path or not Path(path).is_dir():
            self.report({"ERROR"}, "Hub order root is not configured")
            return {"CANCELLED"}
        bpy.ops.wm.path_open(filepath=path)
        return {"FINISHED"}


class MPQ_OT_export_modified(Operator):
    bl_idname = "monopoqo.export_modified_zip"
    bl_label = "Export Modified Model ZIP"
    bl_description = "Zip the current model folder without changing its files"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return (
            obj is not None
            and obj.type == "MESH"
            and bool(obj.get("monopoqo_source_obj"))
        )

    def execute(self, context):
        obj = context.active_object
        try:
            path = exporter.export_modified_zip(obj)
        except Exception as exc:
            self.report({"ERROR"}, f"Export failed: {exc}")
            return {"CANCELLED"}
        self.report({"INFO"}, f"ZIP written: {path}")
        exporter.reveal(path)
        return {"FINISHED"}


class MPQ_OT_upload_modified(Operator):
    bl_idname = "monopoqo.upload_modified"
    bl_label = "Upload Modified Model"
    bl_description = "Upload the current model ZIP to the Monopoqo order"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return (
            obj is not None
            and obj.type == "MESH"
            and obj.get("monopoqo_source_obj") is not None
            and obj.get("monopoqo_order_id") is not None
            and obj.get("monopoqo_item_id") is not None
        )

    def execute(self, context):
        root = _root()
        if root is None:
            return {"CANCELLED"}
        addon = context.preferences.addons.get(__package__)
        prefs = addon.preferences if addon else None
        if prefs is None:
            return {"CANCELLED"}
        try:
            root.start_upload(context.active_object, prefs.hub_url)
        except Exception as exc:
            self.report({"ERROR"}, f"Upload failed: {exc}")
            return {"CANCELLED"}
        self.report({"INFO"}, "Uploading modified model...")
        return {"FINISHED"}


classes = (
    MPQ_OT_check_now,
    MPQ_OT_open_dashboard,
    MPQ_OT_open_root,
    MPQ_OT_export_modified,
    MPQ_OT_upload_modified,
)
