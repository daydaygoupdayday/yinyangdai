<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { engineRequest } from "../api";

type Pool = { id: string; mode: string; basis: string; members: Server[]; sourceServerId?: string };
type Server = { serverId: number | string; serverName: string; complete?: boolean; filled?: number; pool?: Pool };
type Period = { id: string; issue: number; title: string; heroName: string; startsAt?: string; current?: boolean; archivedAt?: number; serverCount?: number };
type Catalog = { period: Period; servers: Server[]; complete?: boolean };
type Scroll = { number: number; title: string; paintingId?: number; progress: number; top20Score?: number; top100Score?: number; completionTime?: { display?: string; finishedAtBeijing?: string }; capturedAt?: number; archived?: boolean; recorder?: { name?: string; serverName?: string } };
type ServerDetail = { scrolls: Scroll[]; periodId: string; serverId: string };

const catalog = ref<Catalog | null>(null);
const currentPeriod = ref<Period | null>(null);
const periods = ref<Period[]>([]);
const periodId = ref("");
const serverId = ref("");
const detail = ref<ServerDetail | null>(null);
const search = ref("");
const favorites = ref<string[]>([]);
const busy = ref(false);
const error = ref("");

const servers = computed(() => (catalog.value?.servers || []).filter((server) =>
  !search.value.trim() || server.serverName.toLowerCase().includes(search.value.trim().toLowerCase())));
const selected = computed(() => (catalog.value?.servers || []).find((server) => String(server.serverId) === serverId.value) || null);
const favoriteServers = computed(() => (catalog.value?.servers || []).filter((server) => favorites.value.includes(String(server.serverId))));
const periodOptions = computed(() => {
  const options: Period[] = [];
  const seen = new Set<string>();
  if (currentPeriod.value) {
    options.push(currentPeriod.value);
    seen.add(currentPeriod.value.id);
  }
  for (const period of periods.value) {
    if (!seen.has(period.id)) {
      options.push(period);
      seen.add(period.id);
    }
  }
  return options;
});

function serverKey(server: Server) {
  return String(server.serverId);
}
function filledText(server: Server) {
  if (server.filled != null) return `${server.filled} / 6`;
  return server.complete ? "已完成" : "进行中";
}
function progressText(value: number) {
  return `${Math.max(0, Math.min(100, Number(value) || 0)).toFixed(1)}%`;
}
function favorite(server: Server) {
  const id = serverKey(server);
  favorites.value = favorites.value.includes(id) ? favorites.value.filter((item) => item !== id) : [...favorites.value, id];
  void engineRequest("POST", "/tools/state", { key: "scroll_favorites", value: { servers: favorites.value } });
}
async function loadPeriod(id = "") {
  busy.value = true;
  error.value = "";
  detail.value = null;
  try {
    const target = id || currentPeriod.value?.id || "";
    const archived = Boolean(target && target !== currentPeriod.value?.id
      && periods.value.some((period) => period.id === target && !period.current));
    catalog.value = archived
      ? await engineRequest<Catalog>("GET", `/pinganzhi/scrolls/history/${encodeURIComponent(target)}/catalog`)
      : await engineRequest<Catalog>("GET", "/pinganzhi/scrolls/catalog");
    if (catalog.value.period?.current) currentPeriod.value = catalog.value.period;
    periodId.value = catalog.value.period?.id || target || "";
    if (!catalog.value.servers.some((server) => serverKey(server) === serverId.value)) {
      const favorite = favoriteServers.value[0];
      serverId.value = favorite ? serverKey(favorite) : (catalog.value.servers[0] ? serverKey(catalog.value.servers[0]) : "");
    }
    if (serverId.value) await loadServer();
  } catch (err) {
    error.value = String((err as Error)?.message || err);
  } finally {
    busy.value = false;
  }
}
async function loadServer() {
  if (!serverId.value || !catalog.value) return;
  busy.value = true;
  error.value = "";
  try {
    const query = new URLSearchParams();
    query.set("period", catalog.value.period?.id || periodId.value);
    detail.value = await engineRequest<ServerDetail>("GET", `/pinganzhi/scrolls/servers/${encodeURIComponent(serverId.value)}?${query}`);
  } catch (err) {
    detail.value = null;
    error.value = String((err as Error)?.message || err);
  } finally {
    busy.value = false;
  }
}
function chooseServer(server: Server) {
  const next = serverKey(server);
  if (next === serverId.value) {
    detail.value = null;
    void loadServer();
    return;
  }
  serverId.value = next;
  detail.value = null;
}
function choosePeriod(id: string) {
  if (!id || id === periodId.value) return;
  void loadPeriod(id);
}
function timeText(value?: string | number) {
  if (!value) return "—";
  const date = typeof value === "number" ? new Date(value * 1000) : new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString("zh-CN", { hour12: false });
}
async function init() {
  busy.value = true;
  try {
    const [tools, history] = await Promise.all([
      engineRequest<{ scroll_favorites?: { servers?: string[] } }>("GET", "/tools"),
      engineRequest<{ periods: Period[] }>("GET", "/pinganzhi/scrolls/history"),
    ]);
    favorites.value = tools.scroll_favorites?.servers || [];
    periods.value = history.periods || [];
    busy.value = false;
    await loadPeriod();
  } catch (err) {
    error.value = String((err as Error)?.message || err);
    busy.value = false;
  }
}
watch(serverId, () => { if (serverId.value && catalog.value) void loadServer(); });
onMounted(init);
</script>

