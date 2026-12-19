<script setup lang="ts">
import { onErrorCaptured, onMounted, onUnmounted, ref, shallowRef, watch, type Component } from "vue";
import Icon from "./components/Icon.vue";
import { state, loadCharacters, refreshEngine, waitEngineReady } from "./store";
import { inTauri } from "./api";
import { followNewLocalCaptures } from "./localSync";

import Workbench from "./views/Workbench.vue";
import Monitor from "./views/Monitor.vue";
import DataRead from "./views/DataRead.vue";
import CharacterArchive from "./views/CharacterArchive.vue";
import CharacterAnalysis from "./views/CharacterAnalysis.vue";
import TaskRecord from "./views/TaskRecord.vue";
import SoulAnalysis from "./views/SoulAnalysis.vue";
import PanelCalc from "./views/PanelCalc.vue";
// import SimPlay from "./views/SimPlay.vue";
// import FragmentQuery from "./views/FragmentQuery.vue";
import GameAssets from "./views/GameAssets.vue";
import GuildManage from "./views/GuildManage.vue";
// import MiniTools from "./views/MiniTools.vue";
import Settings from "./views/Settings.vue";
import ProfileCatalog from "./views/ProfileCatalog.vue";
import ShikigamiBook from "./views/ShikigamiBook.vue";
import Rankings from "./views/Rankings.vue";
// import ScrollProgress from "./views/ScrollProgress.vue";
import LineupCatalog from "./views/LineupCatalog.vue";
// import DesktopMultibox from "./views/DesktopMultibox.vue";

type ViewDef = { key: string; label: string; icon: string; comp: Component };

const logoUrl = `${import.meta.env.BASE_URL}yinyangdai-logo.svg`;

// 侧栏分组
const topNav: ViewDef[] = [
  { key: "monitor", label: "监控", icon: "eye", comp: Monitor },
];
const workNav: ViewDef[] = [
  { key: "workbench", label: "阴阳师工作台", icon: "home", comp: Workbench },
  { key: "dataread", label: "数据读取", icon: "database", comp: DataRead },
  { key: "archive", label: "角色档案", icon: "archive", comp: CharacterArchive },
  { key: "overview", label: "档案概览", icon: "archive", comp: ProfileCatalog },
  { key: "analysis", label: "角色分析", icon: "user-search", comp: CharacterAnalysis },
  { key: "tasks", label: "任务记录", icon: "clipboard", comp: TaskRecord },
];
const soulChildren: ViewDef[] = [
  { key: "soul", label: "御魂分析", icon: "mask", comp: SoulAnalysis },
  { key: "presets", label: "装备预设", icon: "mask", comp: ProfileCatalog },
  { key: "panel", label: "面板计算/提升", icon: "gauge", comp: PanelCalc },
  // { key: "sim", label: "模拟玩法", icon: "dice", comp: SimPlay },
];
const dataNav: ViewDef[] = [
  { key: "shikigami", label: "式神图鉴与实例", icon: "mask", comp: ProfileCatalog },
  { key: "book", label: "式神收录", icon: "book-open", comp: ShikigamiBook },
  { key: "collections", label: "外观收藏", icon: "bag", comp: ProfileCatalog },
  { key: "cards", label: "结界卡", icon: "bag", comp: ProfileCatalog },
  { key: "members", label: "寮成员详情", icon: "building", comp: ProfileCatalog },
  // { key: "fragment", label: "碎片查询", icon: "puzzle", comp: FragmentQuery },
  { key: "rankings", label: "排行榜", icon: "chart", comp: Rankings },
  { key: "assets", label: "游戏资产", icon: "bag", comp: GameAssets },
  { key: "guild", label: "寮管理", icon: "building", comp: GuildManage },
];
const toolChildren: ViewDef[] = [
  // 小工具仅保留阵容助手，其余入口已注释禁用。
  // { key: "multi", label: "窗口偏好", icon: "windows", comp: DesktopMultibox },
  // { key: "location", label: "坐标收藏", icon: "map-pin", comp: MiniTools },
  // { key: "bounty", label: "悬赏查询", icon: "book-open", comp: ProfileCatalog },
  // { key: "scroll", label: "绘卷进度", icon: "brush", comp: ScrollProgress },
  { key: "lineup", label: "阵容助手", icon: "users", comp: LineupCatalog },
  // { key: "calendar", label: "日历", icon: "calendar", comp: MiniTools },
];
const settingsNav: ViewDef = { key: "settings", label: "帮助/设置", icon: "help", comp: Settings };

