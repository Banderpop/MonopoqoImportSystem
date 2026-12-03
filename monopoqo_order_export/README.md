# Monopoqo Order Bridge（Edge 扩展）

Edge 右下角选择目的地：

- **本地**：沿用本地导出（已选白模 OBJ + 原始文件图片）
- **Blender**：把当前订单发送到本地 Monopoqo Hub，由 Hub 下载并让 Blender 导入
- **ZBrush**：待接入

## 安装

1. Edge 打开 `edge://extensions`
2. 开启 **开发人员模式**
3. 点击 **加载解压缩的扩展**
4. 选择本目录 `monopoqo_order_export`

## 使用

1. 打开 `https://order.monopoqo.com/orders` 并登录
2. 点开一个订单
3. 右下角用 `‹` / `›` 切换目的地
4. 点中间按钮执行

### 本地

- 第一次或没有文件夹时打开导出页
- 设置文件夹后后台导出，不切页
- 批量：当前页全部订单（仅本地）

### Blender

- 需要 Monopoqo Hub 正在运行
- 需要 Blender 4.5 已打开并启用 Monopoqo Hub Import 插件
- 不满足时 Hub 会拒绝，**不会下载文件**
- 每个商品下方会显示模型版本栏
- 栏内直接列出「原始模型」和「修改后模型」的 ZIP，按上传时间从旧到新排列
- 默认选中最新版本
- 直接点击某个版本即可选择，不需要拖动滑块
- 每行最左侧有 **不导入**；选中后本次导入跳过该商品
- 选中修改后模型时，直接导入它的 OBJ
- 没有打开订单详情时自动收起
- 重复导入时弹出确认，确认后才覆盖原订单文件夹
- 打开页面时会把登录 token 交给 Hub，用于 Blender 后台一键上传

### ZBrush

- Hub 下载「已选白模」OBJ
- Hub 生成 ZBrush 任务脚本
- 在 ZBrush 点击 `ZPlugin > Monopoqo > Import`
- Hub 不启动 ZBrush

需要先安装 ZBrush 插件，见 `monopoqo_zbrush/README.md`。

## 目录

```text
<Hub 根目录>/<订单号>/
├── xxx.obj
├── xxx.mtl
├── xxx.jpg
├── manifest.json
└── _source/
```

多商品时使用 `订单号-1`、`订单号-2` 子文件夹。

## 说明

- 扩展需要 `<all_urls>` 权限，用于读取图片 CDN 和本地 Hub。
- 登录 token 只用于请求 Monopoqo API 和发送给本地 Hub，不保存。
- 图片无法自动下载时，导出页会列出链接，右键另存为。
