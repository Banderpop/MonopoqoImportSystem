# SPDX-License-Identifier: GPL-3.0-or-later
"""Preferences for the Monopoqo Hub Blender client."""

from __future__ import annotations

import bpy
from bpy.props import StringProperty
from bpy.types import AddonPreferences


class MPQ_AddonPreferences(AddonPreferences):
    bl_idname = __package__

    hub_url: StringProperty(
        name="Hub URL",
        description="Local Monopoqo Hub address",
        default="http://127.0.0.1:8790",
    )

    def draw(self, context):
        layout = self.layout
        box = layout.box()
        box.label(text="Monopoqo Hub", icon="URL")
        box.prop(self, "hub_url")
        box.label(text="Start the Hub with monopoqo_hub/start_hub.bat", icon="INFO")
