# ZBrush OBJ Bridge（Blender 插件）

把 Blender 中**当前选中的网格物体**导出成 OBJ，并一键在 ZBrush 中导入。  
不需要安装 GoZ，也不需要手动在 ZBrush 里找文件。

## 功能

- 选中的多个 Mesh 会合并导出为一个 OBJ，并保留 Object Group 信息
- 自动应用修改器（可选）
- 自动生成 ZBrush 2026.1+ 的 Python 导入脚本
- 自动启动 ZBrush，导入 OBJ、放到画布、进入 Edit 模式并 Fit 视图
- 在 3D 视图侧栏 `N > ZBrush` 提供面板
- 在 `Object` 右键菜单和 `File > Export` 菜单提供 `Send to ZBrush`
- 支持自动检测 ZBrush 安装路径、手动浏览路径、打开导出目录、复制路径

## 系统要求

| 项目 | 要求 |
| --- | --- |
| Blender | 4.2 或更新版本（已在 Blender 5.2.2 LTS 上测试） |
| ZBrush | **2026.1 或更新版本**可获得全自动导入；2022–2025 使用直开 OBJ 的兼容模式 |
| 系统 | Windows / macOS |

> **ZBrush 2022–2025：** 这些版本没有命令行 Python API。插件会正常导出 OBJ，并以
> `ZBrush.exe "<OBJ 路径>"` 的方式启动 ZBrush。不同版本对命令行 OBJ 的处理不同：
> 如果 ZBrush 没有自动导入，把导出目录里的 OBJ 拖进 ZBrush 即可。
>
> **ZBrush 2026.1+：** 插件会生成 Python 导入脚本并自动完成导入、绘制、进入 Edit
> 模式和 Fit 视图。

## 安装

1. 下载 `dist/zbrush_obj_bridge-1.0.0.zip`。
2. 在 Blender 中打开 `Edit > Preferences > Add-ons`。
3. 点击右上角下拉菜单，选择 `Install from Disk...`。
4. 选择 ZIP 文件并安装，然后勾选启用 **ZBrush OBJ Bridge**。
5. 在 3D 视图中按 `N`，找到侧栏的 **ZBrush** 标签。

## 首次设置

打开 `N > ZBrush` 面板：

1. 如果 ZBrush 安装在标准目录，点击 **Auto-detect**。
2. 如果安装在自定义目录，点击 **Browse** 选择 `ZBrush.exe`  
   （macOS 选择 `ZBrush.app`）。
3. 建议保持 **Launch ZBrush Automatically** 开启。

## 使用

1. 选中一个或多个 Mesh 物体。
2. 在 `N > ZBrush` 面板点击 **Send Selected to ZBrush**。
3. 插件会：
   - 导出 OBJ 到 `Documents/BlenderToZBrush/`
   - **ZBrush 2026.1+：** 生成一个同名的 `.py` 导入脚本，启动
     `ZBrush.exe -script <脚本>`，由脚本导入 OBJ、绘制、进入 Edit 模式并 Fit 视图
   - **ZBrush 2022–2025：** 直接以 `ZBrush.exe "<OBJ 路径>"` 启动，尝试让
     ZBrush 打开 OBJ；若没有自动导入，把 OBJ 拖进 ZBrush

> **请先关闭正在运行的 ZBrush。**  
> 插件采用“启动 ZBrush 并执行脚本 / 打开 OBJ”的方式，已打开的 ZBrush 不会自动接收新内容。

## 导出选项

在 `N > ZBrush > Export Options` 或插件偏好设置中调整：

| 选项 | 默认 | 说明 |
| --- | --- | --- |
| Launch ZBrush Automatically | 开 | 关闭后只导出 OBJ 和 `.py`，不启动 ZBrush |
| Apply Modifiers | 开 | 导出应用修改器后的网格 |
| Triangulate | 关 | 导出前三角化，适合有 n-gon 的模型 |
| Preserve Object Groups | 开 | 每个选中物体写成 OBJ group |
| Export Materials / Textures | 关 | 同时写 MTL 并复制贴图到导出目录 |

