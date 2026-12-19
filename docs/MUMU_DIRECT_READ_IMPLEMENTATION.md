# 阴阳代「模拟器直读」实现记录（MuMu / 雷电）

> 状态：MuMu 已在真实模拟器 + 正式服账号上验证（2026-12-12）；雷电模拟器已完成真实注入链路验证（2026-12-15），当前测试实例未登录游戏，因此尚未取得真实角色数据。
>
> 对应功能：数据读取 → 模拟器 → **开始直读** / **仅读取任务记录**
>
> 当前支持版本（实测）：**MuMu 模拟器 6.8.x（当前实测 6.8.21.0，Android 15，arm64）** 与 **雷电模拟器 9.x（当前实测 9.5.39.0，Android 9，x86_64）**。仅支持 64 位 ABI（x86_64 / arm64），需开启 Root 并保持游戏已登录。
>
> 官方下载版本（2026-12-19 查询）：**MuMu 模拟器 6.8.23**（[官方下载页](https://mumu.163.com/download/)，下载按钮为在线安装引导程序）与 **雷电模拟器 9 的 9.5.50**（[官方雷电 9 下载](https://lddl01.ldmnq.com/download/leidian9/ldinst_9.5.50.exe)）。雷电模拟器官网首页当前默认提供雷电 14（14.1.0.3），不在当前支持的 9.x 范围。
>
> 相关文档：[实现规格](MUMU_DIRECT_READ_SPEC.md)（实现前的设计文档，部分假设已被实际实现修正）

---

## 1. 结论

「开始读取」现在每次都会通过 ADB 临时 root，直接向 MuMu 中正在运行的阴阳师进程注入只读插件，实时采集当前登录角色的数据。它不再依赖 `current-data-*.json`：

- 不需要用户先导出快照；
- 不修改游戏内存、不修改游戏文件，不重放或伪造网络包；
- 采集借助游戏自带的 Python VM 只读导出数据；
- 结果经 Rust 转换后走现有 Python 导入接口入库。

已导出快照的导入仍然保留，但降级为条件按钮「导入已导出快照」。「仅读取任务记录」同样走直读。

---

## 2. 实际链路

```
DataRead.vue「开始直读」（选择自动 / MuMu / 雷电）
  → localSync.readMumuDirect(taskId, groups, emulator)
  → Tauri command start_mumu_direct_read
  → direct.rs:
      找 adb → 列出设备 → adb root → 动态查找游戏包与 PID
      → MuMu：push 注入器 + x86_64/arm64 .so 到 /data/local/tmp
        雷电：把读取库放进游戏 nativeLibraryDir（/data/app/<pkg>/lib/<abi>）
      → chmod → 删除旧 cache 结果
      → 执行 yys-mumu-injector --pid <PID> --library <remote .so> --result <cache result>
      → 等待并 pull 结果
  → raw.rs: 17 段原始数组 → mumu-snapshot-v1
  → parse.rs: 校验、归一化、写 staged 文件 current-data-yinyangdai-mumu-*.json
  → Python 引擎 POST /characters/local-captures/mumu/read
  → SQLite mumu-snapshots.sqlite3 保存快照、数据组、御魂明细、角色档案
  → UI 显示「已从模拟器读取最新数据。」
```

阶段顺序：`preparing` → `rooting` → `injecting` → `waiting` → `pulling` → `parsing` → `importing` → `cleaning` → `done`。阶段日志写入 `%LOCALAPPDATA%\com.yinyangdai.clone\mumu-logs\YYYY-MM-DD.log`。

---

## 3. 关键文件

| 位置 | 作用 |
|---|---|
| `app/src/views/DataRead.vue` | 模拟器页；模拟器选择（自动 / MuMu / 雷电）、主按钮「开始直读」、条件按钮「导入已导出快照」、直读按钮「仅读取任务记录」、读取范围复选框、进度与结果提示 |
| `app/src/localSync.ts` | `readMumuDirect(taskId, groups, emulator)`，调用 `start_mumu_direct_read` |
| `app/src-tauri/src/mumu.rs` | 任务生命周期、进度事件、超时、日志；`start_mumu_direct_read` 校验 `emulator` 参数、`import_staged`、`budget_ms` 上限 |
| `app/src-tauri/src/mumu/direct.rs` | 查找 adb、按模拟器筛选设备、root、动态查找游戏包、MuMu 临时目录 / 雷电 nativeLibraryDir 两种读取库放置方式、执行注入器、等待/pull 结果、临时文件清理 |
| `app/src-tauri/src/mumu/parse/raw.rs` | 17 段原始数组 → `mumu-snapshot-v1`；御魂/式神/货币/寮字段映射 |
| `app/src-tauri/src/mumu/parse.rs` | 快照校验、归一化、staged 文件与 SHA-256 |
| `app/src-tauri/resources/mumu-snapshot/` | 阴阳代自有的注入器 `yys-mumu-injector`、`libyys-mumu-snapshot.so`、`libyys-mumu-snapshot-arm64.so`；通过 `include_bytes!` 编入 Rust 二进制，不依赖旧版 `installed/` |
| `engine/src/yinyangdai_engine/mumu_capture.py` | `/characters/local-captures/mumu/read` 路由、快照落库 |
| `engine/src/yinyangdai_engine/local_capture.py` | `convert_capture`：文档转换、数据组完整性判断 |
| `engine/src/yinyangdai_engine/snapshots.py` | 快照与寮等数据模型（含 `active_rank >= 0` 约束） |

---

## 4. ADB 与注入细节

### 4.1 查找 adb

按以下顺序：

1. 环境变量 `YINYANGDAI_ADB` 指向的 `adb.exe`；
2. MuMu：`D:\install\MuMuPlayer\nx_main\adb.exe`、`C:\Program Files\Netease\MuMuPlayer-12.0\...` 等常见路径；
3. 雷电：`C:\leidian\LDPlayer9\adb.exe`、`D:\leidian\LDPlayer9\adb.exe`、`C:\Program Files\LDPlayer\LDPlayer9\adb.exe` 等常见路径；
4. `PATH` 中的 `adb`。

选择「自动检测」时，会优先使用能列出已连接设备的 adb。找不到时提示设置 `YINYANGDAI_ADB` 或启动对应模拟器。

### 4.2 选择设备与 root

- 页面可明确选择 MuMu、雷电或自动检测。
- 自动检测会遍历 `adb devices` 中的设备，依次尝试 root 和查找游戏进程，选中真正运行游戏的实例；雷电通常为 `emulator-5554`，MuMu 通常为 `127.0.0.1:*`。
- 对选中设备执行 `adb root`，并等待设备重连，再用 `id` 确认输出包含 `uid=0`。
- 若输出 `cannot run as root` / `production builds`，提示在对应模拟器中开启 Root。

### 4.3 查找游戏

先执行 `pm list packages`，动态收集名称包含 `onmyoji` 的包，再用 `pidof` 逐个查找进程；失败后回退到 `ps -A`。内置候选包名包括：

1. `com.netease.onmyoji`
2. `com.netease.onmyoji.mumumnqmacos_cps`
3. `com.netease.onmyoji.wyzymnqsd_cps`（雷电渠道包）

找不到时提示先打开游戏并登录。

### 4.4 推送与执行

- 注入器始终推到 `/data/local/tmp/`，文件名带随机 token。
- 读取库按 ABI 选择：x86_64 用 `libyys-mumu-snapshot.so`，arm64 用 `libyys-mumu-snapshot-arm64.so`。
- **MuMu**：读取库也放在 `/data/local/tmp/`：

  ```
  /data/local/tmp/libyys-mumu-snapshot-<token>.so
  ```

- **雷电模拟器**：Android 9 的 linker namespace 只允许从应用 `nativeLibraryDir` 加载库，放在 `/data/local/tmp` 或应用 cache 会报 `dlopen` 失败。因此先 `pm path <包名>` 得到 APK 路径，推导：

  ```
  /data/app/<包名>-<hash>/lib/<abi>/libyys-snapshot-<token>.so
  ```

  推入并 `chmod 755` 后再注入。MuMu 若遇到同样的 linker 拒绝，也会自动改用该目录重试一次。
- 执行命令：

  ```
  <injector> --pid <PID> --library <remote .so> --result /data/user/0/<包名>/cache/yys-mumu-snapshot-result.json
  ```

- **不要只用注入器 stdout 判断成功**。实际会出现 `{"ok":false,...}` 但结果已经正常写出的情况；唯一成功依据是游戏 cache 下的结果文件存在且非空。
- 结果 JSON 是错误对象（如 `{"error":"Player data not available."}`）时，会提示「游戏尚未登录或角色数据未就绪」，不会当作格式错误或导入成功。
- 等待结果文件最多 40 秒（每 500ms 轮询一次 `ls -l`）；整个直读任务总超时 90 秒（`DIRECT_TIMEOUT`）。
- 结果文件实际路径：`/data/user/0/<包名>/cache/yys-mumu-snapshot-result.json`，调试文件同目录的 `yys-mumu-snapshot-debug.json`。

### 4.5 清理

`Guard` 在结束时（成功或失败）删除：

- 远端注入器、读取库（含雷电 nativeLibraryDir 中的临时库）、cache 结果与调试文件；
- 本地临时目录 `%TEMP%\yys-mumu-direct-<token>`。

注意：`adb root` 状态不会自动还原，会保持到模拟器重启或手动执行 `adb unroot`。

---

## 5. 原始数据格式（17 段数组）

注入器输出的是一个长度至少 17 的 JSON 数组。这是与旧规格最大的差异：**旧规格假设注入器直接输出 `mumu-snapshot-v1` 对象，实际输出是游戏的原始数组**，因此新增了 `raw.rs` 做适配。

| 段 | 内容 | 用途 |
|---|---|---|
| 0 | 玩家 `[shortId, serverId, name, level, serverName, meta]` | 角色标识、昵称、等级、区服 |
| 1 | 21 项货币数组（顺序见下） | 不得把前五项误当成金币、勾玉、体力、魂玉、蓝票 |
| 2 | 式神数组 | 式神与契灵 |
| 3 | 御魂数组 | 御魂明细 |
| 4 | 御魂方案 | `equipPresets` |
| 5 | 碎片 | `heroBookShards` |
| 6 | 结界卡数组 | 结界卡 |
| 7 | 背包 | 当前未映射 |
| 8 | 寮 | 寮信息 |
| 9 | 式神仓库 `[总数, [类型键, 数量], ...]` | `heroesBagCount`、`heroesBagEntries` |
| 10 | 空 | — |
| 11 | 剧情进度 | 当前未映射 |
| 12 | 任务记录对象 | 每日/每周任务等 |
| 13 | 契灵对象 | `hunlings` |
| 14 | 收藏 | `collections` |
| 15 | 元数据 | `capturedAt` |
| 16 | 阵容预设 | `lineupPresets` |

### 5.1 御魂行

货币数组的真实顺序：`coin, jade, action_point, auto_point, honor, medal, contrib, totem_pass, s_jade, skin_token, realm_raid_pass, broken_amulet, mystery_amulet, ar_amulet, ofuda, gold_ofuda, scale, reverse_scale, demon_soul, foolery_pass, sp_skin_token`。
其中 `s_jade` 是魂玉，`skin_token` 是皮肤券。外观数量只统计 `ownership == "owned"`，不是资源目录总条目数。式神总量为实例数加仓库存量，仓库汇总不能伪装成有完整属性的实例。

`row` 为数组，映射关系：

- `id = row[0]`
- `setId = row[1]`
- `quality = row[2]`（1–6）
- `slot = row[3] + 1`（游戏内 0–5 → 1–6）
- `level = row[5]`（0–15）
- `locked = row[7]`
- `equipped = row[8]`
- 副属性 `row[9]`：每项 `[属性索引, 数值, 强化次数]`，最多 5 条
- 主属性 `row[10]`：`[属性索引, 数值]`

属性索引：

| 索引 | 属性 |
|---|---|
| 0 | `hp_flat` |
| 1 | `defense_flat` |
| 2 | `attack_flat` |
| 3 | `hp_rate` |
| 4 | `attack_rate` |
| 5 | `defense_rate` |
| 6 | `speed` |
| 7 | `crit_rate` |
| 8 | `crit_damage` |
| 9 | `effect_hit` |
| 10 | `effect_resist` |

未知索引输出 `attr_<n>`，不中断导入。

### 5.2 寮（第 8 段）

布局：

```
[id, leaderId, shortId, activeRank, pvpRank, activeMemberCount,
 funds, guildBadge, createTime, level, pvpScore, members, serverId, guildObject]
```

- 名字取 `guildObject.name`（同时写入顶层 `name` 供归一化使用）。
- 等级 `level`、资金 `funds`、活跃人数 `activeMemberCount`、创建时间 `createTime`、徽章 `guildBadge`、PVP 积分 `pvpScore`、成员 `members`、创建者 `creatorId` 均映射。
- `guildObject` 完整保存在 `extra`，包含 `guild_lv`、`funds`、`construction`、`member_count`、`active_rank_pos` 等原始字段。
- **负排名**：`activeRank` / `pvpRank` 为 `-1` 表示未上榜，直接输出会让引擎的 `Count`（`>= 0`）校验失败并返回 422。转换时负数映射为 `null`。

---

## 6. 转换后的 `mumu-snapshot-v1`

`raw.rs` 输出对象包含：

- `format`、`source`、`capturedAt`、`player`、`scope`
- `hero_equips`（御魂）、`equipPresets`、`lineupPresets`
- `heroes`、`heroBookShards`、`hunlings`
- `currency`、`collections`
- `realmCards`、`taskRecords`
- 选中寮且第 8 段可解析时才写入 `guild` 并把 `scope.guild` 置为 `true`

如果寮数据缺失，`scope.guild` 保持 `false`，快照标记为 `partial` 并提示缺项，而不是伪造空寮。

---

## 7. 导入与落库

Rust 把转换后的文档写入读取目录：

```
current-data-yinyangdai-mumu-<snapshotId>.json
```

然后调用 Python 引擎：

```
POST /characters/local-captures/mumu/read
X-Engine-Token: <引擎 token>

{
  "snapshot_id": "...",
  "file_sha256": "...",
  "budget_ms": 30000,
  "task_id": "...",
  "groups": ["souls", "heroes", "items", "realmCards", "guild", "taskRecords"]
}
```

关键约束：

- 接口允许的 `budget_ms` 上限是 **30,000ms**。直读任务本身总预算 90 秒，不能原样传入，必须 `min(30s)`。
- `groups` 使用上述英文 key；UI 中文标签对应关系为：御魂、式神与契灵、道具与外观、结界卡、寮信息、任务记录。
- 成功后数据写入 `%LOCALAPPDATA%\com.yinyangdai.clone\mumu-snapshots.sqlite3`：
  - `snapshot`：快照 ID、profile、completeness、scope、采集时间；
  - `snapshot_group`：各数据组 JSON；
  - `snapshot_soul`：御魂明细；
  - 角色档案由现有导入链路更新。
- 422 的 `detail` 可能不是字符串；Rust 侧对非字符串也做序列化，避免错误信息只剩空对象。

---

## 8. 本次实现修复的问题

1. **寮信息缺失**：原始第 8 段未映射，导致勾选寮信息仍报缺项。已在 `raw.rs` 实现完整映射。
2. **直读 422（budget_ms）**：90 秒预算超过接口 30,000ms 上限，改为 `min(30s)`。
3. **422 详情为空**：`detail` 为数组/对象时取不到文本，改为整体序列化显示。
4. **负排名 422**：寮未上榜时 `activeRank = -1`，不满足引擎 `>= 0` 校验，转换为 `null`。
5. **arm64 注入库命名**：arm64 `.so` 必须以 `<library>.arm64.so` 推送，否则游戏进程加载不到正确的库。
6. **注入器返回值误判**：不再依赖 stdout 的 `ok` 字段，以结果文件为准。
7. **主按钮语义**：「开始读取」改为直读；「导入已导出快照」仅在存在导出文件时显示。
8. **雷电渠道包名遗漏**：雷电安装包的包名是 `com.netease.onmyoji.wyzymnqsd_cps`，不在原固定列表中。现已先执行 `pm list packages` 动态查找包含 `onmyoji` 的包，并补充该包名。
9. **雷电 linker namespace 拒绝加载**：Android 9 只允许从应用 `nativeLibraryDir` 加载读取库，放在 `/data/local/tmp` 或 cache 会 `dlopen` 失败。雷电改为把库推入 `/data/app/<包名>-<hash>/lib/<abi>/`；MuMu 遇到同类拒绝时也会自动重试该路径。
10. **成功注入被误判为失败**：注入器可能返回 `{"ok":true,"stage":"dlopen"}`，旧逻辑只要看到 `stage=dlopen` 就判定失败。现仅在包含 `dlopen 失败` 或 `ok=false` 时判定为 linker 拒绝。
11. **32 位 ABI 误用 64 位库**：新增 ABI 检测，只有 `x86_64` / `arm64-v8a` 使用对应读取库，其他架构直接返回明确的“不支持”错误。
12. **模拟器识别与多设备**：新增自动检测 / MuMu / 雷电选择；自动模式会逐台尝试有游戏进程的设备，避免 MuMu 与雷电同时运行时选错实例。

---

## 9. 实机验证

### 9.1 MuMu（2026-12-12）

环境：

- 模拟器：MuMu，adb 设备 `emulator-5554`；
- 游戏包：`com.netease.onmyoji.mumumnqmacos_cps`（arm64）；
- 账号：`305788 / 肝肝肝到底 / 全平台正式服104`，等级 48；
- 勾选全部 6 组数据组。

结果：

| 项目 | 值 |
|---|---|
| 任务 ID | `78e3aeba-9eec-4f25-a139-e4cd28254f59` |
| 总耗时 | 约 8.9 秒，`stage=done` |
| 快照 ID | `0004cc9c-4fbe-4933-aad4-0f95e525757a` |
| completeness | `complete` |
| scope | `guild`、`heroes`、`items`、`realmCards`、`souls`、`taskRecords` 全为 `true` |
| 御魂 | 4,353 条 |
| 寮 | `家里有饭`，等级 2，活跃 11 人，资金 2,000,003 |
| UI | 提示「已从模拟器读取最新数据。」，无缺少寮信息警告 |

验证命令：

- `cargo test`：12 个测试全部通过；
- `npm run build`：通过；
- 真实 raw 六组导入演练：通过。

可选的实机/真实数据测试（未设置环境变量时自动跳过）：

- `YINYANGDAI_DIRECT_SMOKE=1`：直接执行一次 ADB 直读；
- `YINYANGDAI_RAW_SNAPSHOT=<raw.json>`：用真实 17 段数组验证转换；
- `YINYANGDAI_RAW_SNAPSHOT` + `YINYANGDAI_ENGINE_URL` + `YINYANGDAI_ENGINE_TOKEN`：验证真实导入；
- `YINYANGDAI_REAL_SNAPSHOT=<snapshot.json>`：用真实快照验证归一化。

### 9.2 雷电模拟器（2026-12-15）

环境：

- 模拟器：LDPlayer 9，安装目录 `C:\leidian\LDPlayer9`；
- 系统：Android 9，ABI `x86_64`，adb 设备 `emulator-5554`；
- 游戏包：`com.netease.onmyoji.wyzymnqsd_cps`，PID 2887；
- Root：`adb root` 成功，`uid=0(root)`。

注入结果：

| 项目 | 值 |
|---|---|
| 测试入口 | `YINYANGDAI_LDPLAYER_SMOKE=1 cargo test --lib ldplayer_capture_when_enabled -- --nocapture` |
| 阶段 | `preparing` → `rooting emulator-5554` → `injecting` → `waiting` → `pulling` |
| 结果 | `GAME_NOT_LOGGED_IN` |
| 原始返回 | `{"error":"Player data not available.","tb":"Traceback ..."}` |

结论：

- `nativeLibraryDir` 放置、注入器执行、`dlopen`、游戏内 Python 读取链路均已打通；
- 当前测试实例停在登录/启动界面，没有角色数据，因此**不能宣称已完成真实账号读取**；
- 在雷电实例中登录游戏后，用同一测试或页面「开始直读」即可继续验证落库。

---

## 10. 已知限制与排错

- **必须开启模拟器 Root**：MuMu 与雷电均需要，否则 `adb root` 失败并提示 `ROOT_REQUIRED`。
- **游戏必须已登录**。停在登录页或切号界面时，接口会返回 `GAME_NOT_LOGGED_IN`，不会导入空档案。
- **雷电需要 Android 9+ 且为 64 位 ABI**（当前实测 `x86_64`）；32 位实例会明确提示不支持。
- **游戏会短暂停顿**，属于注入读取的正常现象。
- **adb 断连**：先 `adb kill-server`，再 `adb start-server`，确认 `adb devices` 出现对应设备。
- **多开**：自动模式会逐台尝试有游戏进程的设备；仍无法确定时，请只保留要读取的实例，或设置 `YINYANGDAI_ADB`。
- **root 状态不会自动还原**：需要时手动 `adb unroot`，或重启模拟器。
- **账号切换**：直读总是读取当前登录角色的数据，不做账号选择。
- **当前支持版本**：MuMu 模拟器 6.8.x（当前实测 6.8.21.0，Android 15，arm64）与雷电模拟器 9.x（当前实测 9.5.39.0，Android 9，x86_64）。
- **官方下载版本（2026-12-19 查询）**：MuMu 模拟器官方下载页当前显示 6.8.23（[下载页](https://mumu.163.com/download/)）；雷电模拟器 9 官方下载链接当前为 9.5.50（[下载链接](https://lddl01.ldmnq.com/download/leidian9/ldinst_9.5.50.exe)）。雷电官网首页当前默认的 14.1.0.3 不在当前 9.x 支持范围。
- **支持范围**：MuMu 与雷电模拟器的 Android x86_64 / arm64 环境；32 位实例、其他模拟器与 iOS 不在当前实现范围。
- **雷电 `dlopen` 失败**：确认读取库被放入 `/data/app/<包名>-<hash>/lib/<abi>/`，而不是 `/data/local/tmp`；检查 `pm path` 是否成功、目录是否存在。
- **结果文件为空或超时**：先看 `mumu-logs` 的 `stage=` 行和注入器输出，再确认游戏是否登录、Root 是否生效、读取库是否与 ABI 匹配。
