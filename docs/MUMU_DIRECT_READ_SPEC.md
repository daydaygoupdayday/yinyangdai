# 阴阳代「MuMu 直读」实现规格

> **状态：已实现（2026-12-12）。** 实际实现链路、字段映射、实机验证与排错见 [MuMu 直读实现记录](MUMU_DIRECT_READ_IMPLEMENTATION.md)。
>
> 与本文的关键差异：注入器实际输出的是 **17 段原始数组**，不是本文假设的 `mumu-snapshot-v1` 对象；Rust 通过 `app/src-tauri/src/mumu/parse/raw.rs` 完成适配。寮信息取第 8 段，未上榜的负排名映射为 `null`，导入接口的 `budget_ms` 上限为 30,000ms。本文保留为实现前规格与设计背景，验收以实现记录和当前代码为准。
>
> 本文中出现的 `installed/` 路径属于实现前/旧发行版参考，当前直读资源已迁至 `app/src-tauri/resources/mumu-snapshot/`；构建和运行阴阳代不需要旧版目录。

> 交接文档：给负责实现的 Agent / 工程师
>
> 适用功能：数据读取 → 模拟器 → **开始读取**
>
> 基准版本：阴阳代 `0.2.1-beta`（`installed/yys-analysis.exe`）
>
> 文档性质：实现规格 + 数据契约 + 验收标准。部分内部细节来自对现有二进制的字符串还原，文中用 `[已确认]` / `[设计]` / `[待适配]` 标注。

---

## 0. 给实现 Agent 的启动说明

你要在 `yinyangdai` 项目中实现「MuMu 模拟器直读阴阳师数据」功能。请按以下顺序阅读：

1. 第 1～7 节：搞清楚目标、边界、总体链路、数据组。
2. 第 8～13 节：实现前端、Tauri、ADB、注入器、注入库、采集脚本。
3. 第 14～18 节：实现 JSON 契约、Rust 归一化、Python 解析、数据库、HTTP API。
4. 第 19～23 节：错误处理、安全要求、测试、里程碑、交付物。

**实现原则：**

- 只读，不修改游戏内存、不修改游戏文件、不伪造网络包。
- 不依赖 Charles / 抓包 / 代理。
- 所有临时文件、root 状态、注入进程必须在 `finally` 中清理。
- 先做 MVP（只读御魂 + 式神），再扩展到 6 个数据组。
- 任何游戏版本差异都通过 `adapter` 适配层解决，不要把对象路径散落在代码里。

---

## 1. 背景与目标

### 1.1 背景

阴阳师客户端把玩家数据放在游戏进程内部，普通文件读取拿不到完整御魂、式神、寮、任务状态。现有阴阳代采用「MuMu 直读」：

- 通过 ADB 获取临时 root；
- 把一个小型注入器 + `.so` 注入游戏进程；
- `.so` 找到游戏自带的 Python VM；
- 在 Python VM 里执行只读采集脚本；
- 脚本把数据导出为 JSON；
- Windows 侧再做两层解析，写入本地数据库。

### 1.2 目标

实现一个按钮「开始读取」，完成：

| 目标 | 说明 |
|---|---|
| 一键读取 | 用户选择模拟器和数据组后，点击即可 |
| 6 组数据 | 御魂、式神与契灵、道具与外观、结界卡、寮信息、任务记录 |
| 官方服优先 | 先读 `com.netease.onmyoji`，失败回退渠道服 |
| 架构自适应 | x86_64 与 arm64 都能注入 |
| 可恢复 | 读取失败不破坏游戏，游戏自动恢复 |
| 可追溯 | 每次读取生成快照、哈希、时间、来源 |
| 可去重 | 同一份数据重复读取不重复写库 |
| 可测试 | 解析层可以脱离模拟器，用固定 JSON 做单元测试 |

### 1.3 非目标

以下内容**不要实现**：

- 不抓包、不改包、不重放协议。
- 不修改游戏内存中的任何业务字段。
- 不自动操作游戏、不自动战斗、不自动领奖。
- 不上传玩家数据到远端。
- 不绕过游戏登录、实名、风控。
- 不把注入器/采集脚本分发给第三方。
- 不读取他人账号，只处理本机、本人登录的账号。

---

## 2. 术语

| 术语 | 含义 |
|---|---|
| 直读 | 通过注入，在游戏进程内读取运行时数据 |
| 注入器 | `yys-mumu-injector`，负责 `ptrace` + `dlopen` |
| 注入库 | `libyys-mumu-snapshot.so` / `libyys-mumu-snapshot-arm64.so` |
| 采集脚本 | 运行在游戏 Python VM 内的只读脚本 |
| 原始快照 | 采集脚本导出的 `mumu-snapshot-v1` JSON |
| 归一化快照 | Rust 解析后的 `normalizedSouls` / `normalizedShikigami` 等 |
| 业务快照 | Python 引擎转换后的 `Snapshot`，供前端使用 |
| mask | 位掩码，表示本次要读哪些数据组 |
| adapter | 游戏版本适配器，描述不同版本的对象路径 |
| revision | 文件指纹，用于去重和 409 冲突检测 |

---

## 3. 支持矩阵

| 项目 | 要求 |
|---|---|
| 操作系统 | Windows 10/11 x64 |
| 模拟器 | MuMu 12（`MuMuPlayer`） |
| ADB | 模拟器自带 adb，或 PATH 中的 adb |
| Root | MuMu 设置中开启 Root |
| 游戏 | 阴阳师官方服 / 渠道服 |
| 架构 | x86_64、arm64 |
| 网络 | 不要求；禁止网络桥接 |
| 游戏状态 | 已登录，停留在主界面或任意可读场景 |

> 读取时游戏可能短暂停顿 1～3 秒，这是 `ptrace` 暂停线程 + 拿 GIL 的正常现象。

---

## 4. 总体架构

```
┌─────────────────────────────────────────────────────────────┐
│ Vue 前端                                                     │
│ DataRead.vue                                                 │
│  - 列出设备 / 游戏进程                                       │
│  - 勾选 6 个数据组                                           │
│  - 点击「开始读取」                                          │
│  - 显示进度 / 错误 / 结果                                    │
└──────────────────────────┬──────────────────────────────────┘
                           │ Tauri invoke / event
┌──────────────────────────▼──────────────────────────────────┐
│ Rust / Tauri                                                 │
│ mumu.rs                                                      │
│  - 找 adb、找设备、找游戏进程                                │
│  - 临时 root                                                 │
│  - push 注入器 + .so                                         │
│  - 执行注入器                                                │
│  - 等待 / pull 结果 JSON                                     │
│  - 清理临时文件、恢复 adb 权限                               │
│ mumu_parse.rs                                                │
│  - 原始 JSON → normalized 结构                               │
│  - 计算计数、哈希、完整性                                    │
└──────────────────────────┬──────────────────────────────────┘
                           │ ADB
┌──────────────────────────▼──────────────────────────────────┐
│ MuMu 模拟器（Android）                                        │
│                                                              │
│  yys-mumu-injector                                           │
│    ptrace attach → 远程 mmap → dlopen                        │
│                                                              │
│  libyys-mumu-snapshot.so                                     │
│    找 Py_IsInitialized / PyGILState_Ensure /                 │
│    PyGILState_Release / PyRun_SimpleString                   │
│    执行采集脚本                                              │
│                                                              │
│  阴阳师进程（内嵌 Python VM）                                 │
│    只读遍历玩家 / 御魂 / 式神 / 道具 / 结界卡 / 寮 / 任务     │
│    输出 result.json                                          │
└──────────────────────────┬──────────────────────────────────┘
                           │ adb pull
┌──────────────────────────▼──────────────────────────────────┐
│ Python 引擎                                                  │
│ local_capture.py                                             │
│  - 扫描 current-data-*.json                                  │
│  - 校验文件稳定性                                            │
│  - 查 sqlite 图鉴（套装名、式神名/稀有度）                    │
│  - 属性映射、百分比换算、任务映射                            │
│  - 组装 Snapshot                                             │
│  - 写 SQLite、激活当前快照                                   │
└─────────────────────────────────────────────────────────────┘
```

---

## 5. 端到端时序

