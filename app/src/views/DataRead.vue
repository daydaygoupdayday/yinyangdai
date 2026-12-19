<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { engineRequest, inTauri } from "../api";
import Icon from "../components/Icon.vue";
import { state } from "../store";
import { applyCharacterRead, automaticReadMessage, captureGroups as groups, followLocalCaptures,
  importLocalCapture, localReadBusy, localSources, scanLocalCaptures, waitingForLocalCapture as waiting,
  cancelMumuRead, listMumuSnapshotSources, mumuEmulators, mumuGroups, openCaptureDirectory, readMumuSnapshots,
  readMumuDirect, type LocalCapture, type LocalReadResult as ReadResult, type MumuEmulator, type MumuReadError,
  type MumuReadProgress, type MumuFileResult, type MumuGroup, type MumuSnapshotSources } from "../localSync";

// 藏宝阁导入已注释禁用
// const sources = ["本地 JSON", "桌面版导出", "模拟器导出", "藏宝阁导出"] as const;
const sources = ["本地 JSON", "桌面版导出", "模拟器导出"] as const;
const source = ref<(typeof sources)[number]>(sources[0]);
// 藏宝阁模式已注释禁用：mode 不再包含 "cbg"
const mode = ref<"local" | "mumu" | "file">("local");
const captures = computed(() => localSources.value?.items ?? []);
const localId = ref("");
const sourceAvailable = computed(() => localSources.value?.available ?? null);
const scanning = ref(false);
const notice = ref("");
const missing = ref<string[]>([]);
const resultTime = ref("");
let waitGeneration = 0;
const selected = ref([...groups]);
const file = ref<File | null>(null);
const pending = ref(false);
const error = ref("");
const imported = ref<ReadResult["imported"]>([]);
const mumuSources = ref<MumuSnapshotSources>();
const mumuSource = ref("");
const mumuBatch = ref(false);
const mumuBatchSources = ref<string[]>([]);
const mumuSelected = ref<MumuGroup[]>([...mumuGroups]);
const mumuEmulator = ref<MumuEmulator>("auto");
const mumuReports = ref<MumuFileResult[]>([]);
const mumuIndex = ref(0);
const mumuTotal = ref(0);
const mumuScanning = ref(false);
const mumuTaskId = ref("");
const mumuProgress = ref<MumuReadProgress>();
const mumuErrorDetails = ref("");
const mumuCancelling = ref(false);
const canCancelMumu = computed(() => !mumuCancelling.value && (
  mumuIndex.value + 1 < mumuTotal.value || ["parsing", "writing"].includes(mumuProgress.value?.stage ?? "")
));
const hasMumuSource = computed(() => mumuBatch.value ? mumuBatchSources.value.length > 0 : !!mumuSource.value);
const mumuBusy = computed(() => pending.value || mumuScanning.value || localReadBusy.value || !state.engine.ready);
const capture = computed(() => localId.value ? captures.value.find((row) => row.id === localId.value) : captures.value[0]);
const canImport = computed(() => file.value && selected.value.length > 0 && !pending.value);
// 藏宝阁导入已注释禁用
/*
const cbgUrl = ref("");
const cbgCookie = ref("");
const cbgPreview = ref<{ name: string; server: string; level: number; price: unknown; server_id: string;
  ordersn: string; soul_count: number; hero_count: number; source: string }>();
const cbgSelected = ref([...groups]);
const cbgNotice = ref("");
const cbgBusy = computed(() => pending.value || !state.engine.ready);
*/
const example = {
  format_version: 1,
  snapshots: [{
    character: { id: "my-character", name: "我的角色", server: "我的区服" },
    assets: { gold: 12000, magatama: 100, stamina: 60 },
    souls: [{ id: "s1", set: "破势", slot: 2, level: 15, star: 6,
      main_attr: "速度", main_value: 57, sub_attrs: [["暴击", 5, "%"]], score: 30 }],
    tasks_daily: [{ no: "01", title: "每日签到", done: false }],
  }],
};

function showTime(value: string) {
  return new Date(value).toLocaleString("zh-CN", { timeZone: "Asia/Shanghai", hour12: false });
}

function clearResult() {
  error.value = "";
  notice.value = "";
  imported.value = [];
  missing.value = [];
  resultTime.value = "";
  mumuErrorDetails.value = "";
  mumuReports.value = [];
}

