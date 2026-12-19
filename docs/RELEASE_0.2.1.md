# 阴阳代工作台 0.2.1 正式构建记录

> **历史记录：** 本文记录 0.2.1 版本的构建和发行过程，不代表当前版本。当前产品版本和构建方式见根目录 [README](../README.md)。

日期：2026-12-12。平台：Windows x64。

## 交付

- 安装包：`release/阴阳代工作台_0.2.1_x64-setup.exe`
- 大小：18,372,151 字节（约 17.52 MiB）。
- SHA-256：`669DFAA7145895E4B8076417E96C348A92C39B64973A5385D4BAB75B3B25D5E4`
- 校验文件：`release/SHA256SUMS.txt`。
- 原始构建产物：`app/src-tauri/target/release/bundle/nsis/`。
- 本机安装目录：`%LOCALAPPDATA%\Programs\阴阳代工作台`。
- 桌面、开始菜单的「阴阳代工作台」快捷方式均指向安装版，不指向 debug 程序。

## 已验证

- `cargo test`：12 项通过；环境变量控制的实机测试本次未启用。
- 正式构建包含前端类型检查及生产资源构建、Rust release 构建、NSIS 打包。
- 隔离 Python 后端验收通过：导入、角色隔离、分析、任务持久化、鉴权、备份恢复。
- 实际运行安装包，退出码为 0；安装目录含主程序和完整 `engine/`。
- 从安装目录之外启动安装版，自动启动安装版 `engine/python.exe`，健康接口返回 `ok=true`、版本 `0.2.1-yinyangdai`。
- 使用独立验收数据目录，UI Automation 检测到工作台导航、角色和御魂等内容；无历史快照自动导入。
- 全部 18 个 staged Python 源文件与当前项目源码一致。
- 验收后关闭测试实例，再用正常用户数据目录启动安装版。

## 旧项目清理与数据保护

三份 MuMu 直读资源已迁至 `app/src-tauri/resources/mumu-snapshot/`，逐个核对 SHA-256，编译时嵌入 Rust 主程序。旧 `installed/` 已删除，旧版参考快捷方式已移除。当前安装版不依赖旧项目程序或用户安装的 Python。

保留 `%APPDATA%\com.yys.analysis`。保留新版 `%LOCALAPPDATA%\com.yinyangdai.clone` 中已有的真实直读快照，不清空用户数据。默认快照源仍为新版数据目录下的 `captures/`。

本次安装验收未重新执行 MuMu 实机直读；此前实机验证见 `MUMU_DIRECT_READ_IMPLEMENTATION.md`。

## 重新构建

依赖安装、首次 staging 和复用现有 runtime 的操作见根目录 `README.md` 的“Windows 构建”。从 `app/` 执行：

```powershell
npx tauri build --config=src-tauri/tauri.bundle.conf.json --ci
```

不要只分发 `yinyangdai-app.exe`：它需要随安装包一起发布的 `engine/`。当前安装包未配置代码签名，Windows 可能显示未知发布者提示。配置使用 WebView2 下载引导安装，缺少 WebView2 的电脑首次安装可能需要联网；本次只验证了当前电脑，未验证全新离线 Windows 环境。