```
用户点击「开始读取」
  │
  ├─ 1. 前端校验：设备已选、至少一个数据组
  ├─ 2. invoke start_mumu_read_task({device_id, groups, mode})
  │
  ├─ 3. Rust 发进度事件：finding_adb
  ├─ 4. 找 adb，adb devices，确认设备在线
  ├─ 5. 发进度：requesting_root
  ├─ 6. 临时 root：su -c id，失败则报错
  ├─ 7. 发进度：finding_game
  ├─ 8. 找游戏进程：pidof / ps -A
  ├─ 9. 发进度：detecting_arch
  ├─ 10. 识别 x86_64 / arm64
  ├─ 11. 发进度：pushing
  ├─ 12. push injector + so 到 /data/local/tmp/<uuid>/
  ├─ 13. 发进度：injecting
  ├─ 14. 执行 injector --pid --library --result --async-result
  ├─ 15. 发进度：waiting_result
  ├─ 16. 轮询 result.json，最多 30 秒
  ├─ 17. adb pull result.json 到临时目录
  ├─ 18. 清理：rm -rf 临时目录，恢复 adb 权限
  ├─ 19. 发进度：parsing
  ├─ 20. Rust 归一化，生成完整快照 JSON
  ├─ 21. 原子写入 %APPDATA%\com.yys.analysis\current-data-<uuid>.json
  ├─ 22. 发进度：importing
  ├─ 23. 调用 Python 引擎 POST /characters/local-captures/read
  ├─ 24. 引擎解析、写 SQLite、激活快照
  ├─ 25. 前端刷新角色数据，显示成功摘要
  └─ 26. 失败则显示错误码 + 可操作建议，游戏自动恢复
```

---

## 6. 数据组、mask 与按钮语义

### 6.1 数据组

| 顺序 | group key | 前端名称 | 位 | scope 键 | 包含 |
|---|---|---|---|---|---|
| 0 | `souls` | 御魂 | `1 << 0` = 1 | `souls` | 全部御魂、御魂方案、队伍预设 |
| 1 | `heroes` | 式神与契灵 | `1 << 1` = 2 | `heroes` | 式神录、碎片、契灵 |
| 2 | `items` | 道具与外观 | `1 << 2` = 4 | `items` | 资源、皮肤、头像框、庭院、战斗主题 |
| 3 | `realmCards` | 结界卡 | `1 << 3` = 8 | `realmCards` | 当前结界卡 |
| 4 | `guild` | 寮信息 | `1 << 4` = 16 | `guild` | 寮详情、成员、寮任务次数 |
| 5 | `taskRecords` | 任务记录 | `1 << 5` = 32 | `taskRecords` | 每日 / 每周状态 |

`mask = 所有选中组的位或`。

示例：

```
只读任务记录        → 32
御魂 + 式神         → 3
全部 6 组           → 63
```

### 6.2 按钮语义

| 按钮 | 设备 | 数据组 | 模式 |
|---|---|---|---|
| 开始读取 | 当前选中设备 | 当前勾选组 | 前台，显示进度 |
| 全部读取 `[设计]` | 当前选中设备 | 全部 6 组 | 前台 |
| 后台全部读取 `[设计]` | 所有在线 MuMu 设备 | 全部 6 组 | 后台队列 |
| 任务更新读取 `[设计]` | 当前选中设备 | 只读 `taskRecords` | 前台 |

> 如果现有产品对「全部读取 / 后台全部读取」的定义不同，以产品文案为准；底层请求结构不变。

### 6.3 范围校验

- 至少选 1 个组。
- 未选设备时禁用按钮。
- 读取中禁用所有读取按钮，只保留「取消」。
- `taskRecords` 单独读取时，不要求其他组。

---

## 7. 前端规格

文件：`app/src/views/DataRead.vue`、`app/src/localSync.ts`

### 7.1 状态

```ts
type ReadStatus = "idle" | "running" | "success" | "error";

interface ReadState {
  devices: MumuDevice[];
  selectedDeviceId: string | null;
  groups: Set<GroupKey>;
  status: ReadStatus;
  taskId: string | null;
  progress: {
    stage: string;
    percent: number;
    message: string;
  } | null;
  lastResult: MumuReadResult | null;
  error: { code: string; message: string; detail?: string } | null;
}
```

### 7.2 生命周期

```
onMounted:
  devices = await invoke("list_mumu_devices")
  如果 devices 非空，默认选第一个
  对选中设备 invoke("list_mumu_game_processes", { deviceId })
  如果检测到游戏进程，显示「已检测到游戏」
  否则显示「请先启动游戏并登录」

onUnmounted:
  取消事件监听
  如果任务仍在运行，提示用户或自动取消
```

### 7.3 点击「开始读取」

```ts
async function startRead() {
  if (!selectedDeviceId || groups.size === 0) return;
  status = "running";
  error = null;
  taskId = await invoke("start_mumu_read_task", {
    request: {
      deviceId: selectedDeviceId,
      groups: [...groups],
      mode: "foreground",
      timeoutMs: 45_000,
    },
  });
}
```

### 7.4 进度事件

Rust 通过 Tauri event 推送：

```ts
interface MumuReadProgress {
  taskId: string;
  stage:
    | "finding_adb"
    | "listing_devices"
    | "requesting_root"
    | "finding_game"
    | "detecting_arch"
    | "pushing"
    | "injecting"
    | "waiting_result"
    | "pulling"
    | "parsing"
    | "importing"
    | "cleaning"
    | "done";
  percent: number;       // 0-100
  message: string;       // 中文，直接展示
  detail?: string;       // 调试信息，折叠显示
}
```

前端只展示 `message`，`detail` 放到「查看详情」。

### 7.5 成功后

```ts
await loadCharacters();
if (characters.length) setCurrent(characters[0]);
toast.success(`读取完成：御魂 ${counts.souls}，式神 ${counts.shikigami}`);
```

### 7.6 读取中提示

- 顶部显示：「读取期间游戏可能短暂停顿，请勿关闭模拟器。」
- 显示当前阶段和进度条。
- 显示「取消」按钮。

---

## 8. Tauri 命令与事件

文件：`app/src-tauri/src/infrastructure/mumu.rs`、`app/src-tauri/src/application/mumu_batch_read.rs`

### 8.1 类型

```rust
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct MumuDevice {
    pub id: String,              // emulator-5554 / 127.0.0.1:16384
    pub name: String,            // MuMu安卓设备
    pub android_version: String, // 15.0
    pub is_android_started: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct GameProcess {
    pub pid: i32,
    pub package_name: String,
    pub uid: i32,
    pub arch: String,            // x86_64 / arm64
    pub is_foreground: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct MumuReadRequest {
    pub device_id: String,
    pub groups: Vec<String>,     // souls / heroes / items / realmCards / guild / taskRecords
    pub mode: ReadMode,          // foreground / background
    pub timeout_ms: Option<u64>, // 默认 45_000
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct MumuReadResult {
    pub ok: bool,
    pub task_id: String,
    pub device_id: String,
    pub package_name: String,
    pub pid: i32,
    pub arch: String,
    pub captured_at: String,
    pub groups: Vec<String>,
    pub snapshot_path: String,
    pub counts: ReadCounts,
    pub warnings: Vec<String>,
    pub duration_ms: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(rename_all = "camelCase")]
pub struct ReadCounts {
    pub souls: usize,
    pub shikigami: usize,
    pub items: usize,
    pub realm_cards: usize,
    pub guild_members: usize,
    pub daily_tasks: usize,
    pub weekly_tasks: usize,
}
```

### 8.2 命令列表

| 命令 | 入参 | 返回 | 说明 |
|---|---|---|---|
| `list_mumu_devices` | 无 | `MumuDevice[]` | 枚举 MuMu ADB 设备 |
| `list_mumu_game_processes` | `{ deviceId }` | `GameProcess[]` | 找游戏进程 |
| `get_mumu_connection_settings` | 无 | 设置对象 | 读取 adb 路径 / 端口 |
| `set_mumu_connection_settings` | 设置对象 | `()` | 保存 |
| `start_mumu_read_task` | `{ request }` | `taskId` | 前台读取 |
| `start_mumu_batch_read_task` | `{ requests }` | `taskId` | 后台批量 |
| `cancel_mumu_read_task` | `{ taskId }` | `()` | 取消 |

### 8.3 进度事件

事件名：`mumu-read-progress`

```rust
app.emit("mumu-read-progress", MumuReadProgress { ... })?;
```

批量任务额外事件：`mumu-batch-progress`，payload：

```json
{
  "taskId": "...",
  "total": 2,
  "finished": 1,
  "currentDevice": "emulator-5554",
  "results": []
}
```

### 8.4 Rust 主流程伪代码

