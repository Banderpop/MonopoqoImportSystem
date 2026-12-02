# Monopoqo Order Bridge（Blender 4.5 插件）

在 Monopoqo 订单系统和 Blender 之间双向传输模型：

- 把「已选白模」OBJ 和「原始文件」参考图导入 Blender
- 把当前选中的模型以 OBJ 上传回订单的「修改后的白模」

当前版本一次处理一个订单。

## 功能

- Edge 扩展读取你当前登录的 Monopoqo 页面，不需要在 Blender 里保存账号密码
- 自动定位订单的 `已选白模`（`SELECTED_MESH` / `DESIGN`）OBJ
- 自动下载该订单每个商品的 `原始文件` 参考图（`REFERENCE_IMAGE`）
- 每个订单新建一个集合，集合名 = 订单号（去掉 `#`）
- 订单只有一个模型：模型名为订单号
- 订单有多个模型：按商品卡片从上到下编号为 `订单号-1`、`订单号-2`……
- 参考图作为 Image Empty 导入，命名 `模型名_ref1`、`模型名_ref2`……
- 重复导入同一个订单时，默认替换上一次由本插件创建的集合
- 所有文件先下载到临时 staging 目录，再由 Blender 导入
- 上传时只导出**当前活动模型**，文件名为物体名，分类为「修改后的白模」

## 环境要求

| 项目 | 要求 |
| --- | --- |
| Blender | 4.5 LTS（已在 4.5.15 LTS 测试） |
| 浏览器 | Microsoft Edge（Chromium） |
| 订单系统 | `https://order.monopoqo.com/orders`，需要已登录 |
| 网络 | Edge 能访问订单系统；Blender 本机监听 `127.0.0.1:8787` |

## 安装 Blender 插件

1. Blender 打开 `Edit > Preferences > Add-ons`。
2. 右上角下拉菜单选择 `Install from Disk...`。
3. 选择 `dist/monopoqo_bridge-0.2.0.zip`。
4. 启用 **Monopoqo Order Bridge**。
5. 在 3D 视图按 `N`，打开 **Monopoqo** 标签。

启用后插件会自动启动本地桥接，面板应显示 `ONLINE` 和端口 `8787`。

## 安装 Edge 扩展

1. Edge 地址栏打开 `edge://extensions`。
2. 打开右下角（或左侧）的 **开发人员模式**。
3. 点击 **加载解压缩的扩展**。
4. 选择工作区里的 `edge_extension` 文件夹。
5. 点击扩展的 **详细信息 > 扩展选项**。

## 配置连接

1. 在 Blender 的 `N > Monopoqo` 面板复制 **Token**。
2. 在 Edge 扩展选项里填写：
   - 端口：`8787`
   - Token：粘贴 Blender 里的 Token
3. 点击 **保存**，再点 **测试连接**，应显示 `Blender 桥接在线`。

## 使用

1. 打开 `https://order.monopoqo.com/orders` 并登录。
2. 在订单列表里**点开一个订单**（订单详情弹窗）。
3. 网页右下角会出现 **导入 Blender** 按钮。
4. 点击按钮。
5. 插件会读取订单、下载模型和参考图，然后在 Blender 中建集合、导入、命名。

首次测试建议先选一个只有 1 个商品、1 个白模的订单。

## 上传修改后的白模

1. 在 Blender 中选中（激活）一个从 Monopoqo 导入的模型。
2. 在 `N > Monopoqo > Upload` 点击 **Upload Selected Model**。
3. 插件会导出当前模型为 OBJ，并交给本地桥接。
4. **保持订单页面打开**；Edge 扩展每 5 秒检查一次待上传文件，自动调用订单系统的「修改后的白模」上传接口。
5. 上传成功后，Blender 面板显示完成，网页右下角提示“上传成功”；刷新订单页面即可看到新文件。

上传细节：

- 只上传当前活动物体，不是整个集合
- 文件名直接使用物体名，例如 `290F-5018-CE51-48CA-1.obj`
- 分类固定为 `MODIFIED_MESH`（修改后的白模）
- 默认 `userVisible=false`，与页面上传弹窗的“用户可见”关闭状态一致
- 上传前会应用修改器并导出 Y-up OBJ

> 如果 Blender 面板显示 `Waiting for the Edge extension to upload...`，说明文件已经到桥接，但 Edge 页面没有打开、没有登录，或扩展没有加载。

> 上传依赖导入时写入物体的 `monopoqo_order_id` / `monopoqo_item_id` 自定义属性。用旧版插件导入的模型请先用 0.2.0 重新导入该订单，再上传；重新导入会替换旧集合，请先保存改动。

## 命名和结构示例

订单号 `290F-5018-CE51-48CA`，有 3 个白模、5 张参考图：

