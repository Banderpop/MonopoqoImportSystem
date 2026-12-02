# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the modified-model ZIP for a Blender object imported from a Hub order."""

from __future__ import annotations

import re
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


def save_object_textures(obj):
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


def export_modified_zip(obj):
    save_object_textures(obj)
    source_folder = Path(str(obj.get("monopoqo_source_folder") or ""))
    source_obj = Path(str(obj.get("monopoqo_source_obj") or ""))
    if not source_obj.is_file():
        raise RuntimeError("Source OBJ not found; re-import the order from Hub")
    folder = source_folder if source_folder.is_dir() else source_obj.parent
    files = _model_files(folder, source_obj)
    if not any(path.suffix.lower() == ".obj" for path in files):
        raise RuntimeError("No OBJ in the current model folder")
    if not any(path.suffix.lower() == ".mtl" for path in files):
        raise RuntimeError("No MTL in the current model folder")
    if not any(path.suffix.lower() in {".jpg", ".jpeg", ".png"} for path in files):
        raise RuntimeError("No JPG/PNG texture in the current model folder")

    model_name = safe_name(obj.get("monopoqo_model_name") or obj.name, "model")
    order_dir = _order_dir(folder, source_obj)
    export_dir = order_dir / "_exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    target = export_dir / f"{model_name}.zip"

    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for file in files:
            archive.write(file, arcname=file.name)
    return target


def reveal(path):
    try:
        bpy.ops.wm.path_open(filepath=str(Path(path).parent))
    except Exception:
        pass