```rust
pub async fn start_mumu_read_task(
    app: AppHandle,
    request: MumuReadRequest,
) -> Result<MumuReadResult, MumuError> {
    let task_id = Uuid::new_v4().to_string();
    let start = Instant::now();
    let timeout = Duration::from_millis(request.timeout_ms.unwrap_or(45_000));

    emit(&app, &task_id, "finding_adb", 5, "正在查找 ADB...")?;
    let adb = locate_adb()?;

    emit(&app, &task_id, "listing_devices", 10, "正在确认模拟器...")?;
    let devices = adb_devices(&adb).await?;
    ensure_device_online(&devices, &request.device_id)?;

    let temp_dir = format!("/data/local/tmp/yys-analysis-mumu-{}", Uuid::new_v4());

    let result = async {
        emit(&app, &task_id, "requesting_root", 15, "正在临时获取模拟器调试权限...")?;
        let root = adb_su_available(&adb, &request.device_id).await?;
        if !root {
            return Err(MumuError::RootRequired);
        }

        emit(&app, &task_id, "finding_game", 25, "正在查找游戏进程...")?;
        let process = find_game_process(&adb, &request.device_id).await?;

        emit(&app, &task_id, "detecting_arch", 35, "正在识别游戏架构...")?;
        let arch = detect_arch(&adb, &request.device_id, process.pid).await?;

        emit(&app, &task_id, "pushing", 45, "正在准备读取组件...")?;
        adb_shell(&adb, &request.device_id, &format!("mkdir -p {}", temp_dir)).await?;
        let injector = resource_path("mumu-snapshot/yys-mumu-injector")?;
        let library = resource_path(match arch.as_str() {
            "arm64" => "mumu-snapshot/libyys-mumu-snapshot-arm64.so",
            _ => "mumu-snapshot/libyys-mumu-snapshot.so",
        })?;
        adb_push(&adb, &request.device_id, &injector, &format!("{}/injector", temp_dir)).await?;
        adb_push(&adb, &request.device_id, &library, &format!("{}/libsnapshot.so", temp_dir)).await?;
        adb_shell(&adb, &request.device_id, &format!("chmod 755 {}/injector", temp_dir)).await?;

        let mask = mask_from_groups(&request.groups);
        let remote_result = format!("{}/result.json", temp_dir);

        emit(&app, &task_id, "injecting", 55, "正在读取游戏数据...")?;
        let injector_cmd = format!(
            "{} {}/injector --pid {} --library {}/libsnapshot.so --result {} --async-result",
            temp_dir, temp_dir, process.pid, temp_dir, remote_result
        );
        adb_su_shell(&adb, &request.device_id, &injector_cmd).await?;

        emit(&app, &task_id, "waiting_result", 65, "正在等待游戏返回数据...")?;
        wait_for_remote_file(&adb, &request.device_id, &remote_result, timeout).await?;

        emit(&app, &task_id, "pulling", 75, "正在取回数据...")?;
        let local_result = temp_local_path("mumu-result.json")?;
        adb_pull(&adb, &request.device_id, &remote_result, &local_result).await?;

        emit(&app, &task_id, "parsing", 85, "正在解析数据...")?;
        let snapshot = parse_and_normalize(&local_result, &request.groups, mask)?;
        let snapshot_path = write_snapshot_atomic(&snapshot)?;

        Ok(MumuReadResult { ... })
    }.await;

    // 无论成功失败都清理
    let _ = adb_shell(&adb, &request.device_id, &format!("rm -rf {}", temp_dir)).await;
    restore_adb_permissions(&adb, &request.device_id).await;

    emit(&app, &task_id, "cleaning", 95, "正在恢复游戏与模拟器...")?;

    let mut result = result?;
    result.duration_ms = start.elapsed().as_millis() as u64;
    emit(&app, &task_id, "done", 100, "读取完成")?;
    Ok(result)
}
```

---

## 9. ADB 与设备/进程发现

### 9.1 找 adb

优先级：

1. 用户在设置中指定的路径。
2. MuMu 安装目录：
   - `D:\install\MuMuPlayer\nx_main\adb.exe`
   - `C:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe`
   - `C:\Program Files\MuMuPlayer-12.0\shell\adb.exe`
3. PATH 中的 `adb`。

实现 `locate_adb() -> Result<PathBuf>`，找不到返回 `ADB_NOT_FOUND`。

### 9.2 设备

```bash
adb devices -l
```

识别：

- `emulator-5554`
- `127.0.0.1:16384`
- `127.0.0.1:7555`（雷电，需排除或标注）

在线判断：状态为 `device`，不是 `offline` / `unauthorized`。

### 9.3 临时 root

MuMu 的 root 通常走 `su`：

```bash
adb -s <device> shell su -c id
# uid=0(root) 表示可用
```

失败时尝试：

```bash
adb -s <device> root
adb -s <device> wait-for-device
```

注意：`adb root` 会重启 adbd，后续命令要重新等待设备。

读取结束后：

```bash
adb -s <device> unroot
```

如果原本就是 root，不要执行 `unroot`，避免改变用户环境。实现时先记录初始状态。

### 9.4 找游戏进程

```bash
adb -s <device> shell pm list packages | grep -i onmyoji
adb -s <device> shell pidof com.netease.onmyoji
adb -s <device> shell pidof com.netease.onmyoji.wyzymnqsd_cps
```

或：

```bash
adb -s <device> shell ps -A | grep -i onmyoji
```

要求：

- 只接受白名单包名。
- 读 `/proc/<pid>/cmdline` 二次确认。
- 多开时，如果用户选了设备，优先该设备上的进程；多个进程返回列表让用户选，或选前台进程。
- 找不到时提示：「未检测到正在运行的阴阳师应用，请先启动游戏并登录。」

### 9.5 架构识别

优先：

```bash
adb -s <device> shell getprop ro.product.cpu.abi
```

值：

- `x86_64` → x86_64
- `arm64-v8a` → arm64

兜底：

```bash
adb -s <device> shell uname -m
```

或读 `/proc/<pid>/exe` 的 ELF header（`e_machine`：`0x3E` x86_64，`0xB7` aarch64）。

### 9.6 推送与执行

```bash
adb -s <device> shell mkdir -p /data/local/tmp/yys-analysis-mumu-<uuid>
adb -s <device> push <local_injector> /data/local/tmp/.../injector
adb -s <device> push <local_so>       /data/local/tmp/.../libsnapshot.so
adb -s <device> shell chmod 755 /data/local/tmp/.../injector
adb -s <device> shell su -c "/data/local/tmp/.../injector \
  --pid <pid> \
  --library /data/local/tmp/.../libsnapshot.so \
  --result /data/local/tmp/.../result.json \
  --async-result"
```

注意：

- 不能放在 `/vendor`，注入器会拒绝。
- 路径必须是绝对路径。
- `--async-result` 表示注入后立即返回，由 Rust 轮询结果文件。
- 同步模式可以省略 `--async-result`，但容易阻塞 adb，推荐异步。

### 9.7 等待与拉取

```bash
adb -s <device> shell "while [ ! -f <result> ]; do sleep 0.2; done"
```

实现上不要真的开一个 shell 循环，建议 Rust 每 200ms 执行：

```bash
adb -s <device> shell test -f <result> && echo yes
```

超时默认 30 秒（注入库内部也有 30 秒超时）。超时后：

- 杀掉注入器进程（如果还在）。
- 拉取 `yys-mumu-snapshot-debug.json`（如果存在）用于诊断。
- 返回 `RESULT_TIMEOUT`。

---

## 10. 注入器规格

二进制：`installed/resources/mumu-snapshot/yys-mumu-injector`（约 11 KB）

### 10.1 CLI

```bash
yys-mumu-injector \
  --pid <pid> \
  --library <absolute-path-to-so> \
  [--result <absolute-path-to-json>] \
  [--async-result]
```

规则：

- `pid > 1`。
- `library` 必须是绝对路径。
- `result` 必须是绝对路径。
- 拒绝 `/vendor` 路径。
- 参数缺失返回非 0，并输出错误 JSON。

### 10.2 退出码

| 码 | 含义 |
|---|---|
| 0 | 注入成功（异步模式下表示已触发） |
| 2 | 参数错误 |
| 3 | 进程不存在 / 无权限 |
| 4 | ptrace 失败 |
| 5 | 远程 mmap 失败 |
| 6 | dlopen 失败 |
| 7 | 结果文件未生成 |
| 8 | 其他 |

### 10.3 注入算法

```
1. 校验参数、路径、pid
2. 读 /proc/<pid>/cmdline，确认是白名单游戏包
3. 读 /proc/<pid>/maps，找 libc.so / libdl.so 基址
4. ptrace(PTRACE_ATTACH, pid)
5. waitpid(pid)
6. 保存寄存器
7. 在目标进程 mmap 一块 RWX 内存（远程 mmap）
8. 把 library 路径字符串写入远程内存
9. 解析目标进程的 dlopen / dlsym / mmap 地址
10. 构造远程调用：
      dlopen(library_path, RTLD_NOW | RTLD_GLOBAL)
11. 恢复寄存器
12. ptrace(PTRACE_DETACH, pid)
13. 异步模式：立即返回；同步模式：等待 result.json
```

### 10.4 关键实现点

- x86_64 与 arm64 的寄存器结构不同：
  - x86_64：`user_regs_struct`，`PTRACE_GETREGS` / `PTRACE_SETREGS`。
  - arm64：`PTRACE_GETREGSET` + `NT_PRSTATUS`，`user_pt_regs`。
- 远程调用前要保存并恢复：
  - `rip` / `pc`
  - `rsp` / `sp`
  - 参数寄存器
  - 返回值寄存器
