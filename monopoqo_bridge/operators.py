# SPDX-License-Identifier: GPL-3.0-or-later
"""Operators for the Monopoqo order bridge."""

from __future__ import annotations

import json
import re
import secrets
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

import bpy
from bpy.types import Operator

from . import bridge_server


def _root():
    return sys.modules.get(__package__)


def _prefs(context):
    addon = context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


class MPQ_OT_restart_bridge(Operator):
    bl_idname = "monopoqo.restart_bridge"
    bl_label = "Restart Bridge"
    bl_description = "Restart the localhost bridge with the current port and token"

    def execute(self, context):
        root = _root()
        if root is None:
            self.report({"ERROR"}, "Add-on is not loaded")
            return {"CANCELLED"}
        if root.restart_bridge():
            state = bridge_server.get_state()
            self.report({"INFO"}, f"Bridge running on 127.0.0.1:{state.get('port')}")
            return {"FINISHED"}
        self.report({"ERROR"}, bridge_server.get_state().get("message") or "Could not start bridge")
        return {"CANCELLED"}


class MPQ_OT_copy_token(Operator):
    bl_idname = "monopoqo.copy_token"
    bl_label = "Copy Bridge Token"
    bl_description = "Copy the bridge token to the clipboard for the Edge extension"

    def execute(self, context):
        prefs = _prefs(context)
        if prefs is None or not prefs.bridge_token:
            self.report({"ERROR"}, "No bridge token is available")
            return {"CANCELLED"}
        context.window_manager.clipboard = prefs.bridge_token
        self.report({"INFO"}, "Bridge token copied")
        return {"FINISHED"}


class MPQ_OT_regenerate_token(Operator):
    bl_idname = "monopoqo.regenerate_token"
    bl_label = "Generate New Token"
    bl_description = "Generate a new bridge token and restart the bridge"

    def execute(self, context):
        prefs = _prefs(context)
        if prefs is None:
            return {"CANCELLED"}
        prefs.bridge_token = secrets.token_urlsafe(24)
        root = _root()
        if root is not None:
            root.restart_bridge()
        self.report({"INFO"}, "New bridge token generated")
        return {"FINISHED"}


class MPQ_OT_copy_connection(Operator):
    bl_idname = "monopoqo.copy_connection"
    bl_label = "Copy Connection Info"
    bl_description = "Copy the localhost port and token"

    def execute(self, context):
        prefs = _prefs(context)
        if prefs is None:
            return {"CANCELLED"}
        context.window_manager.clipboard = f"127.0.0.1:{prefs.bridge_port}\n{prefs.bridge_token}"
        self.report({"INFO"}, "Connection info copied")
        return {"FINISHED"}


class MPQ_OT_open_staging(Operator):
    bl_idname = "monopoqo.open_staging"
    bl_label = "Open Staging Folder"
    bl_description = "Open the folder where downloaded order files are staged"

    def execute(self, context):
        folder = Path(tempfile.gettempdir()) / "monopoqo_bridge"
        folder.mkdir(parents=True, exist_ok=True)
        try:
            bpy.ops.wm.path_open(filepath=str(folder))
        except RuntimeError as exc:
            self.report({"ERROR"}, f"Could not open folder: {exc}")
            return {"CANCELLED"}
        return {"FINISHED"}


class MPQ_OT_upload_selected(Operator):
    bl_idname = "monopoqo.upload_selected"
    bl_label = "Upload Selected Model"
    bl_description = "Export the active model as OBJ and upload it to the Monopoqo order"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.type == "MESH" and obj.get("monopoqo_item_id") is not None

    def execute(self, context):
        prefs = _prefs(context)
        if prefs is None:
            self.report({"ERROR"}, "Add-on preferences are not available")
            return {"CANCELLED"}
        if not prefs.bridge_token:
            self.report({"ERROR"}, "Bridge is not running. Start it in the Monopoqo panel")
            return {"CANCELLED"}

        obj = context.active_object
        order_id = obj.get("monopoqo_order_id")
        item_id = obj.get("monopoqo_item_id")
        if order_id is None or item_id is None:
            self.report({"ERROR"}, "This object is not linked to a Monopoqo order")
            return {"CANCELLED"}

        base_name = re.sub(r'[\\/:*?"<>|]+', "_", obj.name).strip() or "model"
        if base_name.lower().endswith(".obj"):
            base_name = base_name[:-4]
        file_name = f"{base_name}.obj"
        export_dir = Path(tempfile.gettempdir()) / "monopoqo_bridge" / "uploads_to_send"
        export_dir.mkdir(parents=True, exist_ok=True)
        export_path = export_dir / f"{base_name}_{int(time.time())}.obj"

        selected_before = list(context.selected_objects)
        active_before = context.view_layer.objects.active
        try:
            bpy.ops.object.select_all(action="DESELECT")
            obj.select_set(True)
            context.view_layer.objects.active = obj
            bpy.ops.wm.obj_export(
                filepath=str(export_path),
                export_selected_objects=True,
                apply_modifiers=True,
                export_uv=True,
                export_normals=True,
                export_materials=False,
                export_triangulated_mesh=False,
                export_object_groups=False,
                export_material_groups=False,
                export_vertex_groups=False,
                export_smooth_groups=False,
                forward_axis="NEGATIVE_Z",
                up_axis="Y",
                global_scale=1.0,
                apply_transform=True,
            )
        except Exception as exc:
            self.report({"ERROR"}, f"OBJ export failed: {exc}")
            return {"CANCELLED"}
        finally:
            bpy.ops.object.select_all(action="DESELECT")
            for item in selected_before:
                item.select_set(True)
            context.view_layer.objects.active = active_before

        if not export_path.is_file() or export_path.stat().st_size == 0:
            self.report({"ERROR"}, "OBJ export produced an empty file")
            return {"CANCELLED"}

        params = urllib.parse.urlencode(
            {
                "order_id": str(order_id),
                "item_id": str(item_id),
                "file_name": file_name,
            }
        )
        url = f"http://127.0.0.1:{prefs.bridge_port}/api/upload?{params}"
        request = urllib.request.Request(
            url,
            data=export_path.read_bytes(),
            method="POST",
            headers={
                "Content-Type": "application/octet-stream",
                "X-Bridge-Token": prefs.bridge_token,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            self.report({"ERROR"}, f"Could not send to Blender bridge: {exc}")
            return {"CANCELLED"}
        finally:
            try:
                export_path.unlink(missing_ok=True)
            except OSError:
                pass

        if not payload.get("ok"):
            self.report({"ERROR"}, payload.get("error") or "Bridge rejected the upload")
            return {"CANCELLED"}

        self.report(
            {"INFO"},
            f"Sent {file_name} to Edge. Waiting for the order page to upload it.",
        )
        return {"FINISHED"}


classes = (
    MPQ_OT_restart_bridge,
    MPQ_OT_copy_token,
    MPQ_OT_regenerate_token,
    MPQ_OT_copy_connection,
    MPQ_OT_open_staging,
    MPQ_OT_upload_selected,
)
