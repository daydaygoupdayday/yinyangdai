<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { openUrl } from "@tauri-apps/plugin-opener";
import { writeText } from "@tauri-apps/plugin-clipboard-manager";
import CharacterPicker from "../components/CharacterPicker.vue";
import Icon from "../components/Icon.vue";
import { engineRequest, inTauri } from "../api";
import { current, fmt } from "../store";
import { automaticReadMessage } from "../localSync";
import type { Assets, BarrierCard, GuildSummary, TaskItem } from "../types";

const emit = defineEmits<{ navigate: [key: string] }>();
const assets = ref<Assets | null>(null);
const cards = ref<BarrierCard[]>([]);
const daily = ref<TaskItem[]>([]);
const weekly = ref<TaskItem[]>([]);
const guild = ref<GuildSummary | null>(null);
const busy = ref(false);
const downloadNotice = ref("");
const copiedDownload = ref("");
const emulatorDownloads = [
  { name: "MuMu 模拟器", supported: "6.8.x（Android 15）", tested: "6.8.21.0，arm64", label: "MuMu 官方下载页", url: "https://mumu.163.com/download/", version: "6.8.23" },
  { name: "雷电模拟器", supported: "9.x（Android 9）", tested: "9.5.39.0，x86_64", label: "雷电 9 官方下载", url: "https://lddl01.ldmnq.com/download/leidian9/ldinst_9.5.50.exe", version: "9.5.50" },
];

async function openDownload(url: string) {
  downloadNotice.value = "";
  try {
    if (inTauri) {
      await openUrl(url);
    } else if (!window.open(url, "_blank", "noopener,noreferrer")) {
      downloadNotice.value = "如果新页面未打开，请复制链接后在浏览器中粘贴访问。";
      return;
    }
    downloadNotice.value = "已请求浏览器打开下载链接。";
  } catch {
    downloadNotice.value = "无法打开默认浏览器，请复制链接后在浏览器中粘贴访问。";
  }
}

async function copyDownload(url: string) {
  copiedDownload.value = "";
  try {
    if (inTauri) await writeText(url);
    else await navigator.clipboard.writeText(url);
    copiedDownload.value = url;
    downloadNotice.value = "下载链接已复制，可粘贴到浏览器地址栏打开。";
  } catch {
    downloadNotice.value = `复制失败，请手动复制链接：${url}`;
  }
}
const today = new Intl.DateTimeFormat("zh-CN", { dateStyle: "full", timeZone: "Asia/Shanghai" }).format();
const snapshotDate = computed(() => current.value?.source_captured_at
  ? new Date(current.value.source_captured_at) : null);
const snapshotTime = computed(() => snapshotDate.value?.toLocaleString("zh-CN", {
  timeZone: "Asia/Shanghai", hour12: false,
}) ?? "");
const snapshotNotice = computed(() => {
  if (snapshotDate.value && Date.now() - snapshotDate.value.getTime() >= 86_400_000) {
    return "快照已超过 24 小时，任务和结界卡状态可能已过期。";
  }
  const updated = current.value?.source_domains;
  return updated && ["tasks_daily", "tasks_weekly", "barrier_cards"].some((key) => !updated.includes(key))
    ? "最近一次读取未涵盖全部任务和结界卡状态。" : "";
});
const taskProgress = computed(() => [
  { label: "每日任务", rows: daily.value },
  { label: "每周任务", rows: weekly.value },
].map(({ label, rows }) => ({ label, total: rows.length, done: rows.filter((row) => row.done).length })));
const supportedStats = computed(() => [
  { label: "斗技分", value: assets.value?.arena_score },
  { label: "皮肤", value: assets.value?.skin },
  { label: "魂玉", value: assets.value?.soul_jade },
  { label: "樱饼", value: assets.value?.sakura_cake },
  { label: "御札", value: assets.value?.ofuda },
  { label: "逆鳞", value: assets.value?.reverse_scale },
  { label: "勋章", value: assets.value?.medal },
  { label: "功勋", value: assets.value?.merit },
].filter(({ value }) => value != null));
const resources = computed(() => [
  { title: "御魂", icon: "mask", value: fmt(current.value?.soul_count) },
  { title: "式神", icon: "users", value: fmt(current.value?.shikigami_count) },
  { title: "金币", icon: "gem", value: assets.value?.gold_label ?? fmt(assets.value?.gold) },
  { title: "勾玉", icon: "ticket", value: fmt(assets.value?.magatama) },
  { title: "体力", icon: "zap", value: fmt(assets.value?.stamina) },
  { title: "蓝票", icon: "card", value: fmt(assets.value?.blue_ticket) },
]);