- 远程 `mmap` 需要可执行权限；Android 上如果 SELinux 阻止，返回明确错误，不要尝试绕过。
- `dlopen` 失败时读取 `dlerror()`，写入 stderr / 结果 JSON。
- 注入完成后不要 `kill` 游戏进程。
- 如果 `ptrace` 被拒绝，提示用户确认「MuMu 已开启 Root，且 adb 有调试权限」。
- 只允许 attach 白名单包名，防止误注入系统进程。

### 10.5 输出

stdout 输出一行 JSON，便于 Rust 解析：

```json
{
  "ok": true,
  "pid": 12345,
  "library": "/data/local/tmp/.../libsnapshot.so",
  "result": "/data/local/tmp/.../result.json"
}
```

失败：

```json
{
  "ok": false,
  "stage": "ptrace-attach",
  "error": "ptrace attach 被拒绝，请确认 adb root 和模拟器调试权限"
}
```

---

## 11. 注入库 `.so` 规格

文件：

- `libyys-mumu-snapshot.so`（x86_64，约 215 KB）
- `libyys-mumu-snapshot-arm64.so`（arm64，约 213 KB）

### 11.1 职责

1. 在游戏进程内被 `dlopen`。
2. 找到游戏内嵌的 CPython。
3. 拿 GIL。
4. 执行内嵌采集脚本。
5. 把结果写成 JSON。
6. 释放 GIL。
7. 不修改游戏业务数据。

### 11.2 解析 Python 符号

需要：

```c
int  (*Py_IsInitialized)(void);
PyGILState_STATE (*PyGILState_Ensure)(void);
void (*PyGILState_Release)(PyGILState_STATE);
int  (*PyRun_SimpleString)(const char *);
```

查找顺序：

1. `dlopen(NULL, RTLD_NOW)` + `dlsym(RTLD_DEFAULT, "Py_IsInitialized")`。
2. 遍历 `/proc/self/maps`，找 `libpython*.so` 或游戏主库，`dlopen` 后 `dlsym`。
3. 解析 ELF 的 `.dynsym`，按符号名查找（适用于符号未导出但存在于动态符号表的情况）。
4. 都失败 → 写 `python-symbol-missing`。

### 11.3 执行脚本

推荐使用 `PyRun_SimpleString`，代码形态：

```c
// script 是解密后的 Python 源码
// 注意：不要用 %s 直接拼接，先构造 Python 字符串字面量或使用 PyRun_String
char *code = build_exec_code(script, mask);
int rc = PyRun_SimpleString(code);
```

逻辑等价于：

```python
exec(compile(<script>, "<yys-reader>", "exec"), {"__YYS_READ_MASK__": mask})
```

要点：

- `mask` 用 `uint32_t`，通过 `%u` 注入。
- 脚本源码必须做 Python 字符串转义，避免引号/反斜杠破坏代码。
- 更稳妥的做法：用 `PyRun_String` + `PyDict` 传 globals，避免拼接源码。
- 不要调用 `Py_Finalize()`。
- 不要长期持有 GIL。

### 11.4 采集脚本的存放

现有 `.so` 内嵌的是加密/混淆后的脚本，字符串中只能看到：

```
<yys-reader>
YYS_SCRIPT_SHA256:13756e136bd8c9cb52ca411d34b8964316c074a9e9b197100c2f9d1051039a12
```

实现时：

- 把脚本作为字节数组嵌入 `.so`。
- 运行时解密到内存。
- 校验 SHA256。
- 不落盘、不打印。
- 脚本更新时同步更新哈希。

> 如果你无法还原现有加密脚本，就按第 12 节的契约**重写**采集脚本。不要试图从 `.so` 里直接提取明文，现有版本没有明文。

### 11.5 结果路径

默认：

```
/data/user/<uid>/<package>/cache/yys-mumu-snapshot-result.json
/data/user/<uid>/<package>/cache/yys-mumu-snapshot-debug.json
```

也支持注入器传入的 `--result` 路径。

写入要求：

- UTF-8。
- 先写 `result.json.tmp`，再 `rename` 成 `result.json`，保证读取方不会读到半截文件。
- 权限 `0644`，所有者为游戏 uid。
- 失败也要写错误 JSON（`ok: false`），方便 Rust 显示具体阶段。

### 11.6 错误阶段

| stage | 含义 | 用户提示 |
|---|---|---|
| `python-state` | 内嵌 Python 未初始化 | 游戏还没完全启动，请进入主界面后重试 |
| `python-symbol-missing` | 找不到 Python 符号 | 当前游戏版本暂不支持 |
| `python-symbols-found` | 找到符号但 API 不完整 | 当前游戏版本暂不支持 |
| `resolve-python-api` | 解析 Python API 失败 | 读取组件与游戏版本不匹配 |
| `load-arm64-bridge` | arm64 bridge 加载失败 | 当前模拟器架构不支持 |
| `native-bridge-api` | NativeBridge API 不可用 | 当前模拟器架构不支持 |
| `run-python` | 脚本执行失败 | 游戏版本可能已更新，请检查适配 |
| `read-selection` | 读取选中数据组失败 | 请重试或减少数据组 |
| `arm64-library-path` | arm64 库路径错误 | 安装包不完整，请重新安装 |

### 11.7 arm64 分支

x86_64 Windows 上跑 arm64 游戏时，可能需要：

```c
void *handle = dlopen("/system/lib64/libnativebridge.so", RTLD_NOW);
NativeBridgeLoadLibraryExt = dlsym(handle, "NativeBridgeLoadLibraryExt");
NativeBridgeCreateNamespace = dlsym(handle, "NativeBridgeCreateNamespace");
```

流程：

1. 创建 namespace。
2. 用 `NativeBridgeLoadLibraryExt` 加载 arm64 版 `.so`。
3. 如果失败，尝试 `/apex/com.android.art/lib64/libnativebridge.so`。
4. 记录 `nativeBridgeError` 到 debug JSON。

> 这一段只在跨架构时启用；同架构直接 `dlopen` 即可。

---

## 12. 游戏内采集脚本规格

这是整个功能最难的部分。**注入管道可以照抄，游戏对象路径必须按版本适配。**

### 12.1 运行环境

- 运行在游戏进程的 CPython VM 内。
- 不能假设有网络、不能 `pip install`。
- 可以使用 Python 标准库（`json`、`time`、`gc`、`sys`）。
- 尽量兼容 Python 2/3 语法（如果不确定游戏版本）：
  - 不用 f-string。
  - 用 `.format()`。
  - 用 `isinstance(x, (int, long))` 时做兼容。
- 不要 `print`，stdout 可能被游戏占用。
- 不要写日志到游戏目录。

### 12.2 输入 / 输出契约

建议脚本结构：

```python
# 由 .so 注入的全局变量
MASK = __YYS_READ_MASK__

def read_all(mask):
    result = {
        "format": "mumu-snapshot-v1",
        "capturedAt": now_iso(),
        "scope": {},
        "warnings": [],
    }
    if mask & 1:
        result["scope"]["souls"] = True
        result["hero_equips"] = read_souls()
    if mask & 2:
        result["scope"]["heroes"] = True
        result["heroes"] = read_heroes()
        result["heroBookShards"] = read_shards()
    if mask & 4:
        result["scope"]["items"] = True
        result["currency"] = read_currency()
        result["collections"] = read_collections()
    if mask & 8:
        result["scope"]["realmCards"] = True
        result["realmCards"] = read_realm_cards()
    if mask & 16:
        result["scope"]["guild"] = True
        result["guild"] = read_guild()
    if mask & 32:
        result["scope"]["taskRecords"] = True
        result["taskRecords"] = read_tasks()
    result["player"] = read_player()
    return result

__YYS_RESULT__ = read_all(MASK)
```

序列化与写文件可以由 `.so` 完成，也可以由脚本完成。推荐：

```python
import json
with open(__YYS_RESULT_PATH__, "w") as f:
    json.dump(__YYS_RESULT__, f, ensure_ascii=False)
```

如果使用这种方案，`.so` 需要在 globals 里额外传入 `__YYS_RESULT_PATH__`。

### 12.3 只读约束

脚本中禁止：

- 给游戏对象赋值。
- 调用会改变状态的方法（购买、领取、装备、升级、出战）。
- 调用网络接口。
- 修改文件。
- `eval` 用户输入。
- 长时间占用 GIL。

只允许：

- `getattr`
- 字典 / 列表读取
- `len`
- 遍历
- 复制到普通 dict / list

### 12.4 如何找游戏对象

不要硬编码一个版本的对象路径。用「发现 + 适配」：

1. **模块发现**
   ```python
   import sys
   candidates = [name for name in sys.modules if "yys" in name.lower() or "onmyoji" in name.lower()]
   ```
2. **全局对象发现**
   - 遍历候选模块的 `__dict__`。
   - 找类名包含 `Player`、`Role`、`Hero`、`Soul`、`Guild`、`Task` 的单例。