<template>
  <section>
    <header class="page-head">
      <div>
        <h2 class="page-title">追忆绘卷进度</h2>
        <p class="page-sub">各区服绘卷进度、第 20 / 100 名分数；只读查看，收藏保存在本机。</p>
      </div>
      <button class="btn" :disabled="busy" @click="loadPeriod(periodId)">刷新</button>
    </header>

    <p v-if="error" class="banner warn">{{ error }}</p>

    <div class="card" style="margin-bottom:14px">
      <div style="display:flex; gap:12px; align-items:center; flex-wrap:wrap">
        <label style="min-width:240px">
          <span class="page-sub">绘卷期数</span>
          <select class="input" style="width:100%" :value="periodId" @change="choosePeriod(($event.target as HTMLSelectElement).value)">
            <option v-for="period in periodOptions" :key="period.id" :value="period.id">{{ period.title }} · {{ period.heroName }}{{ period.current ? "（当前）" : "" }}</option>
          </select>
        </label>
        <div v-if="catalog" class="stat-grid" style="flex:1; min-width:320px">
          <div class="stat"><span class="value">{{ catalog.servers.length }}</span><span class="hint">区服</span></div>
          <div class="stat"><span class="value">{{ catalog.servers.filter((s) => s.complete).length }}</span><span class="hint">已完成</span></div>
          <div class="stat"><span class="value">{{ favorites.length }}</span><span class="hint">收藏区服</span></div>
        </div>
      </div>
      <p v-if="catalog" class="page-sub" style="margin-bottom:0">开始时间：{{ timeText(catalog.period.startsAt) }} · 数据来自公开绘卷接口。</p>
    </div>

    <div class="grid-2" style="--g:14px; align-items:start">
      <div class="card" style="max-height:calc(100vh - 290px); overflow:auto">
        <h3 style="margin-top:0">区服</h3>
        <input v-model="search" class="input" style="width:100%; margin-bottom:10px" placeholder="搜索区服名称" />
        <div v-if="favoriteServers.length" style="margin-bottom:10px">
          <span class="page-sub">收藏</span>
          <div style="display:flex; gap:6px; flex-wrap:wrap; margin-top:4px">
            <button v-for="server in favoriteServers" :key="'fav-' + server.serverId" class="tag ok" style="cursor:pointer" @click="chooseServer(server)">{{ server.serverName }}</button>
          </div>
        </div>
        <p v-if="!servers.length" class="empty">没有匹配的区服</p>
        <div v-else style="display:flex; flex-direction:column; gap:6px">
          <button v-for="server in servers" :key="server.serverId" class="btn" style="justify-content:space-between; width:100%" :class="{ primary: String(server.serverId) === serverId }" @click="chooseServer(server)">
            <span>{{ server.serverName }} <span v-if="server.pool" class="tag gray" style="margin-left:4px">共享</span></span>
            <span>{{ filledText(server) }}</span>
          </button>
        </div>
      </div>

      <div class="card">
        <div class="page-head" style="margin-bottom:8px">
          <div>
            <h3 style="margin:0">{{ selected?.serverName || "选择区服" }}</h3>
            <p class="page-sub">{{ selected?.complete ? "本期绘卷已完成" : "本期绘卷进行中" }}<span v-if="selected?.pool"> · 与 {{ selected.pool.members.length }} 个区服共享进度</span></p>
          </div>
          <button v-if="selected" class="btn" @click="favorite(selected)">{{ favorites.includes(serverKey(selected)) ? "取消收藏" : "收藏区服" }}</button>
        </div>
        <p v-if="busy" class="empty">正在读取绘卷详情…</p>
        <p v-else-if="!detail" class="empty">从左侧选择区服查看绘卷进度</p>
        <div v-else-if="!detail.scrolls.length" class="empty">该区服暂无绘卷记录</div>
        <div v-else class="grid-2" style="--g:10px">
          <div v-for="scroll in detail.scrolls" :key="scroll.number" class="card" style="background:var(--soft)">
            <div style="display:flex; justify-content:space-between; align-items:center">
              <b>{{ scroll.number }} · {{ scroll.title }}</b>
              <span class="tag" :class="scroll.progress >= 100 ? 'ok' : 'warn'">{{ progressText(scroll.progress) }}</span>
            </div>
            <div class="progress" style="margin:8px 0"><div class="bar" :style="{ width: progressText(scroll.progress) }"></div></div>
            <div class="kv"><span>第 20 名</span><b>{{ scroll.top20Score?.toLocaleString("zh-CN") || "—" }}</b></div>
            <div class="kv"><span>第 100 名</span><b>{{ scroll.top100Score?.toLocaleString("zh-CN") || "—" }}</b></div>
            <div class="kv"><span>完成时间</span><b>{{ scroll.completionTime?.display || timeText(scroll.completionTime?.finishedAtBeijing) }}</b></div>
            <p v-if="scroll.recorder?.name" class="page-sub" style="margin:6px 0 0">记录者：{{ scroll.recorder.name }}</p>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>
