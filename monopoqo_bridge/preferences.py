# SPDX-License-Identifier: GPL-3.0-or-later
"""Add-on preferences for the Monopoqo order bridge."""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty, StringProperty
from bpy.types import AddonPreferences

from . import bridge_server


class MPQ_AddonPreferences(AddonPreferences):
    bl_idname = __package__

    bridge_port: IntProperty(
        name="Bridge Port",
        description="Localhost port used by the Edge extension",
        default=8787,
        min=1024,
        max=65535,
    )
    bridge_token: StringProperty(
        name="Bridge Token",
        description="Shared secret between Blender and the Edge extension",
        default="",
    )
    auto_start: BoolProperty(
        name="Start Bridge Automatically",
        description="Start the localhost bridge when Blender starts",
        default=True,
    )
    replace_existing: BoolProperty(
        name="Replace Existing Order Collection",
        description="Re-importing an order replaces the collection created by this add-on",
        default=True,
    )
    pack_images: BoolProperty(
        name="Pack Reference Images",
        description="Embed downloaded reference images in the .blend file",
        default=True,
    )
    image_size: FloatProperty(
        name="Image Empty Size",
        description="Reference image size relative to the model's largest dimension",
        default=0.35,
        min=0.05,
        max=2.0,
        subtype="FACTOR",
    )

    def draw(self, context):
        layout = self.layout
        state = bridge_server.get_state()

        box = layout.box()
        box.label(text="Blender Bridge", icon="URL")
        if state.get("running"):
            box.label(text=f"Running on 127.0.0.1:{state.get('port')}", icon="CHECKMARK")
        else:
            box.label(text=state.get("message") or "Bridge is stopped", icon="ERROR")

        box.prop(self, "bridge_port")
        row = box.row(align=True)
        row.prop(self, "bridge_token", text="Token")
        row.operator("monopoqo.copy_token", text="Copy", icon="COPYDOWN")
        row.operator("monopoqo.regenerate_token", text="New", icon="FILE_REFRESH")
        box.prop(self, "auto_start")

        box = layout.box()
        box.label(text="Import", icon="IMPORT")
        box.prop(self, "replace_existing")
        box.prop(self, "pack_images")
        box.prop(self, "image_size")

        layout.separator()
        layout.label(text="Blender 4.5+  |  Monopoqo Bridge 0.2.0", icon="BLENDER")