3. **GC 发现**
   ```python
   import gc
   for obj in gc.get_objects():
       cls = type(obj).__name__
       if cls in ("Player", "RoleData", ...):
           ...
   ```
   注意性能：`gc.get_objects()` 可能很慢，只在启动时做一次，缓存结果。
4. **版本适配**
   - 用 `playerMeta.globals_probe.res_version` / `script_version` 选择 adapter。
   - adapter 只描述「从哪里拿」，不写业务逻辑。

### 12.5 Adapter 结构

```python
ADAPTERS = [
    {
        "id": "cn-2026-01",
        "match": {
            "res_version_prefix": "2026.01",
        },
        "paths": {
            "player": ["game.globals", "player"],
            "souls": ["game.globals", "player", "hero_equips"],
            "heroes": ["game.globals", "player", "heroes"],
            "items": ["game.globals", "player", "currency"],
            "realmCards": ["game.globals", "player", "realmCards"],
            "guild": ["game.globals", "player", "guild"],
            "tasks": ["game.globals", "player", "taskRecords"],
        },
    },
    # ... 其余 14 个版本
]
```

选择逻辑：

```python
def pick_adapter(player_meta):
    version = player_meta.get("globals_probe", {}).get("res_version", "")
    for adapter in ADAPTERS:
        if version.startswith(adapter["match"]["res_version_prefix"]):
            return adapter
    return ADAPTERS[0]  # 兜底，并在 warnings 里记录
```

> 现有安装包标注「15 个适配条目」。实现时至少保留 adapter 机制，数量可以逐步补。

### 12.6 原始数据字段

#### player

```json
{
  "name": "玩家名",
  "level": 60,
  "platform": "android",
  "serverId": 10117,
  "serverName": "服务器名",
  "shortId": "305788",
  "playerMeta": {
    "create_time": 0,
    "exp": 0,
    "globals_probe": {
      "AVATAR_ID": 0,
      "app_version": "...",
      "engine_version": "...",
      "script_version": "...",
      "res_version": "...",
      "currentRegionName": "..."
    }
  }
}
```

必填：

- `name`
- `shortId`（没有它，Python 引擎无法识别角色）
- `capturedAt`

#### 御魂 hero_equips

```json
{
  "id": 123456,
  "setId": 12,
  "slot": 3,
  "quality": 6,
  "level": 15,
  "mainAttrType": "attack_flat",
  "mainAttrValue": 33.0,
  "subAttributes": [
    {
      "type": "hp_rate",
      "value": 0.01707929735657777,
      "enhancementCount": 0
    }
  ],
  "equippedState": 0,
  "garbage": false,
  "initialSubstatCount": null
}
```

要点：

- `id` 优先用游戏内稳定 ID。
- `quality` 就是星级。
- `subAttributes` 是数组，顺序重要，`attribute_index` 用它。
- `initialSubstatCount` 可能为 `null`。
- `value` 用原始小数，不要在这里乘 100。

#### 式神 heroes

```json
{
  "instanceId": 10001,
  "shikigamiId": "202",
  "star": 2,
  "level": 20,
  "exp": null,
  "locked": false,
  "awakened": false,
  "skinId": null,
  "skills": [
    { "skillId": 101, "level": 1 }
  ],
  "selectedSkillIds": []
}
```

#### 碎片 heroBookShards

数组行：

```json
[217, 2, 0, 50, 0]
```

列含义（按现有解析）：

| 列 | 含义 |
|---|---|
| 0 | 式神 ID |
| 1 | 稀有度 / 标记 |
| 2 | 已有碎片 |
| 3 | 所需碎片 |
| 4 | 其他 |

#### 资源 currency / items

```json
{
  "coin": 0,
  "jade": 0,
  "action_point": 0,
  "s_jade": 0,
  "mystery_amulet": 0,
  "honor": 0,
  "medal": 0,
  "ofuda": 0,
  "broken_amulet": 0,
  "ar_amulet": 0,
  "scale": 0,
  "reverse_scale": 0,
  "demon_soul": 0,
  "contrib": 0,
  "skin_token": 0,
  "sp_skin_token": 0,
  "foolery_pass": 0,
  "totem_pass": 0,
  "realm_raid_pass": 0,
  "auto_point": 0,
  "gold_ofuda": 0
}
```

#### 外观 collections

```json
{
  "kinds": {
    "battle": [ ... ],
    "frame": [ ... ],
    "skin": [ ... ],
    "yard": [ ... ]
  }
}
```

只取每类数组长度。

#### 结界卡 realmCards

数组行：

```json
[200444, 6, [4000, 1]]
```

按现有解析：

| 列 | 含义 |
|---|---|
| 0 | 记录 ID |
| 1 | itemId |
| 2 | 星级 / 等级 |
| 3 | 数量 / 附加信息 |

实际结构可能因版本不同，adapter 里做字段映射。

#### 寮 guild

```json
{
  "id": 0,
  "shortId": 0,
  "serverId": 0,
  "level": 0,
  "funds": 0,
  "activeMemberCount": 0,
  "activeRank": 0,
  "createTime": 0,
  "creatorId": 0,
  "guildBadge": 0,
  "pvpRank": 0,
  "pvpScore": 0,
  "extra": { "name": "...", "member_count": 87 },
  "members": [ ... ]
}
```

#### 任务 taskRecords

```json
{
  "schemaVersion": 1,
  "daily": {
    "bossRetreat": {
      "available": true,
      "challengeCompleted": false,
      "opened": true,
      "recordDateBeijing": "2026-12-06",
      "rewardClaimed": false,
      "source": "login_memory"
    },
    "bountySeals": {
      "entries": [
        {
          "finished": false,
          "id": 0,
          "name": "...",
          "rewards": [{ "count": 1, "itemId": 0, "name": "..." }],
          "rewardsAvailable": true,
          "taskId": 0
        }
      ]
    }
  },
  "weekly": { ... },
  "realmCardStatus": {
    "own": { "active": false, "available": true },
    "foster": { "active": false, "available": true }
  },
  "fragmentGiftCooldown": 0,
  "pvpProfile": { ... }
}
```

解析层只关心 `available` 和布尔状态字段，其余原样保留。

### 12.7 容错

- 每个数据组独立 `try/except`。
- 单组失败：
  - 不抛全局异常。
  - 记录 `warnings: [{group, error}]`。
  - 该组 `scope` 可以保持 `false`，或标记 `completeness: "partial"`。
- 单个对象失败：
  - 跳过该对象，计数 `excludedCount`。
  - 不要因为一个御魂字段缺失导致整批失败。
- 时间预算：
  - 脚本内记录开始时间，超过 20 秒停止继续遍历。
  - 已读到的数据仍然返回。
- 内存：
  - 不要复制整个游戏对象图，只复制需要的字段。

### 12.8 完整性

- `scope` 里每个组用 `true/false` 表示是否真的读到。
- `completeness`：
  - `complete`：所有请求组都成功。
  - `partial`：部分组失败。
- `excludedCount` / `excludedHeroCount`：跳过的对象数。
- `warnings`：字符串数组，给用户和日志看。

---

## 13. 原始 JSON 契约

### 13.1 顶层

```json
{
  "version": 1,
  "snapshotId": "uuid",
  "fileName": "...",
  "sourceKind": "mumu",
  "completeness": "complete",
  "importedAt": "2026-12-06T09:11:48.791Z",
  "capturedAt": "2026-12-06T09:11:48.791Z",
  "rawSha256": "...",
  "soulCount": 4353,
  "normalizedSouls": [],
  "normalizedShikigami": [],
  "normalizedItems": {},
  "normalizedRealmCards": [],
  "sourcePayload": {},
  "integrityMac": "..."
}
```

### 13.2 sourcePayload

```ts
interface SourcePayload {
  format: "mumu-snapshot-v1";
  capturedAt: string;
  completeness: "complete" | "partial";
  player: RawPlayer;
  scope: Scope;
  heroes: RawHero[];
  hero_equips: RawSoul[];
  heroBookShards: number[][];
  heroesBagCount: number;
  heroesBagEntries: unknown[];
  currency: Record<string, number>;
  collections: { kinds: Record<string, unknown[]> };
  realmCards: number[][];
  guild: RawGuild | null;
  taskRecords: RawTasks;
  equipPresets: unknown[];
  lineupPresets: unknown[];
  accountComparison: unknown;
  diagnostics: unknown;
  excludedCount: number;
  excludedHeroCount: number;
  inventoryCount: number;
  retainedCount: number;
  source: string;
  warnings: string[];
  identityNamespace: string;
  leaderboardDirectCapture: unknown;
  storyTasks: unknown;
  heroStoryProgress: unknown;
  heroShardBinding: unknown;
  hunlings: unknown[];
}
```

### 13.3 归一化字段

#### normalizedSouls