function showMumuError(reason: unknown) {
  if (typeof reason === "object" && reason && "code" in reason && "message" in reason) {
    const failure = reason as MumuReadError;
    if (failure.code === "CANCELLED") notice.value = failure.message;
    else error.value = failure.message;
    mumuErrorDetails.value = [`${failure.stage} · ${failure.code}`, failure.detail].filter(Boolean).join(" · ");
    return;
  }
  error.value = reason instanceof Error ? reason.message : String(reason);
}

async function refreshMumuSources() {
  if (!inTauri || mumuScanning.value) return;
  mumuScanning.value = true;
  try {
    const result = await listMumuSnapshotSources();
    mumuSources.value = result;
    if (result.items.length < 2) mumuBatch.value = false;
    mumuBatchSources.value = mumuBatchSources.value.filter((name) => result.items.some((item) => item.name === name));
    if (!result.items.some((item) => item.name === mumuSource.value)) {
      mumuSource.value = result.items[0]?.name ?? "";
    }
  } catch (reason) {
    if (mode.value === "mumu") showMumuError(reason);
  } finally {
    mumuScanning.value = false;
  }
}

function selectMode(next: typeof mode.value) {
  mode.value = next;
  clearResult();
  if (next === "mumu") void refreshMumuSources();
}

async function startMumuRead(groupsToRead: MumuGroup[] = [...mumuSelected.value]) {
  if (!inTauri || !hasMumuSource.value || !groupsToRead.length || mumuBusy.value) return;
  const files = mumuBatch.value ? [...(mumuSources.value?.items ?? [])].reverse()
    .filter((item) => mumuBatchSources.value.includes(item.name)).map((item) => item.name) : [mumuSource.value];
  mumuTotal.value = files.length;
  mumuIndex.value = 0;
  pending.value = true;
  clearResult();
  let unlisten: (() => void) | undefined;
  try {
    const { listen } = await import("@tauri-apps/api/event");
    unlisten = await listen<MumuReadProgress>("mumu-read-progress", ({ payload }) => {
      if (payload.taskId === mumuTaskId.value) mumuProgress.value = payload;
    });
    const results = await readMumuSnapshots(files, groupsToRead, () => mumuCancelling.value, (taskId, index) => {
      mumuTaskId.value = taskId;
      mumuIndex.value = index;
      mumuProgress.value = undefined;
    });
    if (!results) return;
    if (mumuBatch.value) {
      mumuReports.value = results;
      const successes = results.filter((entry) => "result" in entry).length;
      notice.value = `${mumuCancelling.value ? '已停止批量读取' : '批量读取完成'}，${successes} / ${files.length} 个文件读取成功。`;
    } else if (results[0]) {
      const entry = results[0];
      if ("error" in entry) {
        showMumuError(entry.error);
      } else {
        displayResult(entry.result);
        if (!entry.result.unchanged) {
          const details = [entry.result.counts.souls && `御魂 ${entry.result.counts.souls.toLocaleString('zh-CN')} 条`,
            entry.result.counts.heroes && `式神 ${entry.result.counts.heroes.toLocaleString('zh-CN')} 个`,
            entry.result.counts.hunlings && `契灵 ${entry.result.counts.hunlings.toLocaleString('zh-CN')} 个`].filter(Boolean);
          notice.value = details.length ? `读取完成，${details.join('，')}。` : "读取完成。";
        }
      }
    }
  } catch (reason) {
    showMumuError(reason);
  } finally {
    unlisten?.();
    mumuTaskId.value = "";
    mumuProgress.value = undefined;
    mumuCancelling.value = false;
    pending.value = false;
  }
}

async function startDirectMumuRead(groupsToRead: MumuGroup[] = [...mumuSelected.value]) {
  if (!inTauri || !groupsToRead.length || mumuBusy.value) return;
  const taskId = crypto.randomUUID();
  mumuTaskId.value = taskId;
  mumuTotal.value = 1;
  mumuIndex.value = 0;
  pending.value = true;
  clearResult();
  let unlisten: (() => void) | undefined;
  try {
    const { listen } = await import("@tauri-apps/api/event");
    unlisten = await listen<MumuReadProgress>("mumu-read-progress", ({ payload }) => {
      if (payload.taskId === taskId) mumuProgress.value = payload;
    });
    const result = await readMumuDirect(taskId, groupsToRead, mumuEmulator.value);
    displayResult(result);
    await applyCharacterRead(result);
    if (!result.unchanged) notice.value = "已从模拟器读取最新数据。";
  } catch (reason) {
    showMumuError(reason);
  } finally {
    unlisten?.();
    mumuTaskId.value = "";
    mumuProgress.value = undefined;
    mumuCancelling.value = false;
    pending.value = false;
  }
}

