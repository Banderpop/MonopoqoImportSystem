# Monopoqo Hub Import（Blender 4.5 插件）

从本地 Monopoqo Hub 接收订单，并把「原始模型」OBJ 导入 Blender。

## 安装

1. 先启动 `monopoqo_hub/start_hub.bat`
2. Blender 4.5：`Edit > Preferences > Add-ons > Install from Disk...`
3. 选择 `monopoqo_hub_blender-0.1.0.zip`
4. 启用 **Monopoqo Hub Import**
5. 3D 视图按 `N`，打开 **Monopoqo** 标签

## 使用

1. Hub 面板中设置订单根目录
2. Blender 插件面板显示 Hub **ONLINE**
3. Edge 选择目的地 **Blender**，点击导入
4. Hub 下载/解压，Blender 插件自动导入
5. 一个订单一个 Collection：
   - 单商品：物体名 `订单号`
   - 多商品：`订单号-1`、`订单号-2`

## 导入规则

- 每个商品取最新的「原始模型」ZIP
- ZIP 必须是 `obj + mtl + jpg`
- 只导入 OBJ，MTL/JPG 由 OBJ 自动引用
- 不创建类别子集合
- 解压后的文件不改名
- `manifest.json` 由 Hub 保存

## 一键上传修改后模型

1. 选择从 Hub 导入的模型
2. 打开 `N > Monopoqo > 修改后模型`
3. 点击 **一键上传修改后模型**
4. 插件会：
   - 保存贴图
   - 生成 ZIP
   - 交给 Hub 上传到该商品的「修改后模型」
   - 自动计算 `2-`、`3-` 前缀
   - 上传后回查文件列表
5. 成功后本地 ZIP 会改名为最终上传文件名

需要 Hub 已经缓存登录 token。  
如果提示登录失效，打开一次订单页面即可刷新。

## 状态

- `ONLINE`：Hub 已连接
- `OFFLINE`：Hub 未启动或地址错误
- `Importing...`：正在导入
- 上传中/上传结果会显示在同一个面板
- 面板可打开 Hub 面板或订单根目录

## 导出修改后模型 ZIP

1. 选择从 Hub 导入的模型
2. 在 `N > Monopoqo > 修改后模型` 点击 **导出当前模型 ZIP**
   - 导出前会先保存当前模型材质里已修改但未落盘的贴图
3. ZIP 生成到订单文件夹下的 `_exports/`：
   ```text
   <订单号>/_exports/<模型名>.zip
   ```
4. ZIP 根目录包含：
   - 当前 Blender 模型重新导出的 OBJ
   - 原 MTL
   - 已保存的 JPG/PNG
5. 导出前保存贴图；重新导出的 OBJ 只写入 ZIP 的临时目录，**不会覆盖原文件夹中的 OBJ**
6. 在订单页面点 **添加修改后模型**，把 ZIP 拖入上传区域

第一版只生成 ZIP，不自动上传，也不计算 `2-`、`3-` 前缀。

## 当前范围

- 只支持 Blender 4.5+
- 只导入原始模型
- 导出只处理当前选中物体
- 不处理 ZBrush
- 不上传修改后模型
- 批量导入后续加入