```ts
interface NormalizedSoul {
  source_stable_id: number | string;
  set_id: number;
  slot: number;
  quality: number;          // 星级
  level: number;
  main_attr_type: string;
  main_attr_value: number;
  initial_substat_count: number | null;
  identity_quality: "stable" | "composite";
  locked_in_source: boolean | null;
  equipped_state: number | string;
  source_json: string;
  attributes: NormalizedAttribute[];
}

interface NormalizedAttribute {
  attribute_index: number;
  attribute_type: string;
  value: number;             // 原始小数，未乘 100
  enhancement_count: number;
  enhancement_count_provenance: "source" | "inferred";
  fixed_attribute: boolean;
}
```

#### normalizedShikigami

```ts
interface NormalizedShikigami {
  instanceId: number;
  shikigamiId: string;
  star: number;
  level: number;
  exp: number | null;
  locked: boolean;
  awakened: boolean;
  skinId: number | null;
  skills: { skillId: number; level: number }[];
  selectedSkillIds: number[];
}
```

#### normalizedItems

```ts
type NormalizedItems = Record<
  | "coin" | "jade" | "action_point" | "s_jade" | "mystery_amulet"
  | "honor" | "medal" | "ofuda" | "broken_amulet" | "ar_amulet"
  | "scale" | "reverse_scale" | "demon_soul" | "contrib"
  | "skin_token" | "sp_skin_token" | "foolery_pass" | "totem_pass"
  | "realm_raid_pass" | "auto_point" | "gold_ofuda",
  number
>;
```

#### normalizedRealmCards

```ts
interface NormalizedRealmCard {
  id: number;
  itemId: number;
  star: number;
  count: number;
  raw: unknown;
}
```

---

## 14. Rust 归一化规格

文件：`app/src-tauri/src/application/importer/mumu_parse.rs`

### 14.1 输入

- 注入器拉回的 `result.json`。
- 请求的 `groups`。
- `mask`。

### 14.2 步骤

```
1. serde_json 解析为 RawSnapshot
2. 校验 format == "mumu-snapshot-v1"
3. 校验 player.shortId / name / capturedAt
4. 按 scope 和请求组，过滤掉未请求的数据
5. 生成 normalizedSouls
6. 生成 normalizedShikigami
7. 生成 normalizedItems
8. 生成 normalizedRealmCards
9. 计算计数
10. 计算 rawSha256（对 sourcePayload 的规范化 JSON）
11. 生成 snapshotId（UUID v4）
12. 生成 integrityMac
13. 组装最终 Snapshot JSON
14. 原子写文件
```

### 14.3 御魂归一化

```rust
fn normalize_soul(raw: &RawSoul, captured_at: &str) -> NormalizedSoul {
    NormalizedSoul {
        source_stable_id: raw.id,
        set_id: raw.set_id,
        slot: raw.slot,
        quality: raw.quality,
        level: raw.level,
        main_attr_type: raw.main_attr_type.clone(),
        main_attr_value: raw.main_attr_value,
        initial_substat_count: raw.initial_substat_count,
        identity_quality: if raw.id > 0 { "stable" } else { "composite" },
        locked_in_source: None,
        equipped_state: raw.equipped_state.clone(),
        source_json: serde_json::to_string(raw).unwrap(),
        attributes: raw.sub_attributes.iter().enumerate().map(|(i, a)| {
            NormalizedAttribute {
                attribute_index: i as u32,
                attribute_type: a.attr_type.clone(),
                value: a.value,
                enhancement_count: a.enhancement_count,
                enhancement_count_provenance: "source",
                fixed_attribute: false,
            }
        }).collect(),
    }
}
```

### 14.4 计数

```rust
struct ReadCounts {
    souls: usize,
    shikigami: usize,
    items: usize,
    realm_cards: usize,
    guild_members: usize,
    daily_tasks: usize,
    weekly_tasks: usize,
}
```

### 14.5 哈希与完整性

- `rawSha256`：对 `sourcePayload` 的稳定序列化结果做 SHA-256。
- `integrityMac`：`HMAC-SHA256(local_secret, snapshot_payload)`。
  - `local_secret` 存 Windows DPAPI 或应用私有配置。
  - 导入时校验，不一致则拒绝，提示「快照完整性校验失败」。
  - 如果暂时不做，也要保留字段，写空字符串，后续补。

### 14.6 写文件

目录：

```
%APPDATA%\com.yys.analysis
```

文件名：

```
current-data-<uuid>.json
```

规则：

- 先写 `current-data-<uuid>.json.tmp`。
- `fsync`。
- `rename` 为最终文件。
- 可选：同时写一份 `-snapshot-<uuid>.json` 历史副本。
- 清理旧文件：保留最近 N 份，避免磁盘膨胀。

---

## 15. Python 引擎解析规格

文件：`engine/src/yinyangdai_engine/local_capture.py`

### 15.1 数据源

优先级：

1. 环境变量 `YINYANGDAI_LOCAL_SOURCE_DIR`。
2. `%APPDATA%\com.yys.analysis`。

扫描：

```
current-data-*.json
```

跳过：

- 文件名包含 `-snapshot-`。
- 符号链接。
- 大小为 0。
- 大于 128 MB。
- 读前读后 `mtime` / `size` 不一致。

错误：

```
快照正在更新/未完整写入，请稍后重试
```

### 15.2 头部校验

```python
short_id = payload["sourcePayload"]["player"]["shortId"]
name = payload["sourcePayload"]["player"]["name"]
captured_at = payload["sourcePayload"]["capturedAt"]
```

缺任一字段 → 跳过该文件。

### 15.3 revision

```python
revision = sha256(f"{file_name}:{mtime_ns}:{size}").hexdigest()
```

按 `shortId` 分组，取 `capturedAt` 最新的一份。

### 15.4 图鉴

从 `current-analysis.sqlite3` 只读打开：

```python
sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
```

查询：

```sql
SELECT set_id, name FROM soul_set;
SELECT shikigami_id, name, rarity FROM shikigami;
```

查不到时：

- 御魂套装名回退为 `set_id`。
- 式神名回退为 `shikigamiId`。

### 15.5 属性映射

```python
ATTRIBUTES = {
    "hp_flat": "生命",
    "attack_flat": "攻击",
    "defense_flat": "防御",
    "speed": "速度",
    "hp_rate": "生命加成",
    "attack_rate": "攻击加成",
    "defense_rate": "防御加成",
    "crit_rate": "暴击",
    "crit_damage": "暴击伤害",
    "effect_hit": "效果命中",
    "effect_resist": "效果抵抗",
}
```

百分比规则：

```python
if kind in ATTRIBUTES and kind != "speed" and not kind.endswith("_flat"):
    value = round(value * 100, 6)
    unit = "%"
else:
    unit = ""
```

### 15.6 资源映射

```python
RESOURCES = {
    "coin": "gold",
    "jade": "magatama",
    "action_point": "stamina",
    "s_jade": "soul_jade",
    "mystery_amulet": "blue_ticket",
}
```

### 15.7 外观映射

```python
APPEARANCES = {
    "skin": "skins",
    "frame": "avatar_frames",
    "yard": "courtyard_themes",
    "battle": "battle_themes",
}
```

取 `len(collections["kinds"][kind])`。

### 15.8 任务映射

```python
TASKS = {
    "bossRetreat": ("首领退治", "challengeCompleted"),
    "coOpBattle": ("协同斗技", "completed"),
    "encounterDemon": ("逢魔之时", "completed"),
    "guildThirty": ("寮三十", "completed"),
    "kirin": ("麒麟", "participatedToday"),
    "everlastingSeaBonus": ("永生之海加成", "completed"),
    "pvp": ("斗技周任务", "completed"),
    "secretDungeon": ("秘闻副本", "completed"),
    "trueSnakeRewards": ("真蛇奖励", "completed"),
}
```

过滤：

```python
if task.get("available") is True and isinstance(task.get(state_key), bool):
    out.append({
        "no": index,
        "title": title,
        "done": task[state_key],
    })
```

### 15.9 御魂转换

```python
def convert_soul(soul, captured_at, sets):
    return {
        "id": soul["source_stable_id"],
        "set": sets.get(soul["set_id"], str(soul["set_id"])),
        "slot": soul["slot"],
        "level": soul["level"],
        "star": soul["quality"],
        "main_attr": ATTRIBUTES.get(soul["main_attr_type"], soul["main_attr_type"]),
        "main_value": soul["main_attr_value"],
        "captured_at": captured_at,
        "sub_attrs": [
            (
                ATTRIBUTES.get(attr["attribute_type"], attr["attribute_type"]),
                round(attr["value"] * 100, 6) if is_percent(attr["attribute_type"]) else attr["value"],
                "%" if is_percent(attr["attribute_type"]) else "",
            )
            for attr in soul["attributes"]
        ],
    }
```

### 15.10 式神/图鉴转换