async function load() {
  busy.value = true;
  try {
    const [core, barriers, dailyTasks, weeklyTasks, guildSummary] = await Promise.all([
      engineRequest<Assets>("GET", "/assets/core"),
      engineRequest<{ items: BarrierCard[] }>("GET", "/assets/barrier-cards"),
      engineRequest<{ items: TaskItem[] }>("GET", "/tasks/daily"),
      engineRequest<{ items: TaskItem[] }>("GET", "/tasks/weekly"),
      engineRequest<GuildSummary | null>("GET", "/guild/summary"),
    ]);
    assets.value = core;
    cards.value = barriers.items;
    daily.value = dailyTasks.items;
    weekly.value = weeklyTasks.items;
    guild.value = guildSummary;
  } finally {
    busy.value = false;
  }
}

function expiryLabel(expire: string) {
  if (!expire) return "到期时间未录入";
  const date = /^\d{2}-\d{2}-\d{2}$/.test(expire) ? `20${expire}` : expire;
  const end = Date.parse(/^\d{4}-\d{2}-\d{2}$/.test(date) ? `${date}T23:59:59+08:00` : date);
  if (!Number.isFinite(end)) return expire;
  const hours = (end - Date.now()) / 3_600_000;
  return hours <= 0 ? `${expire} · 已到期` : hours <= 24 ? `${expire} · 即将到期` : expire;
}

onMounted(load);
</script>

