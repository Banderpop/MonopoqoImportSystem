# SPDX-License-Identifier: GPL-3.0-or-later
"""One-click upload of the modified model ZIP to Monopoqo via the Hub."""

from __future__ import annotations

from pathlib import Path

from . import client, exporter


def build_zip(obj):
    return exporter.export_modified_zip(obj)


def upload_zip(order_id, item_id, order_number, model_name, zip_path, hub_url):
    zip_path = Path(zip_path)
    response = client.upload_modified(
        hub_url,
        {
            "order_id": order_id,
            "item_id": item_id,
            "order_number": order_number or "",
            "zip_path": str(zip_path),
            "model_name": model_name,
        },
    )
    if not response or not response.get("ok"):
        raise RuntimeError((response or {}).get("error") or "Hub 拒绝了上传")

    final_name = str(response.get("file_name") or "")
    if final_name:
        target = zip_path.with_name(final_name)
        if target != zip_path:
            try:
                zip_path.replace(target)
                zip_path = target
            except OSError:
                pass
    verified = bool(response.get("verified"))
    message = f"上传成功：{final_name or zip_path.name}"
    if not verified:
        message += "（未能在文件列表确认，请刷新订单页面检查）"
    return message, zip_path


def build_and_upload(obj, hub_url):
    order_id = obj.get("monopoqo_order_id")
    item_id = obj.get("monopoqo_item_id")
    if order_id is None or item_id is None:
        raise RuntimeError("当前模型没有关联订单，请重新从 Hub 导入")
    zip_path = build_zip(obj)
    return upload_zip(
        order_id,
        item_id,
        obj.get("monopoqo_order") or "",
        obj.get("monopoqo_model_name") or obj.name,
        zip_path,
        hub_url,
    )
