# Monopoqo Hub

Hub A 是一个本地后台服务，负责：

- 接收 Edge 的订单导入请求
- 检查 Blender 4.5 是否在线
- 下载原始模型 ZIP
  - 同时读取订单 item files 和 production-files 中的 `EXTRACTED_MODEL` / `3D_MODEL`
  - 每个商品取最新版本
- 某个商品没有原始模型时跳过该商品，不阻塞同订单其他商品
- 全部商品都没有时才报错，并列出每个商品的文件分类
- 解压并生成订单文件夹和 `manifest.json`
- 把导入任务交给 Blender 插件
- 为 Edge 滑块提供每个商品的「原始模型 + 修改后模型」候选列表

默认地址：`http://127.0.0.1:8790/`

## 启动

双击 `start_hub.bat`。

Hub 压缩包自带 `runtime/` Python，不要求系统安装 Python。启动后会自动打开 Hub 面板。

面板里：

1. 点 **浏览...** 选择订单根目录
2. 确认 Blender 状态为在线
3. 保持 Hub 运行

## 根目录结构

单商品：

```text
<根目录>/<订单号>/
├── xxx.obj
├── xxx.mtl
├── xxx.jpg
├── manifest.json
└── _source/
    └── item-1-xxx.zip
```

多商品：

```text
<根目录>/<订单号>/
├── <订单号>-1/
│   ├── xxx.obj
│   ├── xxx.mtl
│   └── xxx.jpg
├── <订单号>-2/
│   ├── xxx.obj
│   ├── xxx.mtl
│   └── xxx.jpg
├── manifest.json
└── _source/
```

ZIP 内部文件名不会修改。重复导入同一个订单时会**替换原订单文件夹内容**，不会创建 `订单号 (2)`；其中 `_zbrush` 子文件夹会保留，避免 Blender 重导入时清掉 ZBrush 文件。

订单内只有一个非空商品时，模型名和文件夹都不加 `-1`；订单内有两个或以上非空商品时，无论本次实际导入几个，都使用 `订单号-序号`。

多商品时编号对应**订单中的商品顺序**。没有模型的商品：

- 商品页内没有任何文件 → 不当作商品，不占编号
- 商品内有文件但没有原始模型 → 占编号但跳过导入

例如商品 1、3、4 有模型、商品 2 完全空白，则命名为：

```text
订单号-1
订单号-2
订单号-3
```

如果商品 2 有文件但没有原始模型，则：

```text
订单号-1
订单号-3
订单号-4
```

## Blender 在线检查

Hub 只有在最近 6 秒内收到 Blender 插件心跳时才允许下载。

如果 Blender 未打开或 Monopoqo 插件未启用：

```text
Blender 未打开或 Monopoqo 插件未启用；本次不会下载
```

这是预期行为。

## Blender 模型选择

Edge 在 Blender 按钮下方显示每个商品的滑块：

- 候选来自 item files 和 production files
- 包含 `EXTRACTED_MODEL` / `ORIGINAL_MODEL` / `3D_MODEL` / `MODIFIED_MODEL`
- 按 `created_at` 从旧到新排列
- 默认选择最右侧的最新版本
- 导入时 Hub 使用 Edge 选中的文件，而不是固定原始模型
- Edge 选择 **不导入** 的商品会被跳过，但仍保留商品编号空位
- 重复导入同一订单时先返回确认错误，Edge 确认后才覆盖原文件夹

## 一键上传修改后模型

Blender 调用 Hub 的 `/api/upload-modified`：

- Hub 在内存缓存 Edge 传来的 admin token
- 查询已有 `MODIFIED_MODEL` 文件
- 计算下一个 `2-`、`3-` 前缀
- 上传到：
  ```text
  /orders/{order_id}/items/{item_id}/modified-texture-files
  ```
- 上传后回查文件列表确认
- token 只存内存，Hub 重启或超过 8 小时需要重新打开订单页面

## 开发与测试

Hub 只使用 Python 标准库。

```powershell
& "C:\Program Files\Blender Foundation\Blender 4.5\4.5\python\bin\python.exe" monopoqo_hub\hub.py
```

测试时可用环境变量覆盖 API 地址和端口：

```text
MONOPOQO_API_BASE
MONOPOQO_HUB_PORT
```

## 当前范围

- Edge 目的地：本地 / Blender / ZBrush
- 本地：沿用 Edge 导出
- Blender：Hub 下载原始模型并导入
- ZBrush：下载「已选白模」，生成 ZBrush 插件任务脚本
- 上传：待接入
- 批量 Blender/ZBrush：待接入

## ZBrush 2022（方案 B）

Hub 不启动、不关闭 ZBrush，只做两件事：

1. 下载「已选白模」OBJ 到 `<订单号>/_zbrush/`
2. 写入：
   ```text
   C:\Users\Public\Documents\MonopoqoHub\zbrush_current.txt
   ```

然后在 ZBrush 点击：

```text
ZPlugin > Monopoqo > Import
```

多商品时，Hub 生成的 ZScript 会先把每个 OBJ 作为独立 Tool 导入，再逐个 Append 到主 Tool，避免后续导入覆盖前面的 SubTool。

ZBrush 只处理存在「已选白模」的商品，编号与订单商品顺序一致；不要求该商品同时有原始模型。

> 重复测试前请重启 ZBrush，清空旧 Tool，否则 ZBrush 可能保留上次的 SubTool。
> 旧版本已经生成的 `订单号 (2)`、`订单号 (3)` 不会自动删除，可以手动清理。

插件安装见 [monopoqo_zbrush/README.md](../monopoqo_zbrush/README.md)。

Hub 会先检查：

- `ZBrush.exe` 是否存在（自动扫描，当前机器为 `D:\zbrush\ZBrush.exe`）
- `ZStartup\ZPlugs64\MonopoqoImport.zsc` 是否存在

插件未安装时不会下载。
