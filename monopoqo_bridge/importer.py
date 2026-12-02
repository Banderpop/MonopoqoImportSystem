# SPDX-License-Identifier: GPL-3.0-or-later
"""Import a downloaded Monopoqo order into the current Blender scene."""

from __future__ import annotations

import math
import re
import time
from pathlib import Path

import bpy
from mathutils import Vector

from . import bridge_server

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tga", ".gif"}


def _clean_order_name(value: str) -> str:
    name = str(value or "").strip().lstrip("#").strip()
    name = re.sub(r"[\\/:*?\"<>|]+", "_", name)
    return name or "Order"


def _unique_collection_name(base: str) -> str:
    if bpy.data.collections.get(base) is None:
        return base
    index = 2
    while bpy.data.collections.get(f"{base}.{index:03d}") is not None:
        index += 1
    return f"{base}.{index:03d}"


def _remove_previous_collection(name: str):
    collection = bpy.data.collections.get(name)
    if collection is None:
        return
    if not collection.get("monopoqo_collection"):
        raise RuntimeError(
            f'A collection named "{name}" already exists and was not created by this add-on'
        )
    for obj in list(collection.all_objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.collections.remove(collection)


def _ensure_collection(name: str, order_number: str, replace_existing: bool, order_id=None):
    if replace_existing:
        _remove_previous_collection(name)
    else:
        name = _unique_collection_name(name)

    collection = bpy.data.collections.get(name)
    if collection is None:
        collection = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(collection)
    collection["monopoqo_collection"] = True
    collection["monopoqo_order"] = order_number
    if order_id is not None:
        collection["monopoqo_order_id"] = order_id
    return collection


def _move_to_collection(obj, collection):
    if collection not in obj.users_collection:
        collection.objects.link(obj)
    for owner in list(obj.users_collection):
        if owner != collection:
            owner.objects.unlink(obj)


def _import_model(path: Path, name: str, collection, file_id=None, item_id=None):
    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=str(path))
    created = [obj for obj in bpy.data.objects if obj not in before]
    meshes = [obj for obj in created if obj.type == "MESH"]
    if not meshes:
        for obj in created:
            bpy.data.objects.remove(obj, do_unlink=True)
        raise RuntimeError(f"OBJ contains no mesh: {path.name}")
    for obj in created:
        if obj.type != "MESH":
            bpy.data.objects.remove(obj, do_unlink=True)

    view_layer = bpy.context.view_layer
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.select_set(True)
    view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    model = view_layer.objects.active
    if model is None:
        raise RuntimeError(f"Could not join imported OBJ: {path.name}")

    bpy.ops.object.select_all(action="DESELECT")
    model.select_set(True)
    view_layer.objects.active = model
    _move_to_collection(model, collection)
    model.name = name
    model.data.name = f"{name}_mesh"
    model["monopoqo_order"] = collection.get("monopoqo_order", "")
    model["monopoqo_source"] = "selected_mesh"
    model["monopoqo_source_file"] = path.name
    if file_id is not None:
        model["monopoqo_file_id"] = file_id
    if item_id is not None:
        model["monopoqo_item_id"] = item_id
    return model


def _load_image(path: Path, name: str):
    if path.suffix.lower() not in IMAGE_EXTENSIONS:
        return None
    image = bpy.data.images.load(str(path), check_existing=False)
    image.name = name
    return image


def _model_bounds(model):
    points = [model.matrix_world @ Vector(corner) for corner in model.bound_box]
    min_x = min(point.x for point in points)
    max_x = max(point.x for point in points)
    min_y = min(point.y for point in points)
    max_y = max(point.y for point in points)
    min_z = min(point.z for point in points)
    max_z = max(point.z for point in points)
    return {
        "min_x": min_x,
        "max_x": max_x,
        "center_y": (min_y + max_y) * 0.5,
        "center_z": (min_z + max_z) * 0.5,
        "max_dim": max(max_x - min_x, max_y - min_y, max_z - min_z, 0.001),
    }


