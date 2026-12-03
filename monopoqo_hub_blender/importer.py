# SPDX-License-Identifier: GPL-3.0-or-later
"""Import a Monopoqo Hub order payload into Blender."""

from __future__ import annotations

import re
from pathlib import Path

import bpy


def _safe_name(value, fallback="Order"):
    value = re.sub(r"[\\/:*?\"<>|]+", "_", str(value or "")).strip()
    return value or fallback


def _remove_previous_collection(name):
    collection = bpy.data.collections.get(name)
    if collection is None:
        return
    if not collection.get("monopoqo_collection"):
        return
    for obj in list(collection.all_objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.collections.remove(collection)


def _ensure_collection(name):
    _remove_previous_collection(name)
    collection = bpy.data.collections.get(name)
    if collection is None:
        collection = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(collection)
    collection["monopoqo_collection"] = True
    return collection


def _move_to_collection(obj, collection):
    if collection not in obj.users_collection:
        collection.objects.link(obj)
    for owner in list(obj.users_collection):
        if owner != collection:
            owner.objects.unlink(obj)


def _import_obj(path, name, collection, order, order_id, item_id):
    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=str(path))
    created = [obj for obj in bpy.data.objects if obj not in before]
    meshes = [obj for obj in created if obj.type == "MESH"]
    if not meshes:
        for obj in created:
            bpy.data.objects.remove(obj, do_unlink=True)
        raise RuntimeError(f"OBJ contains no mesh: {path}")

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
        raise RuntimeError(f"Could not import OBJ: {path}")

    bpy.ops.object.select_all(action="DESELECT")
    model.select_set(True)
    view_layer.objects.active = model
    _move_to_collection(model, collection)
    model.name = name
    model.data.name = f"{name}_mesh"
    model["monopoqo_order"] = order
    model["monopoqo_order_id"] = order_id
    model["monopoqo_item_id"] = item_id
    model["monopoqo_import_source"] = "hub_original_model"
    model["monopoqo_source_obj"] = str(path)
    model["monopoqo_source_folder"] = str(Path(path).parent)
    model["monopoqo_model_name"] = name
    return model


def import_job(job):
    """Import all orders in a Hub job. Returns a summary string."""
    orders = job.get("orders") or []
    if not orders:
        raise RuntimeError("Hub job contains no orders")
    imported = 0
    warnings = []
    last_object = None

    for order in orders:
        order_number = _safe_name(order.get("order_number"), "Order")
        collection_name = _safe_name(order.get("collection") or order_number, order_number)
        collection = _ensure_collection(collection_name)
        collection["monopoqo_order"] = order_number
        items = order.get("items") or []
        for index, item in enumerate(items, start=1):
            model_name = _safe_name(
                item.get("model_name")
                or (order_number if len(items) == 1 else f"{order_number}-{index}"),
                f"{order_number}-{index}",
            )
            obj_path = Path(str(item.get("obj_path") or ""))
            try:
                if not obj_path.is_file():
                    raise RuntimeError(f"OBJ not found: {obj_path}")
                last_object = _import_obj(
                    obj_path,
                    model_name,
                    collection,
                    order_number,
                    order.get("order_id"),
                    item.get("item_id"),
                )
                imported += 1
            except Exception as exc:
                warnings.append(f"{model_name}: {exc}")

    if imported == 0:
        raise RuntimeError("; ".join(warnings) or "No objects imported")
    if last_object is not None:
        bpy.context.view_layer.objects.active = last_object
    summary = f"Imported {imported} object(s) into {len(orders)} collection(s)"
    if warnings:
        summary += f" ({len(warnings)} warning(s))"
    return summary