async function requestMumuCancel() {
  if (!canCancelMumu.value) return;
  mumuCancelling.value = true;
  const cancellingBatch = mumuIndex.value + 1 < mumuTotal.value;
  if (!mumuTaskId.value) return;
  try {
    const cancelled = await cancelMumuRead(mumuTaskId.value);
    if (!cancelled && !cancellingBatch) mumuCancelling.value = false;
  } catch (reason) {
    if (!cancellingBatch) mumuCancelling.value = false;
    showMumuError(reason);
  }
}

function mumuFailure(reason: unknown) {
  if (typeof reason === "object" && reason && "message" in reason) {
    const failure = reason as MumuReadError;
    return failure.detail || failure.message;
  }
  return String(reason);
}

async function openSources() {
  try {
    await openCaptureDirectory();
  } catch (reason) {
    error.value = mumuFailure(reason);
  }
}

async function refreshSources() {
  scanning.value = true;
  error.value = "";
  try {
    await scanLocalCaptures();
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  } finally {
    scanning.value = false;
  }
}

function displayResult(result: ReadResult) {
  imported.value = result.unchanged ? [] : result.imported;
  resultTime.value = result.captured_at ?? "";
  missing.value = result.missing_groups ?? [];
  if (result.unchanged && result.captured_at) {
    notice.value = `该角色没有新的所选数据，采集时间仍为 ${showTime(result.captured_at)}。`;
  }
}

async function readCapture(dataGroups: string[], knownCapture?: LocalCapture) {
  if (pending.value || localReadBusy.value || !dataGroups.length) return;
  pending.value = true;
  waiting.value = true;
  clearResult();
  try {
    if (!knownCapture) await scanLocalCaptures();
    const item = knownCapture ?? capture.value;
    if (!item) {
      notice.value = "当前没有可读取的角色快照。";
      return;
    }
    const result = await importLocalCapture(item, dataGroups);
    if (result) displayResult(result);
  } catch (reason) {
    error.value = mumuFailure(reason);
  } finally {
    waiting.value = false;
    pending.value = false;
  }
}

function stopWaiting() {
  ++waitGeneration;
  waiting.value = false;
}

async function waitForCapture() {
  if (waiting.value || pending.value || localReadBusy.value || scanning.value || !selected.value.length) return;
  const targetId = localId.value;
  const initial = new Map(captures.value.map((row) => [row.id, Date.parse(row.captured_at)]));
  const dataGroups = [...selected.value];
  const generation = ++waitGeneration;
  const deadline = Date.now() + 120_000;
  clearResult();
  waiting.value = true;
  try {
    while (generation === waitGeneration && Date.now() < deadline) {
      const rows = await scanLocalCaptures();
      if (generation !== waitGeneration) return;
      const next = rows.find((row) => (!targetId || row.id === targetId) &&
        Date.parse(row.captured_at) > (initial.get(row.id) ?? -Infinity));
      if (next) {
        waiting.value = false;
        await readCapture(dataGroups, next);
        return;
      }
      await new Promise<void>((resolve) => setTimeout(resolve, 2500));
    }
    if (generation === waitGeneration) notice.value = "两分钟内未找到新快照，当前档案保持原采集时间。";
  } catch (reason) {
    if (generation === waitGeneration) error.value = reason instanceof Error ? reason.message : String(reason);
  } finally {
    if (generation === waitGeneration) waiting.value = false;
  }
}

onMounted(refreshSources);
onUnmounted(() => {
  stopWaiting();
  mumuCancelling.value = true;
  if (mumuTaskId.value) void cancelMumuRead(mumuTaskId.value).catch(() => {});
});

function chooseFile(event: Event) {
  file.value = (event.target as HTMLInputElement).files?.[0] ?? null;
  clearResult();
}