```text
Collection: 290F-5018-CE51-48CA
├── 290F-5018-CE51-48CA-1       (Mesh)
├── 290F-5018-CE51-48CA-1_ref1  (Image Empty)
├── 290F-5018-CE51-48CA-1_ref2  (Image Empty)
├── 290F-5018-CE51-48CA-2       (Mesh)
├── 290F-5018-CE51-48CA-2_ref1  (Image Empty)
├── 290F-5018-CE51-48CA-3       (Mesh)
└── 290F-5018-CE51-48CA-3_ref1  (Image Empty)
```

如果订单只有一个白模，模型名就是 `290F-5018-CE51-48CA`，不带 `-1`。

## 工作方式

```text
Edge 扩展
  ├─ 从订单列表行读取 order id
  ├─ 用页面 localStorage 里的 admin_token 调用 Monopoqo API
  ├─ GET /orders/{id}
  ├─ GET /orders/{id}/items
  ├─ GET /orders/{id}/items/{item}/files
  └─ POST http://127.0.0.1:8787/api/import
        │
        ▼
Blender 插件
  ├─ 校验 X-Bridge-Token
  ├─ 下载 OBJ / 图片到 staging
  ├─ 下载完成后放入导入队列
  └─ 主线程导入、建集合、命名、生成 Image Empty
```

## 常见问题

### 面板显示 OFFLINE

- 点击 **Start Bridge** 或 **Restart**。
- 端口被占用时，换一个端口（例如 8788），并在 Edge 扩展选项里同步修改。
- 检查 Windows 防火墙是否拦截了本地端口（一般不需要放行，仅本机访问）。

### 提示 “Invalid authentication token”

这是订单系统 API 返回的登录令牌错误，不是 Blender 桥接错误。

- 更新扩展后，在 `edge://extensions` 点一次 **重新加载**，再刷新订单页面。
- 新版本会从页面 `localStorage.admin_token` 读取 Monopoqo 登录 token，和 Blender 的 Bridge Token 分开使用。
- 如果仍然报错，退出订单系统重新登录，再刷新页面。

### 提示“没有找到 Monopoqo 登录 token”

页面登录态已过期或尚未写入 `localStorage`。退出重新登录，刷新页面后再点导入。

### Edge 扩展提示“连不上 Blender 桥接”

- Blender 是否正在运行，`N > Monopoqo` 是否显示 `ONLINE`。
- Edge 扩展选项里的端口是否和 Blender 面板一致。
- Token 是否一致。改动 Token 后要重新复制。

### 提示“没有找到已选白模”

- 订单详情里是否真的有「已选白模」文件。
- 当前版本只导入 `SELECTED_MESH` / `DESIGN` 分类；不会导入「修改后的白模」「原始模型」等区域。
- 如果按钮点了但没反应，先在订单列表里点开订单，再点网页右下角按钮。

### 模型方向或缩放不对

OBJ 按 Blender 默认的 Y-up 导入。若某个订单的 OBJ 轴向不同，需要单独处理；可以把样例 OBJ 发给我，我加轴向选项。

### 参考图没有导入

- 只识别 `REFERENCE_IMAGE` 分类且扩展名为 jpg/jpeg/png/webp/gif/bmp 的文件。
- 图片会打包进 .blend（可在偏好设置关闭）。
- 如果图片在「修改后的白模」区域而不是「原始文件」，当前不会导入。

### 一个商品里有多个白模

当前实现会把该商品的所有 `SELECTED_MESH` 文件依次编号，参考图绑定到该商品的第一个白模。如果你的规则不同，请告诉我。

## 当前限制

- 一次只处理一个订单；批量/所有分页尚未实现。
- 只导入「已选白模」和「原始文件」参考图。
- 上传只处理当前活动物体；上传后需要刷新订单页面才能看到新文件。
- 依赖网页当前版本的 API 与 `localStorage.admin_token`；网站改版后可能需要调整。

## 开发与测试

插件源码在 `monopoqo_bridge/`，Edge 扩展在 `edge_extension/`。

构建 Blender 扩展：

```powershell
& "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" `
  --command extension build `
  --source-dir monopoqo_bridge `
  --output-dir dist
```

已测试：

- Blender 4.5.15 安装扩展、启动本地桥接
- HTTP 健康检查、Token 校验、下载 OBJ/图片
- 单模型、多模型、多图片、重复导入替换
- 集合命名、模型编号、Image Empty 命名
- 上传桥接端点、Blender 当前物体导出、Edge multipart 上传模拟
- Edge 扩展 JavaScript 语法检查

真实订单导入联调已通过（用户确认 2026-11-10）：Edge 登录态、订单 API、OBJ/参考图下载、Blender 导入全链路正常。

真实网站的“上传修改后白模”还需要你用当前选中模型点一次验证；上传接口和字段（`files`、`MODIFIED_MESH`、`userVisible=false`）按页面源码实现。