- `shikigami_stats.total = len(normalizedShikigami) + heroesBagCount`
- `shikigami_stats.six_star = count(star == 6)`
- `shikigami_stats.max_level = max(level)`
- `shikigami_catalog`：从 sqlite 读全量，按稀有度分组。
- `shikigami_collected`：已拥有式神的 `shikigamiId` 集合。
- `fragments`：`heroBookShards` 行，`row[0]` 查式神名，`row[1]` 已有，`row[3]` 所需。

### 15.11 结界卡

```python
def convert_cards(payload):
    out = []
    for key in ("own", "foster"):
        item = payload["taskRecords"]["realmCardStatus"][key]
        if not item.get("active"):
            continue
        out.append({
            "name": "结界卡 #{}".format(item["itemId"]),
            "expires": epoch_to_iso(item.get("expires")),
        })
    return out
```

`epoch_to_iso`：

```python
if isinstance(v, (int, float)) and 1_000_000_000 <= v <= 3_000_000_000:
    return datetime.utcfromtimestamp(v).isoformat() + "Z"
```

### 15.12 组装 Snapshot

```python
def convert_capture(record, groups, catalogs):
    payload = record["sourcePayload"]
    scope = payload.get("scope", {})
    snapshot = {}

    if "souls" in groups and scope.get("souls"):
        snapshot["souls"] = [convert_soul(s, ...) for s in record["normalizedSouls"]]

    if "heroes" in groups and scope.get("heroes"):
        snapshot["character"] = convert_character(payload)
        snapshot["shikigami_stats"] = ...
        snapshot["shikigami_catalog"] = ...
        snapshot["shikigami_collected"] = ...
        snapshot["fragments"] = ...

    if "items" in groups and scope.get("items"):
        snapshot["assets"] = convert_items(payload)
        snapshot["appearance"] = convert_appearance(payload)

    if "realmCards" in groups and scope.get("realmCards"):
        snapshot["barrier_cards"] = convert_cards(payload)

    if "guild" in groups and scope.get("guild"):
        snapshot["guild"] = convert_guild(payload)

    if "taskRecords" in groups and scope.get("taskRecords"):
        snapshot["tasks_daily"] = convert_tasks(payload["taskRecords"]["daily"])
        snapshot["tasks_weekly"] = convert_tasks(payload["taskRecords"]["weekly"])

    Snapshot.model_validate(snapshot)
    return snapshot
```

没有任何组：

```python
raise ValueError("这个快照缺少所选数据组")
```

### 15.13 去重与冲突

```python
revision = compute_revision(file)
if revision != request.revision:
    raise HTTPException(409, "快照已更新，请刷新后重试")

if revision == last_read_capture:
    return {"unchanged": True, "captured_at": captured_at}

if missing_groups:
    return {"missing_groups": missing_groups}
```

### 15.14 HTTP API

#### GET `/characters/local-captures`

返回可读快照列表：

```json
{
  "captures": [
    {
      "file": "current-data-....json",
      "revision": "...",
      "captured_at": "...",
      "character": { "short_id": "305788", "name": "..." },
      "groups": ["souls", "heroes"],
      "counts": { "souls": 4353, "shikigami": 1159 }
    }
  ]
}
```

#### POST `/characters/local-captures/read`

请求：

```json
{
  "revision": "...",
  "groups": ["souls", "heroes", "items", "realmCards", "guild", "taskRecords"]
}
```

响应：

```json
{
  "ok": true,
  "character_id": "...",
  "captured_at": "...",
  "counts": { "souls": 4353 },
  "unchanged": false,
  "missing_groups": []
}
```

---

## 16. 数据库

数据库：`%APPDATA%\com.yys.analysis\current-analysis.sqlite3`

### 16.1 快照表

```sql
CREATE TABLE snapshot (
  id TEXT PRIMARY KEY,
  profile_id TEXT NOT NULL,
  raw_sha256 TEXT NOT NULL,
  content_fingerprint TEXT NOT NULL,
  scope_fingerprint TEXT NOT NULL,
  source_kind TEXT NOT NULL,
  completeness TEXT NOT NULL,
  scope_json TEXT NOT NULL,
  captured_at TEXT NOT NULL,
  game_version TEXT,
  adapter_version TEXT,
  parser_version TEXT,
  catalog_version TEXT,
  parent_snapshot_id TEXT,
  forced INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE UNIQUE INDEX snapshot_dedupe
ON snapshot(content_fingerprint, scope_fingerprint, completeness);
```

### 16.2 御魂表

```sql
CREATE TABLE snapshot_soul (
  snapshot_id TEXT NOT NULL,
  internal_id TEXT NOT NULL,
  source_stable_id TEXT,
  identity_quality TEXT NOT NULL,
  set_id INTEGER,
  slot INTEGER,
  quality INTEGER,
  level INTEGER,
  main_attr_type TEXT,
  main_attr_value REAL,
  initial_substat_count INTEGER,
  locked_in_source INTEGER,
  equipped_state TEXT,
  source_json TEXT NOT NULL,
  discarded_in_source INTEGER,
  PRIMARY KEY (snapshot_id, internal_id)
);

CREATE TABLE soul_attribute (
  snapshot_id TEXT NOT NULL,
  soul_internal_id TEXT NOT NULL,
  attribute_index INTEGER NOT NULL,
  attribute_type TEXT NOT NULL,
  value REAL NOT NULL,
  enhancement_count INTEGER,
  count_provenance TEXT,
  fixed_attribute INTEGER,
  PRIMARY KEY (snapshot_id, soul_internal_id, attribute_index)
);
```

### 16.3 存量跟踪

```sql
CREATE TABLE inventory_item (
  profile_id TEXT NOT NULL,
  soul_key TEXT NOT NULL,
  snapshot_id TEXT,
  soul_internal_id TEXT,
  first_seen_snapshot_id TEXT,
  last_seen_snapshot_id TEXT,
  presence_state TEXT,
  updated_at TEXT,
  PRIMARY KEY (profile_id, soul_key)
);

CREATE TABLE snapshot_inventory_item (
  snapshot_id TEXT NOT NULL,
  profile_id TEXT NOT NULL,
  soul_key TEXT NOT NULL,
  presence_state TEXT,
  PRIMARY KEY (snapshot_id, soul_key)
);

CREATE TABLE profile_current_snapshot (
  profile_id TEXT PRIMARY KEY,
  snapshot_id TEXT NOT NULL,
  selected_at TEXT NOT NULL
);
```

### 16.4 激活

激活新快照时：

1. 写 `profile_current_snapshot`。
2. 清缓存 / 决策 / 分析待办。
3. 更新角色档案。
4. 不删除旧快照，支持回滚。

---

## 17. 错误码与提示

| code | 场景 | 提示 | 建议 |
|---|---|---|---|
| `ADB_NOT_FOUND` | 找不到 adb | 未找到 ADB，请在设置中指定 MuMu 的 adb 路径 | 打开设置 |
| `DEVICE_NOT_FOUND` | 设备不在线 | 模拟器未连接，请先启动 MuMu | 重新检测 |
| `ROOT_REQUIRED` | su 不可用 | 请在 MuMu 设置中开启 Root 后重试 | 打开帮助 |
| `GAME_NOT_FOUND` | 没找到游戏进程 | 未检测到正在运行的阴阳师，请启动并登录 | 重新检测 |
| `GAME_NOT_READY` | Python 未初始化 | 游戏还没完全启动，请进入主界面后重试 | 重试 |
| `ARCH_UNSUPPORTED` | 架构不支持 | 当前模拟器架构暂不支持 | 换 MuMu 12 |
| `PUSH_FAILED` | push 失败 | 读取组件推送失败 | 检查磁盘/权限 |
| `PTRACE_DENIED` | 注入被拒 | 注入被系统拒绝，请确认 Root 与调试权限 | 重试 |
| `INJECT_FAILED` | dlopen 失败 | 读取组件加载失败 | 查看详情 |
| `RESULT_TIMEOUT` | 30 秒无结果 | 读取超时，请重试 | 重试 |
| `RESULT_INVALID` | JSON 损坏 | 读取结果无效 | 重试 |
| `PARSE_FAILED` | 解析失败 | 数据解析失败 | 提交日志 |
| `IMPORT_FAILED` | 引擎导入失败 | 数据导入失败 | 重试 |
| `CANCELLED` | 用户取消 | 已取消读取 | - |

错误对象：

```ts
interface MumuError {
  code: string;
  message: string;
  detail?: string;
  stage?: string;
}
```

日志要求：

- 记录 `task_id`、设备、pid、架构、阶段、耗时。
- 不记录玩家名、shortId 等隐私字段到远端。
- 本地日志保留最近 7 天。

---

## 18. 安全、稳定、合规

### 18.1 只读

- 采集脚本只读。
- 注入器只 `dlopen`，不 patch 代码。
- 不修改游戏文件、不修改存档。
- 不 hook 网络。

### 18.2 最小权限