async function importFile() {
  if (!file.value || !canImport.value) return;
  pending.value = true;
  clearResult();
  try {
    const raw = (await file.value.text()).replace(/^\uFEFF/, "");
    let data: unknown;
    try {
      data = JSON.parse(raw);
    } catch {
      throw new Error("无法解析 JSON，请检查文件编码与内容。");
    }
    const result = await engineRequest<ReadResult>("POST", "/characters/snapshots/import", {
      data, source: source.value, groups: selected.value,
    });
    await applyCharacterRead(result);
    displayResult(result);
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  } finally {
    pending.value = false;
  }
}

// 藏宝阁导入已注释禁用
/*
async function precheckCbg() {
  if (!cbgUrl.value.trim() || cbgBusy.value) return;
  pending.value = true;
  clearResult();
  cbgPreview.value = undefined;
  cbgNotice.value = "";
  try {
    const result = await engineRequest<{ ok: boolean; preview: typeof cbgPreview.value; notice?: string }>(
      "POST", "/cbg/precheck", { url: cbgUrl.value.trim(), cookie: cbgCookie.value.trim() },
    );
    cbgPreview.value = result.preview;
    cbgNotice.value = result.notice ?? "预检成功，确认后才会写入数据。";
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  } finally {
    pending.value = false;
  }
}

async function importCbg() {
  if (!cbgUrl.value.trim() || !cbgPreview.value || !cbgSelected.value.length || cbgBusy.value) return;
  pending.value = true;
  clearResult();
  cbgNotice.value = "";
  try {
    const result = await engineRequest<ReadResult>("POST", "/cbg/import", {
      url: cbgUrl.value.trim(), cookie: cbgCookie.value.trim(), groups: cbgSelected.value,
    });
    await applyCharacterRead(result);
    displayResult(result);
    notice.value = "藏宝阁角色已导入，原档案数据不会被失败请求覆盖。";
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  } finally {
    pending.value = false;
  }
}
*/

function download(name: string, data: unknown) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function exportFile(schema = false, all = false) {
  pending.value = true;
  error.value = "";
  try {
    const path = schema ? "/characters/import-schema" : "/characters/snapshots/export" +
      (all ? "" : `?char_id=${encodeURIComponent(state.currentId)}`);
    const data = await engineRequest("GET", path);
    download(schema ? "yinyangdai-schema.json" : "yinyangdai-backup.json", data);
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  } finally {
    pending.value = false;
  }
}
</script>

