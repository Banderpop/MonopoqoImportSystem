# SPDX-License-Identifier: GPL-3.0-or-later
"""Add-on preferences for the ZBrush OBJ Bridge."""

from __future__ import annotations

import os

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import AddonPreferences

from . import core


class ZBRIDGE_AddonPreferences(AddonPreferences):
    bl_idname = __package__

    zbrush_path: StringProperty(
        name="ZBrush Executable",
        description="Path to ZBrush.exe (Windows) or ZBrush.app (macOS)",
        subtype="FILE_PATH",
        default="",
    )
    export_dir: StringProperty(
        name="Export Folder",
        description="Where OBJ files and ZBrush import scripts are written (leave empty for Documents/BlenderToZBrush)",
        subtype="DIR_PATH",
        default="",
    )
    auto_launch: BoolProperty(
        name="Launch ZBrush Automatically",
        description="Start ZBrush 2026.1+ with a generated Python import script after exporting. Turn this off to only write the OBJ",
        default=True,
    )
    apply_modifiers: BoolProperty(
        name="Apply Modifiers",
        description="Export the evaluated mesh with modifiers applied",
        default=True,
    )
    triangulate: BoolProperty(
        name="Triangulate",
        description="Convert n-gons to triangles before export. Safer for unusual meshes",
        default=False,
    )
    export_materials: BoolProperty(
        name="Export Materials / Textures",
        description="Write an MTL file and copy image textures next to the OBJ",
        default=False,
    )
    export_object_groups: BoolProperty(
        name="Preserve Object Groups",
        description="Write each selected object as an OBJ group (ZBrush shows these as polygroups)",
        default=True,
    )

    def draw(self, context):
        layout = self.layout

        box = layout.box()
        box.label(text="ZBrush", icon="TOOL_SETTINGS")
        row = box.row(align=True)
        row.prop(self, "zbrush_path", text="")
        row.operator("zbrush_bridge.detect_zbrush", text="Auto-detect", icon="VIEWZOOM")
        row.operator("zbrush_bridge.locate_zbrush", text="Browse", icon="FILE_FOLDER")
        if self.zbrush_path and not os.path.exists(bpy.path.abspath(self.zbrush_path)):
            warn = box.row()
            warn.alert = True
            warn.label(text="This ZBrush path does not exist", icon="ERROR")

        box = layout.box()
        box.label(text="Output", icon="FILE_FOLDER")
        row = box.row(align=True)
        row.prop(self, "export_dir", text="")
        row.operator("zbrush_bridge.open_folder", text="Open", icon="FOLDER_REDIRECT")
        box.label(
            text=f"Default: {core.default_export_dir()}",
            icon="INFO",
        )

        box = layout.box()
        box.label(text="Transfer", icon="EXPORT")
        box.prop(self, "auto_launch")
        if self.auto_launch:
            hint = box.row()
            hint.label(text="Close ZBrush before sending; the import script runs at launch.", icon="INFO")

        box = layout.box()
        box.label(text="OBJ Options", icon="MESH_DATA")
        col = box.column(align=True)
        col.prop(self, "apply_modifiers")
        col.prop(self, "triangulate")
        col.prop(self, "export_object_groups")
        col.prop(self, "export_materials")

        layout.separator()
        layout.label(text="Blender 4.2+  |  ZBrush OBJ Bridge 1.0.0", icon="BLENDER")
