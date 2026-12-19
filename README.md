# 阴阳代工作台 - 阴阳师辅助工具

> 平安志相关搜索 · 阴阳师本地数据工作台 · 开源 Windows 桌面版

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Platform: Windows 10/11 x64](https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64-0078D6)
![Version: 1.0.0](https://img.shields.io/badge/Version-1.0.0-green)

阴阳代工作台（YinYangDai Workbench）是一款面向《阴阳师》手游玩家的本地 Windows 桌面辅助工具，围绕角色快照、御魂分析、式神图鉴、角色档案和阵容资料提供一体化工作区。应用采用 Tauri + Vue 桌面端与 Python 本地引擎，角色数据、分析结果和使用记录均保存在本机。

如果你正在网页或 GitHub 搜索 **阴阳师辅助工具、平安志、平安志工作台、阴阳师桌面版、阴阳师御魂评分、阴阳师式神图鉴、阴阳师阵容助手、阴阳师模拟器直读**，可以查看本项目的功能介绍与 Windows 安装包。本项目为独立开源项目，与网易游戏官方无关。

**相关搜索关键词**：阴阳师、平安志、平安志工作台、阴阳师辅助工具、阴阳师工作台、阴阳师数据工具、阴阳师御魂评分、阴阳师御魂分析、阴阳师式神图鉴、阴阳师阵容助手、阴阳师模拟器直读、阴阳师桌面版、MuMu 模拟器、雷电模拟器、阴阳代工作台。

> 当前版本仅支持 Windows 桌面端。浏览器访问时只显示桌面版提示，不会加载工作台或读取本机数据。

## 相关搜索与适用场景

- **阴阳师辅助工具 / 阴阳师桌面版**：寻找在 Windows 本机整理角色数据、御魂、式神与阵容资料的工具。
- **平安志相关搜索**：适合通过“平安志”“平安志工作台”等关键词查找阴阳师本地数据工作台的玩家；本项目与网易游戏官方无关。
- **阴阳师御魂评分 / 御魂分析**：查看精确评分算法、4 套评分标准、贡献分、成长分、用途评估与数据质量。
- **阴阳师式神图鉴 / 式神收录**：查看式神稀有度、技能说明、持有实例、传记与图鉴收录情况。
- **阴阳师阵容助手**：按副本、玩法、难度和配置门槛筛选阵容，复制方案码。
- **阴阳师模拟器直读**：支持 MuMu 模拟器与雷电模拟器读取当前登录角色数据，依赖 ADB 与本机环境。

## 下载与安装

当前提供 Windows x64 完整 NSIS 安装包（内置 Python 引擎运行时，无需另装 Python）：

- [阴阳代工作台_1.0.0_x64-setup.exe](release/阴阳代工作台_1.0.0_x64-setup.exe)
- [SHA256SUMS.txt](release/SHA256SUMS.txt)

安装后支持 Windows 10 / 11 x64。首次运行建议在“帮助/设置”中确认本机数据目录。

## 页面介绍与截图

工作台以左侧导航组织角色数据、御魂分析、图鉴和阵容资料，常用页面如下：

| 页面 | 展示内容与适用场景 |
| --- | --- |
| **账号总览** | 一览角色资源、结界卡状态和任务进度，并查看当前支持的模拟器版本与常用入口。 |
| **御魂分析** | 浏览御魂库存及强化情况，按套装、号位与属性筛选，选择评分标准后计算库存评分。 |
| **式神收录** | 按稀有度查看图鉴收录进度，快速区分已收录与未获得的式神。 |
| **结界卡** | 搜索结界卡，查看星级、库存数量和详情，按拥有状态筛选。 |
| **阵容助手** | 按副本、玩法、难度和配置门槛筛选阵容，查看式神组合、来源与方案说明，复制方案码。 |

以下为 Windows 桌面版实际页面截图。角色昵称、区服、用户头像、寮名和成员昵称等可识别信息已做不透明遮挡，图片中的数据仅用于展示界面，不代表实时游戏数据。

### 账号总览

集中查看角色资源、任务进度与结界卡状态，快速进入角色档案和游戏资产页面；顶部提供支持的模拟器版本与官方下载入口。

![账号总览：模拟器支持版本、角色资源与任务进度（用户信息已打码）](docs/screenshots/workbench.png)

### 御魂分析

展示御魂库存、六星数量与强化情况，支持按套装、号位、主属性等条件筛选，并选择评分标准计算库存评分。截图展示的是尚未计算评分的库存列表。

![御魂分析：库存统计、评分标准与属性筛选（用户信息已打码）](docs/screenshots/soul-analysis.png)

### 式神收录

按稀有度展示图鉴收录进度，以高亮和灰色区分已收录与未获得的式神，方便检查收藏缺口。

![式神收录：稀有度进度与式神图鉴（用户信息已打码）](docs/screenshots/shikigami-collection.png)

### 结界卡

浏览结界卡名称、星级与库存数量，通过关键词和拥有状态筛选，进入详情查看对应卡片信息。

![结界卡：搜索、拥有状态筛选与库存列表（用户信息已打码）](docs/screenshots/barrier-cards.png)

### 阵容助手

按副本类型、适用玩法、阵容难度、配置门槛等条件筛选方案，查看式神组合、说明与公开来源，并复制方案码。

![阵容助手：多条件筛选与阵容方案卡片](docs/screenshots/lineup-assistant.png)

截图文件与维护说明见 [`docs/screenshots/`](docs/screenshots/README.md)。

## 主要功能

### 工作台与角色

- **监控**：查看本机引擎与桌面运行状态。
- **阴阳师工作台**：展示当前角色概览、资源统计与常用入口。
- **数据读取**：支持本机快照自动读取、MuMu / 雷电模拟器直读、手动导入 JSON 快照、批量读取与数据组选择。
- **角色档案 / 档案概览**：按角色保存和管理快照数据，支持多角色切换。
- **角色分析**：查看角色属性、御魂与资源分析结果。
- **任务记录**：按周期记录和勾选日常、周常任务。

### 御魂分析

- **御魂分析**：内置精确评分算法，支持 4 套评分标准，展示准入规则、贡献分、成长分、用途评估、聚合建议与数据质量。
- **装备预设**：查看快照中的配装方案与御魂属性。
- **面板计算/提升**：根据基础面板与目标属性计算配装差距、强化候选和替换方案。

### 基本数据

- **式神图鉴与实例**：展示式神稀有度、资源面板、技能说明、持有实例与传记。
- **式神收录**：按稀有度查看式神图鉴收录情况。
- **外观收藏**：展示外观图鉴与拥有状态。
- **结界卡**：查看结界卡库存与属性。
- **寮成员详情**：查看寮成员、活跃度与贡献信息。
- **排行榜**：只读查看公开排行榜，可按榜单与全服/区服切换。
- **游戏资产**：汇总核心资源、结界卡和外观资产。
- **寮管理**：辅助整理寮信息与成员数据。

### 小工具与设置

- **阵容助手**：按副本、玩法、难度、配置门槛等条件筛选阵容，查看阵容说明、来源与配置状态，并复制方案码。
- **帮助/设置**：查看运行状态、数据目录和引擎操作入口。

### 模拟器支持版本（当前）

| 模拟器 | 当前支持版本 | 当前实测环境 | 官方下载链接 | 官方下载版本（2026-12-19 查询） |
| --- | --- | --- | --- | --- |
| MuMu 模拟器 | 6.8.x（Android 15） | 6.8.21.0，arm64 | [MuMu 模拟器官方下载页](https://mumu.163.com/download/) | 6.8.23 |
| 雷电模拟器 | 9.x（Android 9） | 9.5.39.0，x86_64 | [雷电模拟器 9 官方下载](https://lddl01.ldmnq.com/download/leidian9/ldinst_9.5.50.exe) | 9.5.50 |

- 仅支持 64 位 ABI（x86_64 / arm64）实例，32 位实例会提示不支持。
- 两个模拟器都需要在设置中开启 Root，并保持游戏已登录。
- 其他模拟器、其他 Android 版本或 iOS 不在当前支持范围。
- 官方下载版本为查询当日官方页面/接口显示的结果，当前实测环境为本机已安装版本；MuMu 下载按钮提供的是在线安装引导程序。
- 雷电模拟器官网首页当前默认提供雷电模拟器 14（14.1.0.3），不属于当前支持的 9.x 范围，请使用上表的雷电 9 下载链接。

## 技术架构

| 模块 | 技术 | 说明 |
| --- | --- | --- |
| 桌面外壳 | Tauri 2 + Rust | 窗口管理、内置引擎托管、本地资源与 IPC 桥接 |
| 前端界面 | Vue 3 + TypeScript + Vite | 工作台页面、筛选交互与数据展示 |
| 本地引擎 | Python + FastAPI | 本机 HTTP 服务，负责快照存储、解析、评分与分析 |
| 安装分发 | NSIS（简体中文） | Windows x64 安装程序；引擎与 Python 运行时随包分发 |

目录结构：

```text
.
├─ app/                  # Tauri + Vue 桌面前端
│  ├─ src/               # Vue 页面、组件、状态与样式
│  └─ src-tauri/         # Rust 桌面外壳、配置与打包资源
├─ engine/               # Python FastAPI 本地引擎
│  ├─ src/yinyangdai_engine # 引擎源码与静态资源
│  └─ requirements.txt
├─ docs/                 # 项目文档与实现记录
├─ re/                   # 自动化 smoke 脚本与测试夹具
├─ release/              # Windows 构建产物与校验文件
└─ README.md
```

## 本地数据与隐私

- 应用不要求登录账号，也不上传角色数据到云端。
- 默认数据目录为 `%LOCALAPPDATA%\com.yinyangdai.clone`，可在“帮助/设置”中查看实际路径。
- 本机快照默认从 `%LOCALAPPDATA%\com.yinyangdai.clone\captures` 读取 `current-data-*.json`。
- 支持通过环境变量调整本机行为：
  - `YINYANGDAI_LOCAL_SOURCE_DIR`：指定外部快照目录。
  - `YINYANGDAI_ADB`：指定模拟器 `adb.exe` 路径。
  - `YINYANGDAI_ENGINE_CMD`：指定开发环境下的引擎启动命令。
- 模拟器直读依赖 ADB、root、模拟器架构与游戏登录状态；直读期间游戏可能短暂停顿。

## 本地开发

环境要求：

- Windows 10 / 11 x64
- Node.js 20 或更高版本
- Rust stable（MSVC 工具链）
- Python 3.11 或更高版本

安装依赖并启动开发版：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r engine\requirements.txt
npm --prefix app ci

# 桌面开发模式（Rust 会启动本地 Python 引擎）
npm --prefix app run tauri -- dev
```

仅构建前端或运行类型检查：

```powershell
npm --prefix app run build
```

运行测试：

```powershell
.\.venv\Scripts\python.exe re\smoke_engine.py
.\.venv\Scripts\python.exe re\smoke_profile_catalog.py
.\.venv\Scripts\python.exe re\smoke_local_capture.py
.\.venv\Scripts\python.exe re\smoke_soul_analysis.py
.\.venv\Scripts\python.exe re\smoke_mumu_capture.py
npm --prefix app run build
cargo test --quiet --manifest-path app/src-tauri/Cargo.toml
```

## Windows 安装包构建

正式安装包会把独立 Python 引擎运行时放到安装程序的 `engine/` 目录，用户电脑无需自行安装 Python。

```powershell
.\.venv\Scripts\python.exe engine\stage_windows_runtime.py app\src-tauri\.bundle\engine
Push-Location app
try {
    npx tauri build --config=src-tauri/tauri.bundle.conf.json --ci
} finally {
    Pop-Location
}
```

安装包输出到 `app/src-tauri/target/release/bundle/nsis/`。如果本机已有可用的 `.bundle/engine` 运行时，只需同步引擎源码后重新构建：

```powershell
Copy-Item engine\src\yinyangdai_engine app\src-tauri\.bundle\engine\src -Recurse -Force
Push-Location app
try {
    npx tauri build --config=src-tauri/tauri.bundle.conf.json --ci
} finally {
    Pop-Location
}
```

仅构建 release 主程序（不生成安装包）：

```powershell
Push-Location app
try {
    npx tauri build --config=src-tauri/tauri.bundle.conf.json --no-bundle --ci
} finally {
    Pop-Location
}
```

## 文档

- [文档索引](docs/README.md)
- [功能与评分说明](docs/FEATURES_AND_SCORING.md)
- [模拟器直读实现记录](docs/MUMU_DIRECT_READ_IMPLEMENTATION.md)
- [功能实现评估](docs/EVALUATION_REPORT.md)
- [GitHub 与网页搜索优化说明](docs/SEARCH_OPTIMIZATION.md)

## 常见问题（FAQ）

### 阴阳代工作台是什么？

阴阳代工作台是一款面向《阴阳师》玩家的本地 Windows 桌面辅助工具，提供角色快照读取、御魂精确评分、式神图鉴、阵容助手、面板计算、模拟器直读等功能。所有角色数据与分析结果均保存在本机，不要求登录账号，也不上传角色数据。

### 阴阳代工作台和“平安志”是什么关系？

参考“平安志”实现的开源工具。阴阳代工作台是独立开源项目，不是网易官方产品，也不代表官方“平安志”；请认准本仓库发布内容。

### 支持哪些数据读取方式？

支持本机快照读取、MuMu 模拟器 / 雷电模拟器直读、手动导入 JSON 快照、批量读取与数据组选择。模拟器直读需要开启 Root 并保持游戏已登录。

### 支持哪些模拟器和版本？

当前支持 MuMu 模拟器 6.8.x（实测 6.8.21.0，Android 15，arm64）与雷电模拟器 9.x（实测 9.5.39.0，Android 9，x86_64），官方下载版本与链接见上文“模拟器支持版本（当前）”。

### 数据会上传到云端吗？

不会。应用默认数据目录为 `%LOCALAPPDATA%\com.yinyangdai.clone`，浏览器访问时只显示桌面版提示，不加载工作台，也不读取本机数据。

## English Overview

YinYangDai Workbench (阴阳代工作台) is an open-source, local-first Windows desktop helper for Onmyoji (阴阳师) players. It provides local character snapshot reading, exact soul scoring and analysis, Shikigami catalog and collection, lineup assistant, panel calculation, and direct data reading from MuMu Player and LDPlayer 9 emulators. All character data and analysis results stay on the local device.

Related search terms: Onmyoji helper, Onmyoji tool, Onmyoji desktop workbench, Onmyoji soul scorer, Onmyoji lineup assistant, YinYangDai, PingAnZhi-related Onmyoji toolkit.

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。

```text
MIT License

Copyright (c) 2026 daydaygoupdayday

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