<template>
  <section>
    <header class="page-head">
      <div>
        <h2 class="page-title">数据读取</h2>
        <p class="page-sub">读取本机已生成的角色快照，按角色和数据组更新档案。</p>
      </div>
    </header>
    <div class="pill-tabs read-tabs">
      <button type="button" class="pill" :class="{ active: mode === 'local' }" :disabled="pending || waiting" @click="selectMode('local')">本机快照</button>
      <button type="button" class="pill" :class="{ active: mode === 'mumu' }" :disabled="pending || waiting" @click="selectMode('mumu')">模拟器</button>
      <!-- 藏宝阁导入已注释禁用 -->
      <!-- <button type="button" class="pill" :class="{ active: mode === 'cbg' }" :disabled="pending || waiting" @click="selectMode('cbg')">藏宝阁链接</button> -->
      <button type="button" class="pill" :class="{ active: mode === 'file' }" :disabled="pending || waiting" @click="selectMode('file')">手动导入</button>
    </div>
    <div class="read-grid">
      <form v-if="mode === 'mumu'" class="card import-form" @submit.prevent="startMumuRead()">
        <div class="local-heading">
          <h3>MuMu / 雷电模拟器</h3>
          <button v-if="inTauri" type="button" class="btn" :disabled="pending || mumuScanning" @click="refreshMumuSources">刷新快照</button>
        </div>
        <p v-if="!inTauri" class="page-sub">请在阴阳代桌面版通过 ADB 读取 MuMu 或雷电模拟器。</p>
        <template v-else>
          <label for="mumu-emulator">模拟器</label>
          <select id="mumu-emulator" v-model="mumuEmulator" class="input" :disabled="pending" @change="clearResult">
            <option v-for="item in mumuEmulators" :key="item.value" :value="item.value">{{ item.label }}</option>
          </select>
          <p class="page-sub">自动检测会查找正在运行的实例；MuMu 与雷电模拟器都需要在设置中开启 Root。</p>
          <template v-if="mumuSources?.items.length">
            <label v-if="mumuSources.items.length > 1" class="import-check"><input type="checkbox" v-model="mumuBatch" :disabled="pending" @change="clearResult" /> 批量读取</label>
            <fieldset v-if="mumuBatch" :disabled="pending">
              <legend>选择快照</legend>
              <label v-for="item in mumuSources.items" :key="item.name" class="import-check">
                <input type="checkbox" v-model="mumuBatchSources" :value="item.name" @change="clearResult" /> {{ item.name }}
              </label>
            </fieldset>
            <template v-else>
              <label for="mumu-source">选择已导出的快照</label>
              <select id="mumu-source" v-model="mumuSource" class="input" :disabled="pending" @change="clearResult">
                <option v-for="item in mumuSources.items" :key="item.name" :value="item.name">
                  {{ item.name }} · {{ showTime(new Date(item.modifiedMs).toISOString()) }}
                </option>
              </select>
            </template>
          </template>
          <p v-else class="page-sub">{{ mumuScanning ? '正在查找本机快照…' : '点击“开始直读”会通过 ADB 从正在运行的模拟器读取当前登录游戏的最新数据；下方快照目录仅用于导入已导出的 current-data-*.json。' }}</p>
          <div v-if="mumuSources" class="source-directory page-sub">{{ mumuSources.directory }}</div>
          <button type="button" class="btn" @click="openSources">打开快照目录</button>
          <fieldset :disabled="pending">
            <legend>读取范围</legend>
            <label v-for="(group, index) in mumuGroups" :key="group" class="import-check">
              <input type="checkbox" v-model="mumuSelected" :value="group" @change="clearResult" /> {{ groups[index] }}
            </label>
          </fieldset>
          <div class="local-actions">
            <button type="button" class="btn primary" :disabled="mumuBusy || !mumuSelected.length" @click="startDirectMumuRead()">开始直读</button>
            <button v-if="hasMumuSource" type="button" class="btn" :disabled="mumuBusy || !mumuSelected.length" @click="startMumuRead()">导入已导出快照</button>
            <button type="button" class="btn" :disabled="mumuBusy || !mumuSelected.length" @click="startDirectMumuRead(['taskRecords'])">仅读取任务记录</button>
            <button v-if="pending" type="button" class="btn" :disabled="!canCancelMumu" @click="requestMumuCancel">{{ mumuCancelling ? '正在取消…' : '取消' }}</button>
          </div>
          <div v-if="pending" class="import-form" role="status">
            <span>{{ mumuTotal > 1 ? `${mumuIndex + 1} / ${mumuTotal} · ` : '' }}{{ mumuProgress?.message ?? '正在启动读取…' }}</span>
            <progress :value="mumuIndex * 100 + (mumuProgress?.percent ?? 0)" :max="100 * mumuTotal" aria-label="读取进度" />
          </div>
        </template>
      </form>
      <!-- 藏宝阁导入已注释禁用
      <form v-else-if="mode === 'cbg'" class="card import-form" @submit.prevent="importCbg">
        <h3>从藏宝阁链接导入</h3>
        <p class="page-sub">粘贴藏宝阁角色详情链接，先预检角色与御魂数量，再确认导入。预检和导入失败都不会覆盖本地已有档案。</p>
        <label for="cbg-url">角色详情链接</label>
        <input id="cbg-url" v-model="cbgUrl" class="input" type="url" :disabled="cbgBusy"
          placeholder="https://yys.cbg.163.com/cgi/mweb/equip/..." @input="cbgPreview = undefined; cbgNotice = ''" />
        <label for="cbg-cookie">登录 Cookie（可选）</label>
        <textarea id="cbg-cookie" v-model="cbgCookie" class="input" rows="2" :disabled="cbgBusy"
          placeholder="藏宝阁提示“请先登录再查看”时，登录网页后复制 Cookie 粘贴到这里" />
        <div class="local-actions">
          <button type="button" class="btn" :disabled="cbgBusy || !cbgUrl.trim()" @click="precheckCbg">
            {{ pending ? "预检中…" : "预检链接" }}
          </button>
        </div>
        <div v-if="cbgPreview" class="capture-metadata">
          <div class="kv"><span>角色</span><b>{{ cbgPreview.name }}</b></div>
          <div class="kv"><span>区服</span><b>{{ cbgPreview.server }}</b></div>
          <div class="kv"><span>等级</span><b>{{ cbgPreview.level || "未提供" }}</b></div>
          <div class="kv"><span>御魂 / 式神</span><b>{{ cbgPreview.soul_count }} / {{ cbgPreview.hero_count }}</b></div>
          <div v-if="cbgPreview.price" class="kv"><span>价格</span><b>{{ cbgPreview.price }}</b></div>
        </div>
        <p v-if="cbgNotice" class="page-sub" role="status">{{ cbgNotice }}</p>
        <fieldset :disabled="cbgBusy">
          <legend>读取范围</legend>
          <label v-for="group in groups" :key="group" class="import-check">
            <input type="checkbox" v-model="cbgSelected" :value="group" /> {{ group }}
          </label>
        </fieldset>
        <button class="btn primary" :disabled="cbgBusy || !cbgPreview || !cbgSelected.length">
          {{ pending ? "导入中…" : "确认导入藏宝阁角色" }}
        </button>
      </form>
      -->
      <form v-else class="card import-form" @submit.prevent="mode === 'file' ? importFile() : readCapture(selected)">
        <template v-if="mode === 'local'">
          <div class="local-heading">
            <h3>读取最新快照</h3>
            <button type="button" class="btn" :disabled="pending || waiting || scanning" @click="refreshSources">{{ scanning ? '查找中…' : '刷新来源' }}</button>
          </div>
          <label v-if="captures.length" for="local-capture">选择角色</label>
          <select v-if="captures.length" id="local-capture" v-model="localId" class="input" :disabled="pending || waiting" @change="clearResult">
            <option value="">自动选择最新角色</option>
            <option v-if="localId && !capture" :value="localId">所选角色暂无快照</option>
            <option v-for="item in captures" :key="item.id" :value="item.id">{{ item.name }} · {{ item.server || '区服未记录' }}</option>
          </select>
          <label class="import-check"><input type="checkbox" v-model="followLocalCaptures" /> 自动读取并显示最新角色快照</label>
          <p v-if="automaticReadMessage" class="page-sub" role="status">{{ automaticReadMessage }}</p>
          <div v-if="capture" class="capture-metadata">
            <div class="kv"><span>采集时间</span><b>{{ showTime(capture.captured_at) }}</b></div>
            <div class="kv"><span>快照来源</span><b>{{ capture.origin === 'mumu' ? 'MuMu 模拟器' : '本机采集端' }}</b></div>
            <div v-if="capture.soul_count !== null" class="kv"><span>御魂明细</span><b>{{ capture.soul_count.toLocaleString('zh-CN') }}</b></div>
            <p v-if="capture.completeness !== 'complete'" class="page-sub">这个快照只包含部分数据。</p>
          </div>
          <p v-else class="page-sub">{{ scanning ? '正在查找本机快照…' : sourceAvailable === false ? '未找到本机快照目录。' : '快照目录里暂时没有兼容的文件。' }}</p>
          <div v-if="localSources?.directory" class="source-directory page-sub">{{ localSources.directory }}</div>
          <button v-if="inTauri" type="button" class="btn" @click="openSources">打开快照目录</button>
        </template>
        <template v-else>
          <h3>从文件导入</h3>
          <p class="page-sub">可导入阴阳代备份、角色 JSON 和已保存的本机快照。</p>
          <label for="import-source">文件来源</label>
          <select id="import-source" class="input" v-model="source" :disabled="pending">
            <option v-for="item in sources" :key="item">{{ item }}</option>
          </select>
          <label for="snapshot-file">快照文件</label>
          <input id="snapshot-file" class="input" type="file" accept=".json,application/json" :disabled="pending" @change="chooseFile" />
        </template>
        <fieldset :disabled="pending || waiting">
          <legend>读取范围</legend>
          <label v-for="group in groups" :key="group" class="import-check">
            <input type="checkbox" v-model="selected" :value="group" /> {{ group }}
          </label>
        </fieldset>
        <template v-if="mode === 'local'">
          <p class="page-sub">将新账号导出的 current-data-*.json 保存到此目录。列表显示的是快照采集时间。</p>
          <div class="local-actions">
            <button class="btn primary" :disabled="!selected.length || pending || waiting || scanning || localReadBusy">{{ pending ? '读取中…' : '读取并更新角色' }}</button>
            <button type="button" class="btn" :disabled="pending || waiting || scanning || localReadBusy" @click="readCapture(['任务记录'])">仅读取任务记录</button>
            <button type="button" class="btn" :disabled="pending || waiting || scanning || localReadBusy || !selected.length" @click="waitForCapture">等待新快照</button>
            <button v-if="waiting && !pending" type="button" class="btn" @click="stopWaiting">停止等待</button>
          </div>
          <p v-if="waiting && !pending" class="page-sub" role="status">{{ localId ? '正在等待所选角色的新快照' : '正在等待任一角色的新快照' }}，最多两分钟。</p>
        </template>
        <button v-else class="btn primary" :disabled="!canImport"><Icon name="upload" :size="16" /> {{ pending ? "处理中…" : "导入文件" }}</button>
      </form>
      <div class="card import-form backup-panel">
        <h3>备份与文件格式</h3>
        <button type="button" class="btn" :disabled="pending || waiting || !state.currentId" @click="exportFile()"><Icon name="archive" :size="16" /> 导出当前角色</button>
        <button type="button" class="btn" :disabled="pending || waiting || !state.characters.length" @click="exportFile(false, true)"><Icon name="database" :size="16" /> 备份全部角色</button>
        <button type="button" class="btn" @click="download('yinyangdai-example.json', example)"><Icon name="clipboard" :size="16" /> 下载示例文件</button>
        <button type="button" class="btn" :disabled="pending" @click="exportFile(true)"><Icon name="book-open" :size="16" /> 下载字段定义</button>
      </div>
    </div>
    <p v-if="error" class="banner warn" role="alert">{{ error }}</p>
    <p v-if="notice" class="banner warn" role="status">{{ notice }}</p>
    <p v-if="missing.length" class="page-sub" role="status">快照缺少的数据组 {{ missing.join('、') }}</p>
    <details v-if="mumuErrorDetails" class="page-sub"><summary>查看详情</summary>{{ mumuErrorDetails }}</details>
    <div v-if="mumuReports.length" class="card" aria-label="批量读取结果">
      <div v-for="report in mumuReports" :key="report.source" class="kv">
        <span>{{ report.source }}</span>
        <span v-if="'error' in report">{{ mumuFailure(report.error) }}</span>
        <span v-else>
          {{ report.result.unchanged ? '数据无变化' : '已保存' }}
          {{ report.result.missing_groups?.length ? ` · 缺少 ${report.result.missing_groups.join('、')}` : '' }}
        </span>
      </div>
    </div>
    <div v-if="imported.length" class="card" role="status">
      <h3>已保存 {{ imported.length }} 个角色</h3>
      <p v-if="resultTime" class="page-sub">采集时间 {{ showTime(resultTime) }}</p>
      <div v-for="item in imported" :key="item.id" class="kv">
        <span>{{ item.name }}</span><span>{{ mode === 'mumu' ? '所选数据已保存' : `${item.domains.length} 类数据已保存` }}</span>
      </div>
    </div>
  </section>
