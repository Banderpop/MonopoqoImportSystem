# SPDX-License-Identifier: GPL-3.0-or-later
"""ZBrush OBJ Bridge - send selected Blender meshes to ZBrush as OBJ."""

from __future__ import annotations

import bpy

from . import operators, ui
from .preferences import ZBRIDGE_AddonPreferences

bl_info = {
    "name": "ZBrush OBJ Bridge",
    "author": "ZBrush OBJ Bridge Contributors",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "3D Viewport > Sidebar (N) > ZBrush; Object and File > Export menus",
    "description": "Export selected mesh objects as OBJ and open them in ZBrush",
    "category": "Import-Export",
}

classes = (
    ZBRIDGE_AddonPreferences,
    *operators.classes,
    *ui.classes,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    ui.register()


def unregister():
    ui.unregister()
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
