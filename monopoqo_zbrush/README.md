# Monopoqo ZBrush 2022 插件（方案 B）

ZBrush 保持打开，安装一个 `Monopoqo Import` 按钮。

Hub 只负责：

1. 下载「已选白模」OBJ
2. 生成 `C:\Users\Public\Documents\MonopoqoHub\zbrush_current.txt`
3. 等待用户在 ZBrush 点击按钮

Hub **不会启动、关闭或操作 ZBrush**。

## 安装

ZBrush 2022 的插件必须是 `.zsc`，需要 ZBrush 自己编译一次。

1. 关闭 ZBrush
2. 右键 `install_zbrush_plugin.bat` → **以管理员身份运行**
3. 安装器会把 `MonopoqoImport.txt` 复制到：
   ```text
   D:\zbrush\ZScripts\
   ```
4. 打开 ZBrush
5. `ZScript > Load`，选择 `MonopoqoImport.txt`
6. ZBrush 会在同目录生成 `MonopoqoImport.zsc`
7. 关闭 ZBrush
8. 再次以管理员身份运行 `install_zbrush_plugin.bat`
9. 安装器检测到 `.zsc` 后，会复制到：
   ```text
   D:\zbrush\ZStartup\ZPlugs64\
   ```
10. 重新启动 ZBrush，打开 `ZPlugin > Monopoqo > Import`

## 工作目录

```text
C:\Users\Public\Documents\MonopoqoHub\
├── zbrush_current.txt
└── zbrush_current.json
```

插件按钮只加载 `zbrush_current.txt`。

## 生成的任务脚本

单商品：

```text
[If,1,
[FileNameSetNext,"...\订单号.obj"]
[IPress,Tool:Import]
]
```

多商品：

```text
[If,1,
[FileNameSetNext,"...\订单号-1.obj"]
[IPress,Tool:Import]
[IPress,Tool:SubTool:Insert]
[FileNameSetNext,"...\订单号-2.obj"]
[IPress,Tool:Import]
]
```

## 当前限制

- 需要手动安装一次 `.zsc`
- ZBrush 2022 无法自动回传“导入完成”
- 上传「修改后白模」暂不做
- 批量 ZBrush 暂不做
- 不使用 Hub 自动启动 ZBrush
