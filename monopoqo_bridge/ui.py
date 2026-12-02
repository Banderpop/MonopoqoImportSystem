# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar panel for the Monopoqo order bridge."""

from __future__ import annotations

import bpy
from bpy.types import Panel

from . import bridge_server


class MPQ_PT_main(Panel):
    bl_idname = "MPQ_PT_main"
    bl_label = "Monopoqo Order Bridge"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Monopoqo"

    def draw(self, context):
        layout = self.layout
        addon = context.preferences.addons.get(__package__)
        prefs = addon.preferences if addon else None
        state = bridge_server.get_state()
        if prefs is None:
            layout.label(text="Add-on is not enabled", icon="ERROR")
            return

        box = layout.box()
        header = box.row()
        header.label(text="Bridge", icon="URL")
        if state.get("running"):
            header.label(text="ONLINE", icon="CHECKMARK")
        else:
            header.label(text="OFFLINE", icon="ERROR")

        if state.get("running"):
            port = state.get("port") or prefs.bridge_port
            box.label(text=f"127.0.0.1:{port}", icon="LINKED")
        else:
            box.alert = True
            box.label(text=state.get("message") or "Bridge is stopped", icon="INFO")
            box.operator("monopoqo.restart_bridge", text="Start Bridge", icon="PLAY")

        row = box.row(align=True)
        row.prop(prefs, "bridge_port", text="Port")
        row.operator("monopoqo.restart_bridge", text="Restart", icon="FILE_REFRESH")

        row = box.row(align=True)
        row.prop(prefs, "bridge_token", text="Token")
        row.operator("monopoqo.copy_token", text="", icon="COPYDOWN")
        row.operator("monopoqo.copy_connection", text="", icon="LINKED")

        layout.separator()
        box = layout.box()
        box.label(text="Last Import", icon="IMPORT")
        if state.get("order"):
            box.label(text=f"Order: {state.get('order')}")
        if state.get("collection"):
            box.label(text=f"Collection: {state.get('collection')}")
        if state.get("models") or state.get("images"):
            box.label(
                text=f"{state.get('models', 0)} model(s), {state.get('images', 0)} image(s)",
                icon="MESH_DATA",
            )
        status = state.get("status", "idle")
        icon = "CHECKMARK" if status == "done" else "ERROR" if status == "error" else "INFO"
        message = state.get("message") or "Waiting for an order from Edge"
        box.label(text=message, icon=icon)
        if status == "error":
            box.alert = True

        layout.separator()
        box = layout.box()
        box.label(text="Upload", icon="EXPORT")
        active = context.active_object
        if active is not None and active.type == "MESH" and active.get("monopoqo_item_id") is not None:
            box.label(text=f"Selected: {active.name}", icon="MESH_DATA")
        else:
            box.label(text="Select an imported model first", icon="INFO")
        box.scale_y = 1.25
        box.operator("monopoqo.upload_selected", text="Upload Selected Model", icon="EXPORT")
        upload_status = state.get("upload_status", "idle")
        if upload_status != "idle":
            icon = "CHECKMARK" if upload_status == "done" else "ERROR" if upload_status == "error" else "INFO"
            box.label(
                text=state.get("upload_message") or upload_status,
                icon=icon,
            )
            if state.get("upload_file"):
                box.label(text=state.get("upload_file"))
            if upload_status == "pending":
                box.label(text="Keep the order page open; Edge uploads automatically")
            if upload_status == "error":
                box.alert = True

        layout.separator()
        box = layout.box()
        box.label(text="Edge Setup", icon="URL")
        box.label(text="1. Load the edge_extension folder in edge://extensions")
        box.label(text="2. Open the extension Options")
        box.label(text="3. Paste the port and token from above")
        box.label(text="4. Click an order row, then the '瀵煎叆 Blender' button")
        row = box.row(align=True)
        row.operator("monopoqo.copy_connection", text="Copy Connection Info", icon="COPYDOWN")
        row.operator("monopoqo.open_staging", text="Staging", icon="FILE_FOLDER")

        layout.separator()
        props = layout.operator("preferences.addon_show", text="Add-on Preferences", icon="PREFERENCES")
        props.module = __package__


class MPQ_PT_options(Panel):
    bl_parent_id = "MPQ_PT_main"
    bl_idname = "MPQ_PT_options"
    bl_label = "Import Options"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Monopoqo"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        addon = context.preferences.addons.get(__package__)
        prefs = addon.preferences if addon else None
        if prefs is None:
            return
        column = layout.column(align=True)
        column.prop(prefs, "replace_existing")
        column.prop(prefs, "pack_images")
        column.prop(prefs, "image_size")
        column.prop(prefs, "auto_start")


classes = (
    MPQ_PT_main,
    MPQ_PT_options,
)


def register():
    pass


def unregister():
    pass