## 工作方式

插件不依赖 GoZ，也不使用 `.zsc`。流程如下：

```text
Blender 选中 Mesh
    ↓  bpy.ops.wm.obj_export
<导出目录>/<名字>_<时间>.obj
    ↓
ZBrush 2026.1+：生成 .py，执行 ZBrush.exe -script <脚本>
    ↓  ZBrush Python API
Tool:Import → CanvasClick → Transform:Edit → Fit Mesh To View

ZBrush 2022–2025：执行 ZBrush.exe "<OBJ 路径>"
    ↓
能自动导入则完成；不能则把 OBJ 拖进 ZBrush
```

OBJ 使用 **Y-up** 导出（Blender 的 Z-up 会转换成 ZBrush 的 Y-up），所以模型方向应该正确。  
如果模型在 ZBrush 中方向不对，通常是因为 ZBrush 的导入轴设置或目标版本不同。

## 常见问题

### 提示“ZBrush was not found”

- 点击 **Auto-detect**。
- 或点击 **Browse** 手动选择 `ZBrush.exe`。
- 自动检测覆盖 `Program Files` 下的 Maxon/Pixologic 标准目录和注册表；自定义盘符请手动选择。

### ZBrush 2022–2025 没有自动导入

这些版本没有 Python API，插件会：

1. 正常导出 OBJ；
2. 用 `ZBrush.exe "<OBJ 路径>"` 启动；
3. 如果 ZBrush 没有自动打开 OBJ，直接把导出目录里的 OBJ 拖进 ZBrush。

也可以关闭 **Launch ZBrush Automatically**，只导出 OBJ。

### 点击发送后 ZBrush 没有导入

- 确认发送前 ZBrush 已完全退出。
- 如果使用 ZBrush 2022–2025，这是兼容模式：请把导出目录里的 OBJ 拖进 ZBrush。
- 如果使用 ZBrush 2026.1+，在 ZBrush 中打开 `ZScript > Python Scripting` 查看控制台输出。
- 也可以点击 **Open Folder**，手动把 OBJ 拖进 ZBrush。

### 多个物体会变成几个 SubTool 吗

不会。当前版本把选中的多个 Mesh 导出为**一个 OBJ**，OBJ 中写入多个 group。  
ZBrush 是否把它们显示为 PolyGroups 取决于 ZBrush 版本和导入设置。  
如果需要严格的一对象一 SubTool，请一次只选一个物体发送。

### 物体没有导出

只导出包含面的 Mesh。以下对象会被跳过：

- 空 Mesh
- 没有面的曲线/空物体
- 非 Mesh 对象

### 中文路径或中文物体名

- 物体名会转换为 ASCII 文件名（例如中文名会变成 `Mesh`），但 OBJ 内的 group 名保留原名称。
- 建议导出目录使用纯英文路径，避免旧版 ZBrush 对 Unicode 路径的兼容问题。

## 开发与构建

项目结构：

```text
zbrush_obj_bridge/
├── __init__.py            # 注册入口
├── core.py                # OBJ 导出、ZBrush 检测、Python 脚本生成、启动
├── operators.py           # 操作符
├── preferences.py         # 插件偏好设置
├── ui.py                  # 侧栏面板和菜单
├── blender_manifest.toml  # Blender 4.2+ 扩展清单
├── README.md
└── README.zh-CN.md
```

构建扩展 ZIP：

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" `
  --command extension build `
  --source-dir zbrush_obj_bridge `
  --output-dir dist
```

校验扩展：

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" `
  --command extension validate zbrush_obj_bridge
```

## 许可

GPL-3.0-or-later。  
ZBrush 是 Maxon Computer GmbH 的商标；本项目与 Maxon 无关联。
