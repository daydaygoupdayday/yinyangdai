<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { engineRequest } from "../api";

type Board = { id: string; label: string; kind?: string; categoryId?: string; source?: string; set?: string; boss?: string; slot?: number; unit?: string; capacity?: number; enabled?: boolean };
type Category = { id: string; label: string; position?: number; enabled?: boolean };
type Rules = { boards: Board[]; configurations?: Board[]; categories: Category[]; capacity?: number; version?: string };
type Server = { id: string; name: string };
type Row = { name: string; rank: number; score: number; server: string; achievedAt?: number | string; capturedAt?: number | string };
type BoardPage = { rows: Row[]; scope: string; boardId: string; hasMore: boolean; serverId: string };

const rules = ref<Rules | null>(null);
const servers = ref<Server[]>([]);
const category = ref("");
const kind = ref("");
const boardId = ref("");
const serverId = ref("");
const rows = ref<Row[]>([]);
const hasMore = ref(false);
const scope = ref("");
const offset = ref(0);
const busy = ref(false);
const error = ref("");
let boardRequest = 0;

const kindLabels: Record<string, string> = { panel: "面板", speed: "一速", slot: "号位", resource: "资源" };
const allBoards = computed(() => {
  const configured = rules.value?.configurations?.length ? rules.value.configurations : rules.value?.boards || [];
  return configured.filter((board) => board.enabled !== false);
});
const categoryBoards = computed(() => allBoards.value.filter((board) => {
  if (!category.value) return true;
  if (category.value === "soul") return ["panel", "speed", "slot"].includes(board.kind || "");
  return board.categoryId === category.value || board.source === "item" || board.kind === category.value;
}));
const kinds = computed(() => category.value === "soul"
  ? Array.from(new Set(categoryBoards.value.map((board) => board.kind || "").filter(Boolean)))
  : Array.from(new Set(categoryBoards.value.map((board) => board.kind || "resource"))));
const visibleBoards = computed(() => category.value === "soul"
  ? categoryBoards.value.filter((board) => !kind.value || board.kind === kind.value)
  : categoryBoards.value);
const currentBoard = computed(() => visibleBoards.value.find((board) => board.id === boardId.value) || null);
const capacity = computed(() => {
  const value = Number(currentBoard.value?.capacity);
  return Number.isFinite(value) && value > 0 ? Math.floor(value) : 0;
});
const lastOffset = computed(() => (capacity.value ? Math.floor((capacity.value - 1) / 10) * 10 : 0));
const totalPages = computed(() => {
  const page = Math.floor(offset.value / 10) + 1;
  if (!hasMore.value && rows.value.length > 0) return page;
  return capacity.value ? Math.ceil(capacity.value / 10) : page;
});
const canNext = computed(() => hasMore.value && (!capacity.value || offset.value + 10 <= lastOffset.value));
const scoreLabel = computed(() => currentBoard.value?.unit || "分数");

function pickDefaults() {
  if (!category.value) category.value = rules.value?.categories?.find((item) => item.enabled !== false)?.id || "soul";
  if (!kinds.value.includes(kind.value)) kind.value = kinds.value[0] || "";
  if (!visibleBoards.value.some((board) => board.id === boardId.value)) boardId.value = visibleBoards.value[0]?.id || "";
}

async function loadRules() {
  busy.value = true;
  error.value = "";
  try {
    const [ruleData, serverData] = await Promise.all([
      engineRequest<Rules>("GET", "/pinganzhi/leaderboards/rules"),
      engineRequest<{ servers: Server[] }>("GET", "/pinganzhi/leaderboards/servers"),
    ]);
    rules.value = ruleData;
    servers.value = serverData.servers || [];
    pickDefaults();
    await loadBoard(true);
  } catch (err) {
    error.value = String((err as Error)?.message || err);
  } finally {
    busy.value = false;
  }
}

async function loadBoard(reset = false) {
  if (!boardId.value) {
    rows.value = [];
    hasMore.value = false;
    scope.value = "";
    return;
  }
  if (reset) offset.value = 0;
  const seq = ++boardRequest;
  busy.value = true;
  error.value = "";
  try {
    const query = new URLSearchParams({ offset: String(offset.value) });
    if (serverId.value) query.set("serverId", serverId.value);
    const data = await engineRequest<BoardPage>("GET", `/pinganzhi/leaderboards/boards/${encodeURIComponent(boardId.value)}?${query}`);
    if (seq !== boardRequest) return;
    rows.value = data.rows || [];
    hasMore.value = Boolean(data.hasMore);
    scope.value = data.scope || "";
  } catch (err) {
    if (seq !== boardRequest) return;
    rows.value = [];
    hasMore.value = false;
    scope.value = "";
    error.value = String((err as Error)?.message || err);
  } finally {
    if (seq === boardRequest) busy.value = false;
  }
}