- 只在读取期间临时 root。
- 读取结束恢复普通 adb。
- 临时目录用随机 UUID，结束 `rm -rf`。
- 拒绝 `/vendor`、`/system` 等系统路径。

### 18.3 进程白名单

只允许：

```
com.netease.onmyoji
com.netease.onmyoji.wyzymnqsd_cps
```

注入前读 `/proc/<pid>/cmdline` 校验。

### 18.4 稳定性

- 注入前确认游戏在前台或至少已初始化 Python。
- 拿 GIL 后尽快释放。
- 所有异常路径都要 `PyGILState_Release`。
- 不在游戏主线程做长时间遍历；如果必须，控制在 20 秒内。
- 读取失败不影响游戏运行。

### 18.5 合规

- 仅限本人账号、本机使用。
- 遵守游戏用户协议；如果游戏明确禁止第三方读取，用户需自行承担风险。
- 不提供绕过反作弊、绕过证书固定、修改内存的能力。
- 不把工具用于商业化代练、账号交易。

---

## 19. 测试计划

### 19.1 单元测试（不需要模拟器）

准备 fixtures：

- `tests/fixtures/mumu-result-minimal.json`：只含 player + 1 个御魂。
- `tests/fixtures/mumu-result-full.json`：6 组完整数据（可脱敏）。
- `tests/fixtures/mumu-result-partial.json`：缺一个组。
- `tests/fixtures/mumu-result-invalid.json`：坏 JSON。

用例：

| 用例 | 断言 |
|---|---|
| 御魂百分比 | `0.017079...` → `1.70793%` |
| 速度不乘 100 | `speed=10` → `10` |
| 套装名回退 | sqlite 无记录时用 `set_id` |
| 任务映射 | `bossRetreat.challengeCompleted=true` → `done=true` |
| 任务不可用 | `available=false` 不输出 |
| 结界卡 active | false 不输出 |
| 结界卡过期 | epoch 转 ISO |
| revision 去重 | 同 revision 返回 `unchanged` |
| revision 过期 | 返回 409 |
| 缺组 | 返回 `missing_groups` |
| 空组 | 抛「这个快照缺少所选数据组」 |

### 19.2 集成测试（需要 MuMu）

| 用例 | 步骤 | 断言 |
|---|---|---|
| 官方服全量 | 启动官方服，读 6 组 | 成功，计数 > 0 |
| 渠道服回退 | 只装渠道服 | 自动回退并成功 |
| 只读任务 | 勾选任务记录 | 只更新任务 |
| 未开 Root | 关闭 Root | 报 `ROOT_REQUIRED`，游戏不崩 |
| 未启动游戏 | 关游戏 | 报 `GAME_NOT_FOUND` |
| 超时 | 人为阻塞 | 30 秒后 `RESULT_TIMEOUT`，清理完成 |
| 重复读取 | 连续点两次 | 第二次 `unchanged` 或复用 |
| arm64 | arm64 模拟器 | 注入成功 |
| 取消 | 读取中点取消 | 任务停止，临时文件清理 |

### 19.3 验收标准

- [ ] 6 组数据都能读出，计数与游戏内一致（允许 ±1 的边界差异）。
- [ ] 同一份数据重复读取不重复写库。
- [ ] 读取后游戏可继续操作，无闪退、无卡死。
- [ ] 临时文件清理干净。
- [ ] adb 权限恢复。
- [ ] 失败有明确错误码和中文提示。
- [ ] 解析层单测覆盖率 ≥ 80%。
- [ ] 日志不含敏感信息。
- [ ] 快照可通过 `readBackExact` 校验（写入再读出完全一致）。

---

## 20. 里程碑

| 阶段 | 内容 | 产出 |
|---|---|---|
| M0 | 契约冻结 | 本文档、JSON schema、fixtures |
| M1 | 注入器 MVP | 能 attach + dlopen 一个空 .so |
| M2 | 采集脚本 MVP | 只读 player + 1 个御魂 |
| M3 | 6 组采集 | 御魂、式神、道具、结界卡、寮、任务 |
| M4 | Rust 归一化 | normalizedSouls 等，快照落盘 |
| M5 | Python 引擎 | 属性映射、任务映射、SQLite |
| M6 | 前端 | 按钮、进度、错误、结果 |
| M7 | 硬化 | arm64、超时、取消、清理、日志 |
| M8 | 验收 | 集成测试、文档、安装包 |

---

## 21. 交付物清单

- [ ] `src-tauri/src/infrastructure/mumu.rs`
- [ ] `src-tauri/src/application/mumu_batch_read.rs`
- [ ] `src-tauri/src/application/importer/mumu_parse.rs`
- [ ] `installed/resources/mumu-snapshot/yys-mumu-injector`
- [ ] `installed/resources/mumu-snapshot/libyys-mumu-snapshot.so`
- [ ] `installed/resources/mumu-snapshot/libyys-mumu-snapshot-arm64.so`
- [ ] `engine/src/yinyangdai_engine/local_capture.py`
- [ ] `app/src/views/DataRead.vue`
- [ ] `app/src/localSync.ts`
- [ ] 数据库迁移脚本
- [ ] fixtures 与单测
- [ ] 本文档更新

---

## 22. 附录

### 22.1 真实样本摘要

来自本机 `%APPDATA%\com.yys.analysis`：

```
current-data-4a865461-....json   13,305,378 字节
current-analysis.sqlite3         269 MB
```

投影：

```
soul_count:         4353
shikigami_count:    1159
item_count:         18
realm_card_count:   1252
guild_member_count: 87
short_id:           305788
```

自检：

```
matchedSouls:      7073
sixStarSouls:      6363
enhancedSouls:     2577
shikigamiTotal:    6973
highestSubSpeed:   17.026663
activeRealmCards:  2
dailyTasks:        5
weeklyTasks:       4
readBackExact:     true
```

### 22.2 常用 adb 命令

```bash
adb devices -l
adb -s emulator-5554 shell getprop ro.product.cpu.abi
adb -s emulator-5554 shell pm list packages | grep -i onmyoji
adb -s emulator-5554 shell pidof com.netease.onmyoji
adb -s emulator-5554 shell su -c id
adb -s emulator-5554 push yys-mumu-injector /data/local/tmp/
adb -s emulator-5554 shell su -c "/data/local/tmp/yys-mumu-injector --pid <pid> --library /data/local/tmp/libsnapshot.so --result /data/local/tmp/result.json --async-result"
adb -s emulator-5554 shell cat /data/user/<uid>/<pkg>/cache/yys-mumu-snapshot-result.json
adb -s emulator-5554 pull /data/local/tmp/result.json .
```

### 22.3 调试检查清单

- [ ] MuMu 已开 ADB。
- [ ] MuMu 已开 Root。
- [ ] 游戏已登录，进入主界面。
- [ ] `adb devices` 能看到设备。
- [ ] `su -c id` 返回 uid=0。
- [ ] `pidof` 能找到包名。
- [ ] `.so` 架构与游戏一致。
- [ ] `/data/local/tmp` 有写权限。
- [ ] 结果文件路径是绝对路径。
- [ ] 没有把 `.so` 放到 `/vendor`。

### 22.4 关键常量

```text
format:              mumu-snapshot-v1
adapter:             mumu-adapter-v1
raw capture:         mumu-raw-capture-v1
compact:             mumu-compact-v1
default timeout:     30_000 ms
overall timeout:     45_000 ms
max snapshot size:   128 MB
script sha256:       13756e136bd8c9cb52ca411d34b8964316c074a9e9b197100c2f9d1051039a12
```

### 22.5 与旧版「本机快照」的关系

旧版 `DataRead.vue` 的「本机快照」只做：

```
读取 %APPDATA%\com.yys.analysis\current-data-*.json
  → POST /characters/local-captures/read
```

它不负责注入。新版「开始读取」要先完成第 5 节的 1～18 步，生成 `current-data-*.json`，再复用旧版的导入 API。

因此实现时可以分两层：

1. **采集层**：MuMu 直读 → 生成 `current-data-*.json`。
2. **导入层**：沿用现有 `local_capture.py` + `/characters/local-captures/read`。

这样风险最低，也能复用已有测试。

---

## 23. 最小可行实现（MVP）建议

如果时间有限，按这个顺序做：

1. **只做 x86_64 + 官方服 + 御魂**。
2. 注入器先支持同步模式，不搞异步。
3. 采集脚本只读 `player` + `hero_equips`。
4. Rust 只生成 `normalizedSouls`。
5. Python 只写 `souls` 组。
6. 前端只显示「御魂 N 条」。
7. 跑通后再加式神、道具、结界卡、寮、任务。
8. 最后补 arm64、渠道服、后台批量、取消。

MVP 验收：

```
点击开始读取 → 30 秒内返回 → 御魂数量 > 0 → 游戏不崩 → 临时文件清理
```

---

**文档结束。**
