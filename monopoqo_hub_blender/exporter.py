# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the modified-model ZIP for a Blender object imported from a Hub order."""

from __future__ import annotations

import re
import shutil
import time
import uuid
import zipfile
from pathlib import Path

import bpy


def safe_name(value, fallback="model"):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", str(value or "")).strip(" .")
    return value[:160] or fallback


def _order_dir(source_folder, source_obj):
    folder = Path(source_folder)
    if (folder / "manifest.json").is_file():
        return folder
    if (folder.parent / "manifest.json").is_file():
        return folder.parent
    return source_obj.parent


def _model_files(folder, obj_path):
    """Return the OBJ/MTL/image files at the model folder root, unchanged."""
    folder = Path(folder)
    obj_path = Path(obj_path)
    files = []
    if obj_path.is_file():
        files.append(obj_path)
    for suffix in (".obj", ".mtl", ".jpg", ".jpeg", ".png"):
        for candidate in sorted(folder.glob(f"*{suffix}")):
            if candidate.is_file() and candidate not in files:
                # The selected object's source OBJ wins over similarly named files.
                if suffix == ".obj" and candidate != obj_path:
                    continue
                files.append(candidate)
    return files


def _material_images(obj):
    images = []
    seen = set()
    for slot in obj.material_slots:
        material = slot.material
        if material is None:
            continue
        tree = getattr(material, "node_tree", None)
        if tree is None:
            continue
        for node in tree.nodes:
            image = getattr(node, "image", None)
            if node.type == "TEX_IMAGE" and image is not None:
                key = image.name_full
                if key not in seen:
                    seen.add(key)
                    images.append(image)
    return images


def save_object_textures(obj, folder=None):
    """Save dirty texture images used by the current object to their files."""
    saved = []
    for image in _material_images(obj):
        if image.source != "FILE":
            continue
        if not image.filepath:
            continue
        if not image.is_dirty:
            continue
        path = Path(bpy.path.abspath(image.filepath))
        if folder is not None:
            try:
                path.resolve().relative_to(Path(folder).resolve())
            except ValueError as exc:
                raise RuntimeError(
                    f"Texture {image.name} is outside the model folder: {path}"
                ) from exc
        try:
            image.save()
        except Exception as exc:
            raise RuntimeError(
                f"Could not save texture {image.name} to {path}: {exc}"
            ) from exc
        saved.append(path)
    return saved


def _find_mtl(folder, source_obj):
    folder = Path(folder)
    if source_obj.is_file():
        try:
            for line in source_obj.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.lower().startswith("mtllib "):
                    name = line[7:].strip().strip('"')
                    candidate = folder / name
                    if candidate.is_file():
                        return candidate
        except OSError:
            pass
    candidates = sorted(folder.glob("*.mtl"))
    return candidates[0] if candidates else None


