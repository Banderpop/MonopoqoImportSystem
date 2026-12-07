# Monopoqo 订单桥（Hub A）

当前版本整合为三层：

```text
Edge 扩展
  ├─ 本地导出
  ├─ Blender → 本地 Hub
  └─ ZBrush（待接入）

本地 Hub (127.0.0.1:8790)
  ├─ 根目录管理
  ├─ 下载/解压原始模型 ZIP
  ├─ 生成 manifest
  └─ 任务队列

Blender 4.5 插件
  └─ 从 Hub 接收任务并导入 Collection
```

## 交付文件

- **完整 Blender 分发包（推荐）**：
  [monopoqo_blender_suite-1.1.4.zip](https://github.com/Banderpop/MonopoqoImportSystem/releases/download/v1.1.4/monopoqo_blender_suite-1.1.4.zip)
- 本地 Hub 1.5.5：
  [monopoqo_hub-1.5.5.zip](https://github.com/Banderpop/MonopoqoImportSystem/releases/download/v1.1.4/monopoqo_hub-1.5.5.zip)
- Blender 插件 0.3.5：
  [monopoqo_hub_blender-0.3.5.zip](https://github.com/Banderpop/MonopoqoImportSystem/releases/download/v1.1.4/monopoqo_hub_blender-0.3.5.zip)
- Edge 扩展 2.6.1：
  [monopoqo_order_bridge-2.6.1.zip](https://github.com/Banderpop/MonopoqoImportSystem/releases/download/v1.1.4/monopoqo_order_bridge-2.6.1.zip)
- ZBrush 插件：
  [monopoqo_zbrush_plugin-0.1.2.zip](https://github.com/Banderpop/MonopoqoImportSystem/releases/download/v1.1.4/monopoqo_zbrush_plugin-0.1.2.zip)
- 发布页：
  https://github.com/Banderpop/MonopoqoImportSystem/releases/tag/v1.1.4

## 启动顺序

1. 解压完整分发包，运行根目录 `start_hub.bat`
2. 在 Hub 面板选择订单根目录
3. Blender 4.5 安装并启用 **Monopoqo Hub Import**
4. 确认 Blender 插件显示 `ONLINE`
5. Edge 加载 `monopoqo_order_export` 文件夹
6. 订单页面右下角切换到 **Blender** 或 **ZBrush**
   - Blender：需要 Blender 插件在线
   - ZBrush：需要先安装 `MonopoqoImport.zsc`，然后在 ZBrush 点 `ZPlugin > Monopoqo > Import`

## Blender 导入规则

- Blender 未打开/插件未启用：Hub 直接拒绝，不下载
- 每个商品取最新的「原始模型」ZIP
- ZIP 固定为 `obj + mtl + jpg`
- 解压后文件不改名；只导入 OBJ，贴图自动引用
- 一个订单一个 Collection
- 单商品：`订单号`
- 多商品：`订单号-1`、`订单号-2`
- 不建类别子集合

## 模型版本选择

Edge 切到 **Blender** 后，每个商品下方会出现模型版本栏：

- 左侧是旧版本，右侧是最新版本
- 同时包含「原始模型」和「修改后模型」
- 默认选中最新的模型
- 直接点击版本即可选择，不需要拖动滑块
- 每行最左侧有 **不导入**，选中后本次跳过该商品
- 选中修改后模型时，Blender 直接导入它的 OBJ
- 每个商品可以分别选择
- 没有打开订单详情时自动收起
- 重复导入时先弹出覆盖确认

## Blender 修改后模型 ZIP

1. 在 Blender 选中从 Hub 导入的模型
2. `N > Monopoqo > 修改后模型 > 导出当前模型 ZIP`
3. ZIP 生成到 `<订单号>/_exports/<模型名>.zip`
4. 导出前保存贴图，并把当前模型重新导出为 ZIP 内的 OBJ，不覆盖源文件夹
5. ZIP 根目录包含当前 OBJ、原 MTL、JPG/PNG
5. 在订单页面点 **添加修改后模型**，拖入 ZIP 上传

第一版不自动上传，也不计算 `2-`、`3-` 前缀。

## 一键上传（开发中）

Blender 面板新增 **一键上传修改后模型**：

- 自动保存贴图并生成 ZIP
- Hub 计算下一个 `2-`、`3-` 前缀
- 上传到「修改后模型」
- 上传后回查文件列表
- 订单页面不需要一直打开，只要 Hub 缓存了 token

## 当前范围

| 功能 | 状态 |
| --- | --- |
| 本地导出 | 已有 |
| Blender 原始模型导入 | 第一版 |
| Blender 修改后模型 ZIP | 第一版 |
| ZBrush 导入 | 第一版（需安装 ZBrush 插件） |
| 修改后模型上传 | 待接入 |
| 批量 Blender/ZBrush | 待接入 |

## 测试状态

已测试：

- Hub 启动、根目录设置、Blender 心跳检查
- Blender 未在线时拒绝下载
- 多商品原始模型 ZIP 下载、校验、解压
- `订单号-1` 子文件夹和 manifest
- Blender 导入 Collection、物体命名、MTL/JPG 引用
- Edge 目的地选择器 JavaScript 语法

**真实订单 + 真实 Blender 4.5 联调还需要按启动顺序实际点一次。**

## 源码与版本

- GitHub：https://github.com/Banderpop/MonopoqoImportSystem
- 当前发布版本：`v1.1.4`
- 版本清单：[versions.json](versions.json)
- 变更记录：[CHANGELOG.md](CHANGELOG.md)

`main` 对应分发包中的 Blender 0.3.5。
实验性的 Blender 0.2.3 保留在分支 `experimental/blender-0.2.3`，不属于当前发布。

## 旧版

`monopoqo_bridge/`、旧 `edge_extension/`、`zbrush_obj_bridge/` 是历史版本，不属于当前交付。
