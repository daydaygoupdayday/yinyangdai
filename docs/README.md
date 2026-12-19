# 阴阳代文档索引

本目录同时保存当前说明和历史实现记录。阅读或引用前请先确认文档状态；当前行为以根目录 [README](../README.md)、[功能与评分说明](FEATURES_AND_SCORING.md) 和实际代码为准。

## 当前有效文档

| 文档 | 内容 |
| --- | --- |
| [根目录 README](../README.md) | 产品入口、当前版本、快照读取、功能概览、本地运行和 Windows 构建。 |
| [功能与评分说明](FEATURES_AND_SCORING.md) | 功能范围、已知限制、验证命令，以及御魂精确评分算法说明。 |
| [模拟器直读实现记录](MUMU_DIRECT_READ_IMPLEMENTATION.md) | MuMu / 雷电直读的当前实现链路、实机验证范围、日志位置和排错说明。 |
| [功能实现评估](EVALUATION_REPORT.md) | 基于代码、测试、真实角色和浏览器/桌面验收的完成度评估，以及明确限制和后续优先级。 |
| [GitHub 与网页搜索优化说明](SEARCH_OPTIMIZATION.md) | GitHub 仓库描述、Topics、GitHub Pages 落地页与搜索引擎收录步骤。 |

## 历史记录

以下文档保留为设计、交接或发行记录，不代表当前版本状态：

| 文档 | 状态 |
| --- | --- |
| [MuMu 直读实现规格](MUMU_DIRECT_READ_SPEC.md) | 实现前规格；实际实现以《模拟器直读实现记录》和当前代码为准。 |
| [MuMu 直读交接说明](AGENT_HANDOFF_PROMPT.md) | 2026-12-12 已完成的原始任务交接说明。 |
| [0.2.1 构建记录](RELEASE_0.2.1.md) | 历史发行记录；当前产品版本见根目录 README。 |

## 当前状态摘要

- 应用：Tauri + Vue 前端，FastAPI 本地引擎，Windows 桌面版。
- 数据读取：本机快照、MuMu / 雷电模拟器直读、手动 JSON 导入；当前支持 MuMu 模拟器 6.8.x（Android 15，实测 6.8.21.0；官方下载页当前版本 6.8.23）与雷电模拟器 9.x（Android 9，实测 9.5.39.0；官方雷电 9 下载链接当前版本 9.5.50），仅 64 位 ABI，需开启 Root 并登录游戏。
- 阵容助手：按副本、玩法、难度和配置条件筛选阵容并复制方案码。
- 排行榜：只读展示公开排行榜数据。
- 御魂评分：已按内置精确语义实现准入、标准评分、六星普通副属性成长分、7 项固定用途、安全聚合、类别和数据质量判定。
- 评分标准：低练度、中练度（默认）、高练度、有效属性方案，共 4 套。
- 真实角色验收：301169412、305788、104557217 均已通过 capture 读取、评分接口和前端展示验收。
- 图片资源：式神头像和 2366 张外观图片随引擎打包；皮肤「金玉游丝」上游本身没有图片。

## 验证入口

在仓库根目录运行：

```powershell
python re/smoke_engine.py
python re/smoke_profile_catalog.py
python re/smoke_local_capture.py
python re/smoke_soul_analysis.py
python re/smoke_mumu_capture.py
npm --prefix app run build
cargo test --quiet --manifest-path app/src-tauri/Cargo.toml
```

说明：

- `re/smoke_pinganzhi_proxy.py` 需要 `httpx`；当前随应用打包的 Python 未包含该依赖时不能计入通过项。
- 真实角色和评分接口验收需要先启动本地引擎，并使用实际快照数据。
- 详细验收结论见 [功能与评分说明](FEATURES_AND_SCORING.md) 的“验证”和“御魂评分”章节。

## 文档约定

- “当前有效”文档描述现有代码和已验证行为。
- “历史记录”只用于追溯设计和发行过程，不应作为当前功能承诺。
- 缺少真实数据或桥接组件的能力必须明确标注，不以演示数据或推测代替。
- 修改数据读取链路时，优先走 capture / import 流程，不直接修改 SQLite 快照。