def _add_image_empty(image, name: str, location, display_size: float, collection, model_name: str):
    bpy.ops.object.empty_add(type="IMAGE", location=location)
    empty = bpy.context.view_layer.objects.active
    if empty is None:
        raise RuntimeError("Could not create image empty")
    _move_to_collection(empty, collection)
    empty.name = name
    empty.data = image
    empty.empty_display_size = display_size
    empty.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    empty.use_empty_image_alpha = True
    empty.show_empty_image_perspective = True
    empty["monopoqo_order"] = collection.get("monopoqo_order", "")
    empty["monopoqo_model"] = model_name
    empty["monopoqo_source"] = "reference_image"
    return empty


def import_job(job, replace_existing=True, image_size=0.35, pack_images=True):
    order_number = _clean_order_name(job.get("order_number"))
    bridge_server.set_state(
        status="importing",
        order=order_number,
        message="Importing into Blender...",
        collection=order_number,
    )

    items = job.get("items") or []
    flattened = []
    for item in items:
        for model in item.get("models") or []:
            flattened.append((item, model))
    total_models = len(flattened)
    if total_models == 0:
        raise RuntimeError("The order contains no selected white-model files")

    collection = _ensure_collection(
        order_number,
        order_number,
        replace_existing,
        order_id=job.get("order_id"),
    )
    model_names = {}
    model_objects = {}
    errors = []

    for index, (item, model_info) in enumerate(flattened, start=1):
        model_name = order_number if total_models == 1 else f"{order_number}-{index}"
        try:
            obj = _import_model(
                Path(model_info["path"]),
                model_name,
                collection,
                file_id=model_info.get("file_id"),
                item_id=item.get("id"),
            )
            bpy.context.view_layer.update()
            model_names[id(model_info)] = model_name
            model_objects[id(model_info)] = obj
        except Exception as exc:
            errors.append(f"{model_name}: {exc}")
            continue

    imported_models = list(model_objects.values())
    if not imported_models:
        raise RuntimeError("; ".join(errors) or "No models could be imported")

    imported_images = 0
    for item in items:
        models = item.get("models") or []
        images = item.get("images") or []
        if not models or not images:
            continue
        first_model = models[0]
        model_obj = model_objects.get(id(first_model))
        model_name = model_names.get(id(first_model))
        if model_obj is None or not model_name:
            continue
        bounds = _model_bounds(model_obj)
        display = max(bounds["max_dim"] * float(image_size), 0.05)
        offset = display * 1.15
        for index, image_info in enumerate(images, start=1):
            image_name = f"{model_name}_ref{index}"
            try:
                image = _load_image(Path(image_info["path"]), image_name)
                if image is None:
                    errors.append(f"{image_name}: unsupported image format")
                    continue
                if pack_images:
                    try:
                        image.pack()
                    except RuntimeError:
                        pass
                location = (
                    bounds["max_x"] + offset * index,
                    bounds["center_y"],
                    bounds["center_z"],
                )
                _add_image_empty(
                    image,
                    image_name,
                    location,
                    display,
                    collection,
                    model_name,
                )
                imported_images += 1
            except Exception as exc:
                errors.append(f"{image_name}: {exc}")

    bpy.ops.object.select_all(action="DESELECT")
    for obj in imported_models:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = imported_models[-1]

    scene = bpy.context.scene
    scene["monopoqo_last_order"] = order_number
    scene["monopoqo_last_collection"] = collection.name
    scene["monopoqo_last_import"] = int(time.time())

    message = f"Imported {len(imported_models)} model(s) and {imported_images} reference image(s)"
    if errors:
        message += f" ({len(errors)} warning(s))"
    bridge_server.set_state(
        status="done",
        order=order_number,
        message=message,
        models=len(imported_models),
        images=imported_images,
        collection=collection.name,
    )
    print("Monopoqo Bridge:", message)
    for error in errors:
        print("Monopoqo Bridge warning:", error)
    return collection