</template>

<style scoped>
.read-tabs { margin-bottom: 14px; }
.read-grid { display: grid; grid-template-columns: minmax(0, 2.15fr) minmax(190px, 1fr); gap: 14px; align-items: start; }
.import-form { display: flex; flex-direction: column; align-items: stretch; gap: 9px; }
.import-form h3, .import-form .page-sub { margin: 0; }
.import-form label, .import-form legend { color: var(--ink-2); }
.import-form fieldset { border: 1px solid var(--line); border-radius: 8px; display: flex; flex-wrap: wrap; gap: 9px 13px; padding: 9px 11px; }
.import-form legend { padding-inline: 3px; font-size: 12px; }
.import-check { display: inline-flex; align-items: center; gap: 6px; }
.local-heading, .local-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.local-heading { justify-content: space-between; }
.source-directory { overflow-wrap: anywhere; font-size: 12px; }
.capture-metadata { padding: 1px 11px; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); }
.capture-metadata .kv, .capture-metadata .page-sub { font-size: 12.5px; }
.capture-metadata .page-sub { padding-bottom: 6px; }
.import-form > .btn { align-self: flex-start; }
.backup-panel > .btn { align-self: stretch; }
.backup-panel .btn { justify-content: flex-start; }
.backup-panel .btn svg { color: var(--accent); }
progress { width: 100%; }

@media (max-width: 820px) { .read-grid { grid-template-columns: minmax(0, 1fr); } }
</style>