const active = shallowRef<Component>(Workbench);
const activeKey = ref("workbench");
const soulOpen = ref(true);
const toolOpen = ref(true);
const scopedViews = new Set(["archive", "overview", "presets", "collections", "cards", "members", "bounty", "workbench", "analysis", "tasks", "soul", "panel", "shikigami", "assets", "guild"]);
const viewError = ref("");
const retryKey = ref(0);

onErrorCaptured((error) => {
  viewError.value = error instanceof Error ? error.message : String(error);
  return false;
});

function go(v: ViewDef) {
  viewError.value = "";
  active.value = v.comp;
  activeKey.value = v.key;
  if (toolChildren.some((t) => t.key === v.key)) state.currentTool = v.key;
}

function navigate(key: string) {
  const view = [...workNav, ...dataNav].find((item) => item.key === key);
  if (view) go(view);
}

const ready = ref(false);
const booting = ref(false);
let unlisten: (() => void) | undefined;
watch(ready, (connected, _previous, cleanup) => {
  if (connected) cleanup(followNewLocalCaptures());
});

async function connect() {
  if (booting.value) return;
  booting.value = true;
  try {
    const ok = await waitEngineReady(inTauri ? 30 : 3, 500);
    if (ok) await loadCharacters({ preferLatest: true });
    ready.value = ok;
  } finally {
    booting.value = false;
  }
}

onMounted(async () => {
  if (inTauri) {
    const { listen } = await import("@tauri-apps/api/event");
    unlisten = await listen("engine://status", async () => {
      await refreshEngine();
      if (!ready.value && state.engine.ready) await connect();
    });
  }
  await connect();
});
onUnmounted(() => unlisten?.());
</script>

