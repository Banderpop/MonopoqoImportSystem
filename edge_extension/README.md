# Monopoqo → Blender Edge 扩展

这是 Monopoqo 订单系统和 Blender 本地桥接之间的浏览器端。

## 安装（开发版，未上架）

1. Edge 地址栏打开 `edge://extensions`。
2. 打开 **开发人员模式**。
3. 点击 **加载解压缩的扩展**，选择本目录 `edge_extension`。
4. 打开扩展的 **详细信息 > 扩展选项**。

## 配置

在 Blender 的 `N > Monopoqo` 面板查看：

- 端口（默认 `8787`）
- Token（点复制按钮）

把这两个值填进扩展选项，保存，点 **测试连接**。

## 使用

1. 打开 `https://order.monopoqo.com/orders` 并登录。
2. 在订单列表点击订单号，打开订单详情。
3. 点击右下角 **导入 Blender**。

扩展会：

- 从订单列表行读取 order id（点击行时记录）
- 从页面 `localStorage.admin_token` 读取登录 token
- 调用 Monopoqo API 获取订单、商品、文件列表
- 把模型和参考图清单通过 localhost 发给 Blender

账号密码不会被读取或保存。

## 当前范围

- 只处理当前打开的一个订单
- 只选 `已选白模`（`SELECTED_MESH` / `DESIGN`）
- 只选 `原始文件` 参考图（`REFERENCE_IMAGE`）
- 上传当前 Blender 活动模型，分类 `MODIFIED_MESH`（修改后的白模）
- 上传成功后刷新订单页面即可看到新文件

## Token 说明

扩展使用两种 Token，不能混用：

- **Bridge Token**：Blender 生成的本地桥接令牌，填在扩展选项里。
- **admin_token**：Monopoqo 页面自己的登录令牌，扩展在点击导入时从页面 `localStorage` 读取，不需要你手动填写。

如果更新扩展后出现 `Invalid authentication token`：

1. `edge://extensions` 点扩展的 **重新加载**。
2. 刷新 `order.monopoqo.com` 页面。
3. 必要时退出订单系统重新登录。

## 调试

扩展的 Service Worker 日志：

`edge://extensions` → 扩展的 **检查视图 service worker** → Console。

Blender 侧日志在 Blender 的 Scripting 控制台（`Window > Toggle System Console`）。
