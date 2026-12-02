# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar panel and menu entries for the ZBrush OBJ Bridge."""

from __future__ import annotations

from pathlib import Path

import bpy
from bpy.types import Panel

from . import core


class ZBRIDGE_PT_main(Panel):
    bl_idname = "ZBRIDGE_PT_main"
    bl_label = "ZBrush Bridge"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "ZBrush"

    def draw(self, context):
        layout = self.layout
        prefs = core.get_prefs(context)
        if prefs is None:
            layout.label(text="Add-on is not enabled", icon="ERROR")
            return

        selected = [obj for obj in context.selected_objects if obj.type == "MESH"]
        if selected:
            layout.label(text=f"{len(selected)} mesh object(s) selected", icon="MESH_DATA")
        else:
            layout.label(text="Select a mesh object first", icon="INFO")

        column = layout.column()
        column.scale_y = 1.45
        column.operator("zbrush_bridge.send_selected", icon="EXPORT")

        if prefs.auto_launch:
            layout.label(text="Close ZBrush before sending", icon="INFO")

        path_value = (prefs.zbrush_path or "").strip()
        path_exists = bool(path_value) and Path(bpy.path.abspath(path_value)).exists()
        if path_exists:
            row = layout.row()
            row.label(text=f"ZBrush: {core.zbrush_label(path_value)}", icon="CHECKMARK")
            year = core.zbrush_year(path_value)
            if year is not None and year < 2026:
                layout.label(text=f"ZBrush {year}: legacy OBJ mode", icon="INFO")
        else:
            box = layout.box()
            box.alert = True
            box.label(text="ZBrush path is not set", icon="ERROR")
            row = box.row(align=True)
            row.operator("zbrush_bridge.detect_zbrush", text="Auto-detect")
            row.operator("zbrush_bridge.locate_zbrush", text="Browse")

        if core.LAST.get("obj"):
            box = layout.box()
            box.label(text="Last export", icon="FILE_FOLDER")
            box.label(text=Path(core.LAST["obj"]).name)
            count = len(core.LAST.get("names", []))
            if count:
                box.label(text=f"{count} object(s)", icon="MESH_DATA")
            row = box.row(align=True)
            row.operator("zbrush_bridge.open_folder", text="Open Folder", icon="FOLDER_REDIRECT")
            row.operator("zbrush_bridge.copy_path", text="Copy Path", icon="COPYDOWN")

        layout.separator()
        props = layout.operator("preferences.addon_show", text="Add-on Preferences", icon="PREFERENCES")
        props.module = __package__


class ZBRIDGE_PT_options(Panel):
    bl_parent_id = "ZBRIDGE_PT_main"
    bl_idname = "ZBRIDGE_PT_options"
    bl_label = "Export Options"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "ZBrush"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        prefs = core.get_prefs(context)
        if prefs is None:
            return
        column = layout.column(align=True)
        column.prop(prefs, "auto_launch")
        column.prop(prefs, "apply_modifiers")
        column.prop(prefs, "triangulate")
        column.prop(prefs, "export_object_groups")
        column.prop(prefs, "export_materials")


def _draw_object_menu(self, context):
    if any(obj.type == "MESH" for obj in context.selected_objects):
        self.layout.operator(
            "zbrush_bridge.send_selected",
            text="Send to ZBrush",
            icon="EXPORT",
        )


def _draw_file_menu(self, context):
    if any(obj.type == "MESH" for obj in context.selected_objects):
        self.layout.operator(
            "zbrush_bridge.send_selected",
            text="Send to ZBrush (OBJ)",
            icon="EXPORT",
        )


classes = (
    ZBRIDGE_PT_main,
    ZBRIDGE_PT_options,
)


def register():
    bpy.types.VIEW3D_MT_object.append(_draw_object_menu)
    if hasattr(bpy.types, "TOPBAR_MT_file_export"):
        bpy.types.TOPBAR_MT_file_export.append(_draw_file_menu)


def unregister():
    bpy.types.VIEW3D_MT_object.remove(_draw_object_menu)
    if hasattr(bpy.types, "TOPBAR_MT_file_export"):
        bpy.types.TOPBAR_MT_file_export.remove(_draw_file_menu)