<template>
  <div v-if="!inTauri" class="desktop-only">
    <div class="desktop-only-box">
      <img class="desktop-only-logo" :src="logoUrl" alt="" width="56" height="56" />
      <h1>阴阳代桌面版</h1>
      <p class="desktop-only-desc">阴阳师辅助工具 · 御魂评分 · 式神图鉴 · 阵容助手 · 模拟器直读</p>
      <p>数据读取和工作台功能仅支持桌面版。</p>
      <p>请启动阴阳代桌面应用后使用。</p>
    </div>
  </div>
  <div v-else class="layout">
    <aside class="sidebar">
      <div class="brand">
        <img class="brand-logo" :src="logoUrl" alt="" width="44" height="44" />
        <h1>阴阳代 <span>工作台</span></h1>
      </div>

      <nav class="sidebar-nav" aria-label="应用导航">
        <button type="button" class="nav-item nav-monitor" :aria-current="activeKey === 'monitor' ? 'page' : undefined" @click="go(topNav[0])">
          <span class="ico"><Icon name="eye" /></span> 监控
        </button>

        <div class="nav-group-label">工作台</div>
        <button v-for="v in workNav" :key="v.key" type="button" class="nav-item"
          :aria-current="activeKey === v.key ? 'page' : undefined" @click="go(v)">
          <span class="ico"><Icon :name="v.icon" /></span> {{ v.label }}
        </button>

        <button type="button" class="nav-item" :aria-expanded="soulOpen" aria-controls="soul-navigation" @click="soulOpen = !soulOpen">
          <span class="ico"><Icon name="mask" /></span> 御魂分析
          <span class="caret" :class="{ open: soulOpen }"><Icon name="sort" :size="13" /></span>
        </button>
        <div v-show="soulOpen" id="soul-navigation" class="nav-sub">
          <button v-for="v in soulChildren" :key="v.key" type="button" class="nav-item"
            :aria-current="activeKey === v.key ? 'page' : undefined" @click="go(v)">
            <span class="ico"><Icon :name="v.icon" :size="15" /></span> {{ v.label }}
          </button>
        </div>

        <div class="nav-group-label">基本数据</div>
        <button v-for="v in dataNav" :key="v.key" type="button" class="nav-item"
          :aria-current="activeKey === v.key ? 'page' : undefined" @click="go(v)">
          <span class="ico"><Icon :name="v.icon" /></span> {{ v.label }}
        </button>

        <button type="button" class="nav-item" :aria-expanded="toolOpen" aria-controls="tool-navigation" @click="toolOpen = !toolOpen">
          <span class="ico"><Icon name="wrench" /></span> 小工具
          <span class="caret" :class="{ open: toolOpen }"><Icon name="sort" :size="13" /></span>
        </button>
        <div v-show="toolOpen" id="tool-navigation" class="nav-sub">
          <button v-for="v in toolChildren" :key="v.key" type="button" class="nav-item"
            :aria-current="activeKey === v.key ? 'page' : undefined" @click="go(v)">
            <span class="ico"><Icon :name="v.icon" :size="15" /></span> {{ v.label }}
          </button>
        </div>
      </nav>

      <div class="sidebar-footer">
        <button type="button" class="nav-item" :aria-current="activeKey === 'settings' ? 'page' : undefined" @click="go(settingsNav)">
          <span class="ico"><Icon name="help" /></span> 帮助/设置
        </button>
      </div>
    </aside>

    <main class="main">
      <div v-if="!ready" class="loading-mask" style="position: absolute; inset: 0">
        <div class="loading-box">
          <div v-if="booting" class="spinner"></div>
          <div style="font-size: 16px; font-weight: 700; margin-bottom: 6px">{{ booting ? "正在连接本地引擎" : "本地引擎未就绪" }}</div>
          <div style="color: var(--ink-3); font-size: 13px">{{ state.engine.error || "初始化数据工作台…" }}</div>
          <button v-if="!booting" class="btn primary" style="margin-top: 14px" @click="connect">重新连接</button>
        </div>
      </div>
      <div v-if="viewError" class="banner warn" role="alert">
        {{ viewError }} <button class="btn" @click="viewError = ''; retryKey++">重新加载页面</button>
      </div>
      <component :is="active" :key="`${activeKey}:${scopedViews.has(activeKey) ? `${state.currentId}:${state.characterRevision}` : ''}:${retryKey}`" v-if="ready" v-bind="active === ProfileCatalog ? { section: activeKey } : {}" @navigate="navigate" />
    </main>

    <footer class="engine-bar">
      <span class="dot" :class="{ ok: state.engine.ready }"></span>
      <span v-if="state.engine.ready">
        引擎就绪 · v{{ state.engine.version }}<template v-if="state.engine.port"> · 端口 {{ state.engine.port }}</template>
      </span>
      <span v-else>引擎未就绪：{{ state.engine.error || "启动中…" }}</span>
      <span v-if="state.characters.find((c) => c.id === state.currentId)?.demo" style="margin-left: auto">当前为演示数据</span>
    </footer>
  </div>
</template>

<style scoped>
.desktop-only {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 24px;
  background: #f4f6f8;
  color: #1f2933;
}

.desktop-only-box {
  width: min(420px, 100%);
  padding: 36px 32px;
  border: 1px solid #d9e0e7;
  border-radius: 8px;
  background: #ffffff;
  text-align: center;
  box-shadow: 0 12px 32px rgb(31 41 51 / 10%);
}

.desktop-only-logo {
  display: block;
  margin: 0 auto 18px;
}

.desktop-only-box h1 {
  margin: 0;
  font-size: 22px;
}

.desktop-only-box p {
  margin: 10px 0 0;
  color: #667481;
  font-size: 14px;
}
</style>
