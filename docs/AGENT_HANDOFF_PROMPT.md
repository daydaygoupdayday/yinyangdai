# 任务：实现「阴阳代」MuMu 模拟器直读功能

> **状态：任务已完成（2026-12-12）。** 直读已实现并在真实 MuMu 模拟器上验证，实际链路、字段映射与排错见 [MuMu 直读实现记录](MUMU_DIRECT_READ_IMPLEMENTATION.md)。以下内容保留为原始交接说明。

## 你的角色

你是接手实现的工程 Agent。请先完整阅读规格文档，再动代码。不要凭经验猜实现。

## 必读文档

`C:\Users\admin\Desktop\阴阳代\docs\MUMU_DIRECT_READ_SPEC.md`

重点章节：0、4、9、10、11、12、13、15、16、19、23。
文档里 `[已确认]` 可以直接依赖，`[设计]` 可以按实际情况调整，`[待适配]` 必须自己验证。

## 项目位置

- 源码仓库：`C:\Users\admin\Desktop\阴阳代`
- 前端：`app/`（Vue 3 + Tauri）
- Python 引擎：`engine/`（FastAPI）
- 旧版发行版/资源路径仅为历史交接记录；当前 MuMu 直读资源位于 `app/src-tauri/resources/mumu-snapshot/`
- 真实数据样本：`%APPDATA%\com.yys.analysis\current-data-*.json`、`current-analysis.sqlite3`

注意：这是 yinyangdai 仓库，和 `yys-main` 是两个项目，不要改错目录。

## 目标

在“数据读取 → 模拟器”页实现“开始读取”：从 MuMu 中正在运行的阴阳师进程直接采集数据，生成 `current-data-*.json`，复用现有导入链路写入角色档案。

## 核心原理（不要理解错）

这不是抓包，不是读游戏文件，也不是改内存。

流程是：

ADB root → 找到游戏进程 → 按架构注入 `libyys-mumu-snapshot.so` → 该 .so 在游戏进程内调用内嵌 Python（`PyGILState_Ensure` / `PyRun_SimpleString`）执行采集脚本 → 输出 JSON → `adb pull` → Rust 归一化 → SQLite。

## 实现范围

### P0 MVP（先做这个）

1. 设备枚举：`adb devices`，识别 MuMu（`127.0.0.1:16384` / `emulator-5554`）。
2. 临时 root：`adb root` 或 `su -c`，读取结束后恢复普通权限。
3. 进程发现：`ps -A` 找 `com.netease.onmyoji`，失败回退 `com.netease.onmyoji.wyzymnqsd_cps`。
4. 架构识别：`getprop ro.product.cpu.abi`，先支持 x86_64。
5. 注入器：C/Rust 实现 `--pid --library --result`，ptrace + 远程 mmap + dlopen。
6. `.so`：解析目标进程里的 Python 符号，执行内嵌采集脚本，先只采御魂。
7. 结果文件：写 `/data/user/<uid>/<pkg>/cache/yys-mumu-snapshot-result.json`，默认 30 秒超时。
8. Rust 解析：按文档第 13/14 节生成 normalized JSON。
9. 导入：落盘 `current-data-*.json`，调用现有 `local_capture` 导入。
10. 前端：开始读取按钮、进度、错误提示、取消。

### P1（MVP 通过后再做）

式神、道具、结界卡、寮、任务五组；批量读取；官方服/渠道服自动回退；arm64。

## 硬性约束

- 只读：不得修改游戏内存或存档，不得把游戏数据上传到外部。
- 失败要清理 `/data/local/tmp/yys-analysis-mumu-*` 临时文件。
- 所有阶段日志带 stage 名；中文错误文案按文档第 17 节。
- 结果 JSON 原子写入，校验 SHA256，大小上限 128MB。
- 不引入新的重型依赖；Rust 侧遵循现有模块划分。
- 不要动无关文件，不要重写现有导入逻辑。

## 验收标准（MVP）

- MuMu x86_64 + 官方服，点击“开始读取”后 30 秒内返回。
- 生成的 JSON 能通过现有导入，御魂数量 > 0。
- 游戏不崩溃、不闪退；读取后仍可正常操作。
- 临时文件全部清理；重复读取不产生重复快照。
- 失败时有明确中文错误和 stage 日志。

## 工作方式

1. 先读文档，输出实现计划：模块、文件、顺序、风险。不要直接大改。
2. 按文档第 20 节里程碑推进，每个里程碑可独立验证。
3. 不确定时优先查 `re/` 下字符串转储和真实样本，不要猜。
4. 采集脚本访问游戏对象的路径是加密的，文档只给了契约；需要按游戏版本自己适配，并在代码里标 `TODO(adapter)`。
5. 每完成一个里程碑，说明：改了哪些文件、如何验证、还剩什么。

## 参考证据

- `re/yys-analysis.strings.txt`
- `re/mumu_injector.strings.txt`
- `installed/resources/mumu-snapshot/libyys-mumu-snapshot.so`
- `engine/src/yinyangdai_engine/local_capture.py`
- `app/src/views/DataRead.vue`
- `app/src/localSync.ts`

现在开始：先回复你的实现计划和前 3 个风险点，不要写代码。
