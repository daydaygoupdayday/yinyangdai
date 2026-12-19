<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import Icon from "../components/Icon.vue";
import { engineRequest } from "../api";
import { state } from "../store";

const tools = ref<any>({});
const bounty = ref<any[]>([]);
const lineup = ref<any[]>([]);
const query = ref("");
const found = ref<{ name: string; rarity: string }[]>([]);
const searched = ref(false);
const searching = ref(false);
const stamina = ref<number | null>(null);
const reserve = ref(0);
const cost = ref(6);
const seconds = ref(30);
const runs = computed(() => Math.floor(Math.max(0, (stamina.value ?? 0) - reserve.value) / Math.max(1, cost.value)));
const hours = computed(() => (runs.value * Math.max(0, seconds.value) / 3600).toFixed(2));

onMounted(async () => {
  tools.value = await engineRequest("GET", "/tools");
  lat.value = tools.value.virtual_location?.lat ?? lat.value;
  lng.value = tools.value.virtual_location?.lng ?? lng.value;
  bounty.value = (await engineRequest<{ items: any[] }>("GET", "/tools/bounty")).items;
  lineup.value = (await engineRequest<{ items: any[] }>("GET", "/tools/lineup")).items;
  const assets = await engineRequest<{ stamina?: number }>("GET", "/assets/core");
  if (stamina.value === null) stamina.value = assets.stamina ?? null;
});

async function searchCatalog() {
  if (!query.value.trim() || searching.value) return;
  searching.value = true;
  try {
    found.value = (await engineRequest<{ items: typeof found.value }>("GET", `/tools/catalog?q=${encodeURIComponent(query.value.trim())}`)).items;
    searched.value = true;
  } finally {
    searching.value = false;
  }
}

// 当前子页 = 侧栏 key；默认桌面版多开
const sub = computed(() => {
  const k = state.currentTool ?? "multi";
  return k;
});

// ---- 桌面版多开 ----
async function toggleMulti() {
  const cur = tools.value.desktop_multi ?? { enabled: false, count: 2 };
  const next = { ...cur, enabled: !cur.enabled };
  tools.value = (await engineRequest<{ tools: any }>("POST", "/tools/state", { key: "desktop_multi", value: next })).tools;
}
async function setCount(n: number) {
  const cur = tools.value.desktop_multi ?? { enabled: true, count: 2 };
  tools.value = (
    await engineRequest<{ tools: any }>("POST", "/tools/state", { key: "desktop_multi", value: { ...cur, count: n } })
  ).tools;
}

// ---- 虚拟定位 ----
const lat = ref(30.27);
const lng = ref(120.15);
const vlSaving = ref(false);
const coordinatesValid = computed(() => typeof lat.value === "number" && typeof lng.value === "number" &&
  Math.abs(lat.value) <= 90 && Math.abs(lng.value) <= 180);
async function saveLocation(enabled: boolean) {
  if (!coordinatesValid.value || vlSaving.value) return;
  vlSaving.value = true;
  try {
    const r = await engineRequest<{ virtual_location: any }>("POST", "/tools/virtual-location", {
      enabled, lat: lat.value, lng: lng.value,
    });
    tools.value.virtual_location = r.virtual_location;
  } finally {
    vlSaving.value = false;
  }
}

// ---- 日历 ----
const evtName = ref("");
const evtDate = ref("");
const events = computed<any[]>(() => tools.value.calendar?.events ?? []);
async function addEvent() {
  if (!evtName.value || !evtDate.value) return;
  const list = [...events.value, { name: evtName.value, date: evtDate.value }];
  tools.value = (
    await engineRequest<{ tools: any }>("POST", "/tools/state", { key: "calendar", value: { events: list } })
  ).tools;
  evtName.value = "";
  evtDate.value = "";
}
async function delEvent(i: number) {
  const list = events.value.filter((_, j) => j !== i);
  tools.value = (
    await engineRequest<{ tools: any }>("POST", "/tools/state", { key: "calendar", value: { events: list } })
  ).tools;
}

