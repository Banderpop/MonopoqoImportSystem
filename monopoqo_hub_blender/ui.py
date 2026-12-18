# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar panel for the Monopoqo Hub Blender client."""

from __future__ import annotations

import sys

import bpy
from bpy.types import Panel


class MPQ_PT_main(Panel):
    bl_idname = "MPQ_PT_main"
    bl_label = "Monopoqo Hub"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Monopoqo"

    def draw(self, context):
        layout = self.layout
        addon = context.preferences.addons.get(__package__)
        prefs = addon.preferences if addon else None
        root = sys.modules.get(__package__)
        state = root.get_state() if root else {}

        box = layout.box()
        row = box.row()
        row.label(text="Hub", icon="URL")
        row.label(
            text="ONLINE" if state.get("online") else "OFFLINE",
            icon="CHECKMARK" if state.get("online") else "ERROR",
        )
        if state.get("upload_ok") is False:
            alert = layout.box()
            alert.alert = True
            alert.label(
                text="\u4e0a\u4f20\u5931\u8d25\uff0c\u6587\u4ef6\u672a\u786e\u8ba4\u4e0a\u4f20",
                icon="ERROR",
            )
            if state.get("upload_message"):
                alert.label(text=state["upload_message"], icon="INFO")
            retry = alert.row()
            retry.operator(
                "monopoqo.upload_modified",
                text="\u91cd\u8bd5\u4e0a\u4f20",
                icon="FILE_REFRESH",
            )
        if state.get("busy"):
            box.label(text="Importing...", icon="IMPORT")
        message = state.get("message") or "Waiting for Hub"
        box.label(text=message, icon="INFO")
        if state.get("root"):
            box.label(text=state["root"], icon="FILE_FOLDER")

        row = layout.row(align=True)
        row.operator("monopoqo.check_now", text="Check Now", icon="FILE_REFRESH")
        row.operator("monopoqo.open_dashboard", text="Dashboard", icon="URL")

        row = layout.row(align=True)
        row.operator("monopoqo.open_root", text="Open Root", icon="FILE_FOLDER")

        box = layout.box()
        box.label(text="\u4fee\u6539\u540e\u6a21\u578b", icon="FILE_ARCHIVE")
        active = context.active_object
        if active is not None and active.get("monopoqo_source_obj"):
            box.operator(
                "monopoqo.export_modified_zip",
                text="\u5bfc\u51fa\u5f53\u524d\u6a21\u578b ZIP",
                icon="EXPORT",
            )
            if (
                active.get("monopoqo_order_id") is not None
                and active.get("monopoqo_item_id") is not None
            ):
                upload_row = box.row()
                upload_row.enabled = not bool(state.get("uploading"))
                if state.get("upload_ok") is False:
                    upload_row.alert = True
                upload_row.operator(
                    "monopoqo.upload_modified",
                    text="\u4e00\u952e\u4e0a\u4f20\u4fee\u6539\u540e\u6a21\u578b",
                    icon="EXPORT",
                )
                if state.get("upload_message") and state.get("upload_ok") is not False:
                    icon = "CHECKMARK" if state.get("upload_ok") else "ERROR"
                    box.label(text=state["upload_message"], icon=icon)
            else:
                box.label(
                    text="\u91cd\u65b0\u5bfc\u5165\u540e\u53ef\u7528\u4e00\u952e\u4e0a\u4f20",
                    icon="INFO",
                )
            box.label(
                text="\u6e90\u6587\u4ef6\u4e0d\u8986\u76d6\uff0cZIP \u4f7f\u7528\u5f53\u524d OBJ",
                icon="INFO",
            )
        else:
            box.label(
                text="\u8bf7\u9009\u62e9\u4e00\u4e2a\u4ece Hub \u5bfc\u5165\u7684\u6a21\u578b",
                icon="INFO",
            )

        if prefs is not None:
            box = layout.box()
            box.label(text="Connection", icon="SETTINGS")
            box.prop(prefs, "hub_url")
            props = layout.operator(
                "preferences.addon_show",
                text="Add-on Preferences",
                icon="PREFERENCES",
            )
            props.module = __package__


classes = (
    MPQ_PT_main,
)


def register():
    pass


def unregister():
    pass