function changeCategory(id: string) {
  category.value = id;
  pickDefaults();
  loadBoard(true);
}
function changeKind(value: string) {
  kind.value = value;
  pickDefaults();
  loadBoard(true);
}
function changeBoard() {
  loadBoard(true);
}
function changeServer() {
  loadBoard(true);
}
function move(delta: number) {
  if (delta > 0 && !canNext.value) return;
  offset.value = Math.max(0, offset.value + delta);
  loadBoard();
}
function scoreText(score: number) {
  if (!Number.isFinite(score)) return "—";
  return Number.isInteger(score) ? score.toLocaleString("zh-CN") : score.toFixed(2);
}
function timeText(value: Row["achievedAt"]) {
  if (!value) return "—";
  const date = typeof value === "number" ? new Date(value * (value > 1e12 ? 1 : 1000)) : new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString("zh-CN", { hour12: false });
}
function rankClass(rank: number) {
  return rank <= 3 ? `tag ${rank === 1 ? "warn" : "ok"}` : "tag gray";
}

watch([category, kind], pickDefaults);
onMounted(loadRules);
</script>

<template>
  <section>
    <header class="page-head">
      <div>
        <h2 class="page-title">排行榜</h2>
        <p class="page-sub">只读查看公开排行榜：御魂面板、一速、号位与资源记录，可切换全服/区服。</p>
      </div>
      <button class="btn" :disabled="busy" @click="loadBoard(true)">刷新</button>
    </header>

    <p v-if="error" class="banner warn">{{ error }}</p>

    <div class="card" style="margin-bottom:14px">
      <div class="pill-tabs" style="margin-bottom:12px">
        <button v-for="item in (rules?.categories || [])" :key="item.id" class="pill" :class="{ active: category === item.id }" @click="changeCategory(item.id)">{{ item.label }}</button>
      </div>
      <div class="pill-tabs" style="margin-bottom:12px">
        <button v-for="item in kinds" :key="item" class="pill" :class="{ active: kind === item }" @click="changeKind(item)">{{ kindLabels[item] || item }}</button>
      </div>
      <div style="display:flex; gap:10px; flex-wrap:wrap; align-items:center">
        <label style="min-width:260px; flex:1">
          <span class="page-sub">榜单</span>
          <select v-model="boardId" class="input" style="width:100%" @change="changeBoard">
            <option v-for="board in visibleBoards" :key="board.id" :value="board.id">{{ board.label }}{{ board.unit ? `（${board.unit}）` : "" }}</option>
          </select>
        </label>
        <label style="min-width:180px">
          <span class="page-sub">区服</span>
          <select v-model="serverId" class="input" style="width:100%" @change="changeServer">
            <option value="">全服</option>
            <option v-for="server in servers" :key="server.id" :value="String(server.id)">{{ server.name }}</option>
          </select>
        </label>
        <span v-if="currentBoard" class="tag gray">{{ currentBoard.kind === "panel" ? "伤害面板" : currentBoard.label }}</span>
      </div>
    </div>

    <div class="card">
      <div class="page-head" style="margin-bottom:8px">
        <div><h3 style="margin:0">{{ currentBoard?.label || "排行榜" }}</h3><p class="page-sub">每页 10 条，仅展示公开记录；名次与分数以公开数据源为准。</p></div>
        <div style="display:flex; gap:8px; align-items:center">
          <span v-if="scope" class="tag ok">{{ scope === "server" ? "区服榜" : "全服榜" }}</span>
          <span class="tag gray">第 {{ Math.floor(offset / 10) + 1 }}{{ totalPages ? ` / ${totalPages}` : "" }} 页</span>
        </div>
      </div>
      <p v-if="busy" class="empty">正在读取排行榜…</p>
      <p v-else-if="!rows.length" class="empty">该榜单暂时没有可展示的记录</p>
      <table v-else class="tbl">
        <thead><tr><th style="width:74px">名次</th><th>角色</th><th>区服</th><th style="text-align:right">{{ scoreLabel }}</th><th>{{ category === "resource" ? "采集时间" : "达成时间" }}</th></tr></thead>
        <tbody>
          <tr v-for="row in rows" :key="`${row.rank}-${row.name}-${row.server}`">
            <td><span :class="rankClass(row.rank)">#{{ row.rank }}</span></td>
            <td><b>{{ row.name }}</b></td>
            <td>{{ row.server || "—" }}</td>
            <td style="text-align:right"><b>{{ scoreText(row.score) }}</b></td>
            <td>{{ timeText(category === "resource" ? (row.capturedAt || row.achievedAt) : row.achievedAt) }}</td>
          </tr>
        </tbody>
      </table>
      <div style="display:flex; justify-content:space-between; margin-top:12px">
        <button class="btn" :disabled="busy || offset === 0" @click="move(-10)">上一页</button>
        <button class="btn" :disabled="busy || !canNext" @click="move(10)">下一页</button>
      </div>
    </div>
  </section>
</template>