const titles: Record<string, [string, string]> = {
  multi: ["窗口偏好", "保存额外窗口数量偏好"],
  location: ["坐标收藏", "保存一组本地坐标"],
  bounty: ["百科 / 悬赏", "检索本地式神图鉴和悬赏示例"],
  scroll: ["绘卷小助手", "根据体力和每局消耗估算可刷次数"],
  lineup: ["阵容参考", "本地阵容示例"],
  calendar: ["日历", "记录维护、活动与寮事日程"],
};
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="page-title">小工具 · {{ titles[sub]?.[0] }}</div>
        <div class="page-sub">{{ titles[sub]?.[1] }}</div>
      </div>
    </div>

    <!-- 桌面版多开 -->
    <div v-if="sub === 'multi'" class="card" style="max-width: 640px">
      <div style="display: flex; justify-content: space-between; align-items: center">
        <div style="display: flex; align-items: center; gap: 14px">
          <Icon name="windows" :size="30" />
          <div>
            <div style="font-weight: 700">额外窗口偏好</div>
            <div style="color: var(--ink-3); font-size: 13px; margin-top: 3px">
              保存数量 {{ tools.desktop_multi?.count ?? 2 }} 个
            </div>
          </div>
        </div>
        <span class="switch" :class="{ on: tools.desktop_multi?.enabled }" @click="toggleMulti"></span>
      </div>
      <div style="margin-top: 20px">
        <div style="color: var(--ink-3); font-size: 13px; margin-bottom: 8px">额外窗口数量</div>
        <div style="display: flex; gap: 8px">
          <button
            v-for="n in [1, 2, 3, 4]"
            :key="n"
            class="btn"
            :class="{ primary: (tools.desktop_multi?.count ?? 2) === n }"
            @click="setCount(n)"
          >{{ n }} 个</button>
        </div>
      </div>
    </div>

    <!-- 虚拟定位 -->
    <div v-else-if="sub === 'location'" class="card" style="max-width: 640px">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px">
        <div style="display: flex; align-items: center; gap: 14px">
          <Icon name="map-pin" :size="30" />
          <div>
            <div style="font-weight: 700">本地坐标</div>
            <div style="color: var(--ink-3); font-size: 13px; margin-top: 3px">
              收藏状态 {{ tools.virtual_location?.enabled ? "已启用" : "未启用" }}
            </div>
          </div>
        </div>
        <span class="switch" :class="{ on: tools.virtual_location?.enabled }" @click="saveLocation(!tools.virtual_location?.enabled)"></span>
      </div>
      <div class="grid-2">
        <div><div style="color: var(--ink-3); font-size: 13px; margin-bottom: 6px">纬度 Lat</div>
          <input class="input" type="number" min="-90" max="90" step="0.0001" v-model.number="lat" /></div>
        <div><div style="color: var(--ink-3); font-size: 13px; margin-bottom: 6px">经度 Lng</div>
          <input class="input" type="number" min="-180" max="180" step="0.0001" v-model.number="lng" /></div>
      </div>
      <div style="display: flex; gap: 8px; margin-top: 14px; flex-wrap: wrap">
        <button v-for="p in [
          { n: '杭州', la: 30.27, ln: 120.15 }, { n: '北京', la: 39.9, ln: 116.4 },
          { n: '上海', la: 31.23, ln: 121.47 }, { n: '广州', la: 23.13, ln: 113.26 },
        ]" :key="p.n" class="btn" @click="lat = p.la; lng = p.ln">{{ p.n }}</button>
      </div>
      <button class="btn primary" style="margin-top: 18px" :disabled="vlSaving || !coordinatesValid" @click="saveLocation(true)">
        {{ vlSaving ? "保存中…" : "保存坐标" }}
      </button>
    </div>

    <!-- 百科/悬赏 -->
    <div v-else-if="sub === 'bounty'" class="grid-2" style="align-items: start">
      <div class="card">
        <h3>悬赏示例</h3>
        <div v-for="b in bounty" :key="b.keyword" class="kv" style="padding: 10px 0">
          <span class="k">{{ b.keyword }} <span class="tag gray">{{ b.level }}</span></span>
          <span class="v" style="flex: 1; margin-left: 20px">
            <div class="progress" style="height: 8px"><div class="bar" :style="{ width: b.hot + '%' }"></div></div>
          </span>
          <span style="color: var(--accent); font-weight: 700; width: 34px; text-align: right">{{ b.hot }}</span>
        </div>
      </div>
      <div class="card">
        <h3>式神百科</h3>
        <form style="display: flex; gap: 8px; margin-top: 12px" @submit.prevent="searchCatalog">
          <input class="input" aria-label="式神名称" placeholder="搜索式神…" v-model="query" maxlength="100" required />
          <button class="btn primary" :disabled="searching || !query.trim()">检索</button>
        </form>
        <div v-for="row in found" :key="`${row.rarity}-${row.name}`" class="kv">
          <span>{{ row.name }}</span><span class="tag gray">{{ row.rarity }}</span>
        </div>
        <div v-if="searched && !found.length" class="empty">本地图鉴无匹配结果</div>
      </div>
    </div>

    <!-- 绘卷小助手 -->
    <div v-else-if="sub === 'scroll'" class="card" style="max-width: 720px">
      <h3>体力规划</h3>
      <div class="grid-2" style="margin: 16px 0">
        <label>当前体力 <input class="input" type="number" min="0" v-model.number="stamina" /></label>
        <label>预留体力 <input class="input" type="number" min="0" v-model.number="reserve" /></label>
        <label>每局消耗 <input class="input" type="number" min="1" v-model.number="cost" /></label>
        <label>每局秒数 <input class="input" type="number" min="0" v-model.number="seconds" /></label>
      </div>
      <div class="kv"><span>可刷次数</span><b>{{ runs }}</b></div>
      <div class="kv"><span>预计耗时</span><b>{{ hours }} 小时</b></div>
    </div>

    <!-- 阵容/博主推荐 -->
    <div v-else-if="sub === 'lineup'" class="grid-3">
      <div v-for="l in lineup" :key="l.title" class="card">
        <div style="display: flex; justify-content: space-between; align-items: center">
          <h3 style="margin: 0">{{ l.title }}</h3>
          <span class="tag gray">{{ l.author }}</span>
        </div>
        <div style="display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px">
          <div v-for="m in l.members" :key="m" class="tag" style="background: var(--accent-soft); color: var(--accent-deep); padding: 5px 10px">
            {{ m }}
          </div>
        </div>
      </div>
    </div>

    <!-- 日历 -->
    <div v-else class="card" style="max-width: 720px">
      <h3>日程记事</h3>
      <div style="display: flex; gap: 8px; margin: 14px 0 18px">
        <input class="input" style="flex: 1" placeholder="事项，如：周五维护 / 新式神上线" v-model="evtName" />
        <input class="input" style="width: 170px" type="date" v-model="evtDate" />
        <button class="btn primary" @click="addEvent">添加</button>
      </div>
      <div v-for="(e, i) in events" :key="i" class="kv" style="padding: 9px 0">
        <span class="k"><Icon name="calendar" :size="14" /> {{ e.name }}</span>
        <span class="v">{{ e.date }}
          <a style="color: var(--danger, #e5484d); cursor: pointer; margin-left: 12px" @click="delEvent(i)">删除</a>
        </span>
      </div>
      <div v-if="!events.length" class="empty">暂无日程，添加一条试试</div>
    </div>
  </div>
</template>