<template>
  <section class="workbench">
    <header class="page-head overview-head">
      <div><h2 class="page-title">账号总览</h2><p class="page-sub">{{ today }}</p></div>
      <div class="overview-actions">
        <CharacterPicker :show-time="false" />
        <button type="button" class="btn primary" :disabled="busy" @click="load">
          <Icon name="refresh" :size="15" /> {{ busy ? "刷新中…" : "刷新本地数据" }}
        </button>
      </div>
    </header>

    <section class="card supported-emulators" aria-labelledby="supported-emulators-title">
      <div class="panel-heading">
        <h3 id="supported-emulators-title">模拟器支持版本</h3>
        <span class="page-sub">官方下载版本查询日期：2026-12-19</span>
      </div>
      <div class="supported-emulators-scroll">
        <table class="supported-emulators-table">
          <thead>
            <tr>
              <th scope="col">模拟器</th>
              <th scope="col">当前支持版本</th>
              <th scope="col">当前实测环境</th>
              <th scope="col">官方下载链接</th>
              <th scope="col">官方下载版本</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="download in emulatorDownloads" :key="download.url">
              <th scope="row">{{ download.name }}</th>
              <td>{{ download.supported }}</td>
              <td>{{ download.tested }}</td>
              <td>
                <div class="download-actions">
                  <a :href="download.url" target="_blank" rel="noreferrer" title="使用默认浏览器打开" @click.prevent="openDownload(download.url)">{{ download.label }}</a>
                  <button type="button" class="btn" :aria-label="`复制${download.name}官方下载链接`" @click="copyDownload(download.url)">{{ copiedDownload === download.url ? "已复制" : "复制链接" }}</button>
                </div>
              </td>
              <td>{{ download.version }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="downloadNotice" class="download-notice" role="status">{{ downloadNotice }}</p>
    </section>

    <div v-if="snapshotNotice" class="snapshot-notice">
      <span>{{ snapshotNotice }}</span>
      <button type="button" class="btn" @click="emit('navigate', 'dataread')">读取新快照</button>
    </div>

    <div class="overview-grid">
      <div class="overview-column">
        <section class="card profile-card" aria-label="角色概况">
          <div class="profile-heading">
            <div class="avatar profile-avatar" aria-hidden="true">{{ current?.avatar_char || "—" }}</div>
            <div class="profile-name">
              <h3>{{ current?.name || "尚无角色" }}</h3>
              <p v-if="current?.server || current?.demo" class="page-sub">
                {{ current.server }} {{ current.demo ? "· 演示数据" : "" }}
              </p>
            </div>
            <button type="button" class="btn" @click="emit('navigate', current ? 'archive' : 'dataread')">
              {{ current ? "查看角色档案" : "导入角色" }}
            </button>
          </div>
          <dl class="inventory-totals">
            <div v-for="item in resources.slice(0, 2)" :key="item.title">
              <dt><Icon :name="item.icon" :size="16" /> {{ item.title }}</dt><dd>{{ item.value }}</dd>
            </div>
          </dl>
          <dl class="workbench-stats">
            <div v-for="item in resources.slice(2)" :key="item.title">
              <dt><Icon :name="item.icon" :size="14" /> {{ item.title }}</dt><dd>{{ item.value }}</dd>
            </div>
            <div v-for="item in supportedStats" :key="item.label">
              <dt>{{ item.label }}</dt><dd>{{ fmt(item.value) }}</dd>
            </div>
          </dl>
          <footer v-if="snapshotTime || automaticReadMessage" class="profile-footer">
            <span v-if="snapshotTime">快照采集时间 {{ snapshotTime }}</span>
            <span v-if="automaticReadMessage" role="status">{{ automaticReadMessage }}</span>
          </footer>
        </section>

        <section class="card">
          <div class="panel-heading">
            <h3><Icon name="clipboard" :size="18" /> 任务进度</h3>
            <button type="button" class="btn" @click="emit('navigate', 'tasks')">打开任务清单</button>
          </div>
          <div v-for="row in taskProgress" :key="row.label" class="task-progress">
            <div class="kv"><span>{{ row.label }}</span><b>{{ row.total ? `${row.done} / ${row.total}` : "暂无数据" }}</b></div>
            <progress v-if="row.total" :aria-label="row.label" :value="row.done" :max="row.total"></progress>
          </div>
        </section>
      </div>

      <div class="overview-column">
        <section class="card">
          <div class="panel-heading">
            <h3><Icon name="card" :size="18" /> 结界卡</h3>
            <button type="button" class="btn" @click="emit('navigate', 'assets')">查看游戏资产</button>
          </div>
          <div v-if="!cards.length" class="empty barrier-empty">暂无结界卡数据</div>
          <div v-for="card in cards" :key="card.id" class="barrier-row">
            <div>
              <b>{{ card.name }}</b>
              <p class="page-sub">{{ expiryLabel(card.expire) }}</p>
            </div>
            <span v-if="card.hosted" class="tag">{{ card.hosted }}</span>
          </div>
        </section>

        <section v-if="guild" class="card">
          <div class="panel-heading">
            <h3><Icon name="building" :size="18" /> {{ guild.name }}</h3>
            <button type="button" class="btn" @click="emit('navigate', 'guild')">查看寮管理</button>
          </div>
          <p class="guild-overview">寮等级 {{ fmt(guild.level) }} · 活跃 {{ fmt(guild.members_active) }} / {{ fmt(guild.members_total) }}</p>
          <h4>本周寮勋</h4>
          <ol v-if="guild.leaders.length" class="guild-leaders">
            <li v-for="(member, index) in guild.leaders" :key="index">
              <span>{{ member.name }}</span><b>{{ fmt(member.contribution) }}</b>
            </li>
          </ol>
          <p v-else class="page-sub">快照未包含成员寮勋。</p>
        </section>
      </div>
    </div>
  </section>
</template>

<style scoped>
.overview-head { align-items: center; min-height: 68px; }
.overview-head .page-title { font-size: 32px; color: var(--accent-deep); }
.overview-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
.supported-emulators { margin-bottom: 14px; }
.supported-emulators .panel-heading { align-items: baseline; }
.supported-emulators .panel-heading .page-sub { margin: 0; }
.supported-emulators-scroll { overflow-x: auto; }
.supported-emulators-table { width: 100%; border-collapse: collapse; font-size: 13px; text-align: left; }
.supported-emulators-table th, .supported-emulators-table td {
  padding: 9px 10px; border-bottom: 1px solid var(--line); vertical-align: top; white-space: nowrap;
}
.supported-emulators-table thead th { color: var(--ink-3); font-weight: 650; }
.supported-emulators-table tbody th { font-weight: 650; }
.supported-emulators-table tbody tr:last-child th, .supported-emulators-table tbody tr:last-child td { border-bottom: 0; }
.supported-emulators-table a { color: var(--accent-deep); text-decoration: underline; text-underline-offset: 2px; }
.download-actions { display: flex; align-items: center; gap: 8px; }
.download-actions .btn { min-height: 28px; padding: 3px 8px; font-size: 12px; }
.download-notice { margin: 8px 0 0; color: var(--ink-2); font-size: 12px; overflow-wrap: anywhere; user-select: text; }
.overview-grid { display: grid; grid-template-columns: minmax(0, 1.42fr) minmax(0, 1fr); gap: 14px; }
.overview-column { min-width: 0; }
.overview-column .card:last-child { margin-bottom: 0; }

.profile-card {
  border-top: 2px solid #86ad9c;
  background: linear-gradient(115deg, #f1f6f0 0%, #fff 46%, #fff);
}
.profile-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 15px; }
.profile-avatar {
  width: 47px; height: 47px; border-radius: 11px;
  outline: 1px solid #b7d1c4; outline-offset: 3px; font-size: 22px;
}
.profile-name { flex: 1; min-width: 105px; }
.profile-name h3 { margin: 0; font-size: 20px; overflow-wrap: anywhere; }
.profile-name .page-sub { margin-top: 2px; }
.inventory-totals { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.inventory-totals div {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 4px 8px;
  padding: 9px 11px; border: 1px solid #dce8df; border-radius: 8px; background: #edf4ee;
}
.inventory-totals dt, .workbench-stats dt { display: flex; align-items: center; gap: 5px; }
.inventory-totals dt { color: var(--accent-deep); font-weight: 650; }
.inventory-totals dd { font-size: 24px; font-weight: 750; line-height: 1.3; font-variant-numeric: tabular-nums; }

.snapshot-notice {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px;
  margin: 0 0 14px; padding: 7px 11px;
  border: 1px solid #eadebd; border-radius: 9px;
  background: #fbf5e5; color: #6c521d; font-size: 13px;
}

.workbench-stats {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 14px; margin-top: 10px;
}

.workbench-stats div {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}

.workbench-stats dt { color: var(--ink-2); }
.workbench-stats dd { font-weight: 600; font-variant-numeric: tabular-nums; }
.profile-footer {
  display: flex; justify-content: space-between; flex-wrap: wrap; gap: 3px 10px;
  margin-top: 12px; color: var(--ink-3); font-size: 11.5px;
}
.panel-heading { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 7px; margin-bottom: 9px; }
.panel-heading h3 { display: flex; align-items: center; gap: 7px; margin: 0; min-width: 0; overflow-wrap: anywhere; }
.panel-heading h3 svg { color: var(--accent); flex: none; }
.panel-heading .btn { min-height: 30px; padding: 4px 8px; font-size: 12px; }
.task-progress progress { display: block; width: 100%; height: 8px; accent-color: var(--accent); }
.task-progress + .task-progress { margin-top: 6px; }
.barrier-empty { border: 1px solid var(--line); border-radius: 8px; background: var(--surface); }
.barrier-row {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  border-bottom: 1px solid var(--line); padding: 7px 0;
}
.guild-overview { margin-bottom: 8px; color: var(--ink-3); font-size: 12px; }
.guild-overview + h4 { color: var(--ink-2); font-size: 13px; }
.guild-leaders { margin: 6px 0 0 22px; }
.guild-leaders li { border-bottom: 1px solid var(--line); padding: 5px 0; }
.guild-leaders li:last-child, .barrier-row:last-child { border-bottom: 0; }
.guild-leaders b { float: right; font-variant-numeric: tabular-nums; }

@media (max-width: 850px) {
  .overview-grid { grid-template-columns: minmax(0, 1fr); }
}
</style>