def _export_staged_obj(obj, source_obj, folder, stage):
    mtl = _find_mtl(folder, source_obj)
    if mtl is None:
        raise RuntimeError("No MTL in the current model folder")
    target = stage / source_obj.name
    selected_before = list(bpy.context.selected_objects)
    active_before = bpy.context.view_layer.objects.active
    try:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.wm.obj_export(
            filepath=str(target),
            export_selected_objects=True,
            apply_modifiers=True,
            export_uv=True,
            export_normals=True,
            export_materials=True,
            export_triangulated_mesh=False,
            export_object_groups=False,
            export_material_groups=False,
            export_vertex_groups=False,
            export_smooth_groups=False,
            forward_axis="NEGATIVE_Z",
            up_axis="Y",
            global_scale=1.0,
        )
    except Exception as exc:
        raise RuntimeError(f"Could not export OBJ: {exc}") from exc
    finally:
        bpy.ops.object.select_all(action="DESELECT")
        for item in selected_before:
            item.select_set(True)
        bpy.context.view_layer.objects.active = active_before

    lines = target.read_text(encoding="utf-8", errors="ignore").splitlines()
    replaced = False
    for index, line in enumerate(lines):
        if line.lower().startswith("mtllib "):
            lines[index] = f"mtllib {mtl.name}"
            replaced = True
            break
    if not replaced:
        lines.insert(0, f"mtllib {mtl.name}")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    generated_mtl = target.with_suffix(".mtl")
    if not generated_mtl.is_file():
        raise RuntimeError("Blender did not create an MTL for the exported OBJ")
    final_mtl = stage / mtl.name
    if generated_mtl != final_mtl:
        shutil.copyfile(generated_mtl, final_mtl)

    # Blender may write absolute texture paths. Replace map_* lines with the
    # original MTL references so the ZIP remains relative and portable.
    try:
        original_lines = mtl.read_text(encoding="utf-8", errors="ignore").splitlines()
        original_maps = {}
        for line in original_lines:
            if line.lower().startswith("map_"):
                original_maps[line.split(None, 1)[0].lower()] = line
        generated_lines = final_mtl.read_text(
            encoding="utf-8", errors="ignore"
        ).splitlines()
        normalized = []
        for line in generated_lines:
            lower = line.lower()
            if lower.startswith("map_"):
                key = line.split(None, 1)[0].lower()
                if key in original_maps:
                    normalized.append(original_maps[key])
                    continue
                parts = line.split()
                if len(parts) >= 2:
                    normalized.append(f"{parts[0]} {Path(parts[-1]).name}")
                    continue
            normalized.append(line)
        if "map_kd" not in {
            line.split(None, 1)[0].lower()
            for line in normalized
            if line.lower().startswith("map_")
        } and "map_kd" in original_maps:
            with_map = []
            for line in normalized:
                with_map.append(line)
                if line.lower().startswith("newmtl "):
                    with_map.append(original_maps["map_kd"])
            normalized = with_map
        if normalized != generated_lines:
            final_mtl.write_text(
                "\n".join(normalized) + "\n", encoding="utf-8"
            )
    except OSError:
        pass
    return target, final_mtl


def export_modified_zip(obj):
    source_folder = Path(str(obj.get("monopoqo_source_folder") or ""))
    source_obj = Path(str(obj.get("monopoqo_source_obj") or ""))
    if not source_obj.is_file():
        raise RuntimeError("Source OBJ not found; re-import the order from Hub")
    folder = source_folder if source_folder.is_dir() else source_obj.parent
    save_object_textures(obj, folder)
    files = _model_files(folder, source_obj)
    images = [
        path
        for path in files
        if path.suffix.lower() in {".jpg", ".jpeg", ".png"}
    ]
    if not any(path.suffix.lower() == ".mtl" for path in files):
        raise RuntimeError("No MTL in the current model folder")
    if not images:
        raise RuntimeError("No JPG/PNG texture in the current model folder")

    model_name = safe_name(obj.get("monopoqo_model_name") or obj.name, "model")
    order_dir = _order_dir(folder, source_obj)
    export_dir = order_dir / "_exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    target = export_dir / f"{model_name}.zip"
    temp_zip = export_dir / f".{model_name}.{uuid.uuid4().hex}.tmp.zip"
    stage = export_dir / f".stage_{uuid.uuid4().hex}"
    stage.mkdir(parents=True, exist_ok=False)
    try:
        staged_obj, mtl = _export_staged_obj(obj, source_obj, folder, stage)
        with zipfile.ZipFile(temp_zip, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(staged_obj, arcname=source_obj.name)
            archive.write(mtl, arcname=mtl.name)
            for image in images:
                archive.write(image, arcname=image.name)
        try:
            if target.exists():
                target.unlink()
            temp_zip.replace(target)
        except OSError:
            fallback = export_dir / f"{model_name}-{time.strftime('%Y%m%d-%H%M%S')}.zip"
            temp_zip.replace(fallback)
            target = fallback
    finally:
        shutil.rmtree(stage, ignore_errors=True)
        try:
            temp_zip.unlink(missing_ok=True)
        except OSError:
            pass
    return target

def reveal(path):
    try:
        bpy.ops.wm.path_open(filepath=str(Path(path).parent))
    except Exception:
        pass
