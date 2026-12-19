<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import Icon from "../components/Icon.vue";
import { engineRequest, inTauri } from "../api";

type DesktopProfile = {
  id: string;
  name: string;
  path: string;
  x: number;
  y: number;
  width: number;
  height: number;
  admin: boolean;
};

type DesktopClient = { path: string; name: string };
type MultiConfig = { enabled: boolean; count: number; gameDir: string; profiles: DesktopProfile[] };

const config = ref<MultiConfig>({ enabled: true, count: 0, gameDir: "", profiles: [] });
const clients = ref<DesktopClient[]>([]);
const manualPath = ref("");
const busy = ref(false);
const detecting = ref(false);
const error = ref("");
const notice = ref("");
const cloneSource = ref("");
const cloneTarget = ref("");
const cloning = ref(false);

const profiles = computed(() => config.value.profiles ?? []);
const canUseDesktop = computed(() => inTauri);
const bounds = computed(() => {
  const right = Math.max(1280, ...profiles.value.map((p) => p.x + p.width));
  const bottom = Math.max(720, ...profiles.value.map((p) => p.y + p.height));
  return { right, bottom };
});

function uid() {
  return crypto.randomUUID();
}

function normalize(value: unknown): MultiConfig {
  const raw = (value && typeof value === "object" ? value : {}) as Partial<MultiConfig>;
  const rows = Array.isArray(raw.profiles) ? raw.profiles : [];
  return {
    enabled: raw.enabled !== false,
    count: rows.length,
    gameDir: typeof raw.gameDir === "string" ? raw.gameDir : "",
    profiles: rows.map((row, index) => ({
      id: typeof row.id === "string" ? row.id : uid(),
      name: typeof row.name === "string" ? row.name : `窗口 ${index + 1}`,
      path: typeof row.path === "string" ? row.path : "",
      x: Number(row.x) || 0,
      y: Number(row.y) || 0,
      width: Number(row.width) || 960,
      height: Number(row.height) || 540,
      admin: row.admin !== false,
    })),
  };
}

onMounted(async () => {
  try {
    const tools = await engineRequest<Record<string, unknown>>("GET", "/tools");
    config.value = normalize(tools.desktop_multi);
    if (!config.value.profiles.length) {
      config.value.profiles.push({
        id: uid(), name: "窗口 1", path: "", x: 0, y: 0, width: 960, height: 540, admin: true,
      });
      config.value.count = 1;
    }
    if (inTauri) await detect();
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  }
});

async function detect() {
  if (!inTauri || detecting.value) return;
  detecting.value = true;
  error.value = "";
  try {
    const { invoke } = await import("@tauri-apps/api/core");
    clients.value = await invoke<DesktopClient[]>("detect_desktop_clients");
    if (!clients.value.length) notice.value = "未自动发现客户端，请手动填写 Launch.exe 路径。";
    else notice.value = `发现 ${clients.value.length} 个客户端目录。`;
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  } finally {
    detecting.value = false;
  }
}

function useClient(client: DesktopClient) {
  const empty = profiles.value.find((row) => !row.path);
  if (empty) {
    empty.path = client.path;
    empty.name = empty.name || client.name;
  } else {
    addProfile(client.path, client.name);
  }
  config.value.gameDir = client.path;
}

function addProfile(path = manualPath.value.trim(), name = "") {
  if (!path) return;
  const index = profiles.value.length;
  config.value.profiles.push({
    id: uid(),
    name: name || `窗口 ${index + 1}`,
    path,
    x: (index % 2) * 968,
    y: Math.floor(index / 2) * 548,
    width: 960,
    height: 540,
    admin: true,
  });
  config.value.count = profiles.value.length;
  manualPath.value = "";
}

function removeProfile(index: number) {
  config.value.profiles.splice(index, 1);
  config.value.count = profiles.value.length;
}

function tile() {
  const columns = profiles.value.length <= 2 ? profiles.value.length || 1 : 2;
  const width = Math.max(480, Math.floor((bounds.value.right - 8 * (columns - 1)) / columns));
  const rows = Math.ceil(profiles.value.length / columns);
  const height = Math.max(320, Math.floor((bounds.value.bottom - 8 * (rows - 1)) / rows));
  profiles.value.forEach((row, index) => {
    row.x = (index % columns) * (width + 8);
    row.y = Math.floor(index / columns) * (height + 8);
    row.width = width;
    row.height = height;
  });
}

async function save() {
  busy.value = true;
  error.value = "";
  try {
    config.value.count = config.value.profiles.length;
    await engineRequest("POST", "/tools/state", { key: "desktop_multi", value: config.value });
    notice.value = "窗口方案已保存。";
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  } finally {
    busy.value = false;
  }
}

async function launch(profile: DesktopProfile) {
  if (!inTauri || !profile.path) return;
  error.value = "";
  try {
    const { invoke } = await import("@tauri-apps/api/core");
    await invoke("launch_desktop_client", { path: profile.path, admin: profile.admin });
    notice.value = `正在启动 ${profile.name}。`;
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  }
}

function wait(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function launchAll() {
  if (!inTauri || busy.value) return;
  const usable = profiles.value.filter((row) => row.path);
  if (!usable.length) {
    error.value = "请先为窗口填写客户端路径。";
    return;
  }
  busy.value = true;
  error.value = "";
  try {
    for (const profile of usable) await launch(profile);
    notice.value = `已启动 ${usable.length} 个窗口，等待游戏加载后自动排列。`;
    await wait(Math.min(12000, 3500 + usable.length * 1500));
    await arrange();
  } finally {
    busy.value = false;
  }
}

async function arrange() {
  if (!inTauri) return 0;
  error.value = "";
  try {
    const { invoke } = await import("@tauri-apps/api/core");
    const count = await invoke<number>("arrange_desktop_windows", {
      layout: profiles.value.map(({ x, y, width, height }) => ({ x, y, width, height })),
    });
    notice.value = count ? `已排列 ${count} 个游戏窗口。` : "没有找到可排列的游戏窗口，请确认客户端已启动。";
    return count;
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
    return 0;
  }
}

async function clone() {
  if (!inTauri || !cloneSource.value.trim() || !cloneTarget.value.trim() || cloning.value) return;
  if (!confirm("创建副本会复制小文件，并为大于 64MB 的文件建立硬链接；目标目录必须不存在。继续吗？")) return;
  cloning.value = true;
  error.value = "";
  try {
    const { invoke } = await import("@tauri-apps/api/core");
    const path = await invoke<string>("clone_desktop_client", {
      source: cloneSource.value.trim(), target: cloneTarget.value.trim(),
    });
    notice.value = `副本已创建：${path}`;
    manualPath.value = path;
    addProfile(path, "副本窗口");
    cloneSource.value = "";
    cloneTarget.value = "";
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  } finally {
    cloning.value = false;
  }
}
</script>

<template>
  <section>
    <header class="page-head">
      <div>
        <h2 class="page-title">桌面版多开</h2>
        <p class="page-sub">为每个客户端保存账号备注、窗口位置与大小，一键启动并按方案排列。</p>
      </div>
      <button type="button" class="btn" :disabled="busy" @click="save"><Icon name="archive" :size="16" /> 保存方案</button>
    </header>

    <p class="banner warn" role="note">
      仅支持新版阴阳师桌面版。同一客户端目录不能同时登录多个账号；多开请为每个窗口准备独立客户端目录，并通过管理员权限启动。
    </p>

    <div class="grid-2" style="--g: 380px">
      <div class="card">
        <div class="local-heading">
          <h3>客户端目录</h3>
          <button v-if="canUseDesktop" type="button" class="btn" :disabled="detecting" @click="detect">
            {{ detecting ? "检测中…" : "自动检测" }}
          </button>
        </div>
        <p v-if="!canUseDesktop" class="page-sub">自动检测与启动仅在阴阳代桌面版可用。</p>
        <div v-if="clients.length" class="client-list">
          <div v-for="client in clients" :key="client.path" class="client-row">
            <div>
              <b>{{ client.name }}</b>
              <div class="page-sub path">{{ client.path }}</div>
            </div>
            <button type="button" class="btn" @click="useClient(client)">使用</button>
          </div>
        </div>
        <label for="manual-path">手动填写 Launch.exe 路径</label>
        <input id="manual-path" v-model="manualPath" class="input" placeholder="D:\Onmyoji\Launch.exe" />
        <button type="button" class="btn" :disabled="!manualPath.trim()" @click="addProfile()">添加到窗口方案</button>
      </div>

      <div class="card">
        <h3>排列与启动</h3>
        <p class="page-sub">排列会按窗口方案的顺序匹配当前已打开的游戏窗口，适合相同分辨率的多开客户端。</p>
        <div class="local-actions">
          <button type="button" class="btn primary" :disabled="busy || !canUseDesktop" @click="launchAll">
            <Icon name="play" :size="16" /> 一键启动全部
          </button>
          <button type="button" class="btn" :disabled="!canUseDesktop" @click="arrange">立即排列窗口</button>
          <button type="button" class="btn" @click="tile">自动平铺</button>
        </div>
        <div class="layout-preview" :style="{ aspectRatio: `${bounds.right} / ${bounds.bottom}` }">
          <div v-for="(profile, index) in profiles" :key="profile.id" class="layout-window"
            :style="{ left: `${profile.x / bounds.right * 100}%`, top: `${profile.y / bounds.bottom * 100}%`,
              width: `${profile.width / bounds.right * 100}%`, height: `${profile.height / bounds.bottom * 100}%` }">
            {{ index + 1 }}
          </div>
        </div>
      </div>
    </div>

    <div class="card">
      <h3>窗口方案</h3>
      <div v-if="!profiles.length" class="empty">还没有窗口，请先添加客户端目录。</div>
      <div v-for="(profile, index) in profiles" :key="profile.id" class="profile-row">
        <div class="profile-main">
          <label>账号备注<input v-model="profile.name" class="input" @change="save" /></label>
          <label class="grow">客户端路径<input v-model="profile.path" class="input" placeholder="Launch.exe" @change="save" /></label>
          <label>X<input v-model.number="profile.x" type="number" class="input" @change="save" /></label>
          <label>Y<input v-model.number="profile.y" type="number" class="input" @change="save" /></label>
          <label>宽<input v-model.number="profile.width" type="number" class="input" @change="save" /></label>
          <label>高<input v-model.number="profile.height" type="number" class="input" @change="save" /></label>
          <label class="import-check"><input v-model="profile.admin" type="checkbox" @change="save" /> 管理员启动</label>
          <button type="button" class="btn" :disabled="!profile.path" @click="launch(profile)">启动</button>
          <button type="button" class="btn" @click="removeProfile(index)">删除</button>
        </div>
      </div>
    </div>

    <div class="card">
      <h3>创建多开副本</h3>
      <p class="page-sub">在同一磁盘上为大于 64MB 的文件建立硬链接，小文件正常复制，避免每个副本重复占用大量空间。首次创建可能需要几分钟。</p>
      <div class="clone-row">
        <label>源客户端目录<input v-model="cloneSource" class="input" placeholder="D:\Onmyoji" /></label>
        <label>新副本目录<input v-model="cloneTarget" class="input" placeholder="D:\Onmyoji-2" /></label>
        <button type="button" class="btn" :disabled="cloning || !canUseDesktop" @click="clone">
          {{ cloning ? "创建中…" : "创建副本" }}
        </button>
      </div>
    </div>

    <p v-if="error" class="banner warn" role="alert">{{ error }}</p>
    <p v-if="notice" class="banner warn" role="status">{{ notice }}</p>
  </section>
</template>

<style scoped>
.local-heading { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.client-list { display: flex; flex-direction: column; gap: 8px; margin-bottom: 10px; }
.client-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 8px 10px; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); }
.client-row .path, .path { overflow-wrap: anywhere; font-size: 12px; }
.layout-preview { position: relative; width: 100%; min-height: 160px; margin-top: 12px; border: 1px dashed var(--line); border-radius: 10px; background: var(--surface); overflow: hidden; }
.layout-window { position: absolute; border: 1px solid var(--accent); background: color-mix(in srgb, var(--accent) 13%, transparent); border-radius: 4px; color: var(--accent); font-size: 12px; display: flex; align-items: center; justify-content: center; }
.profile-row { border-top: 1px solid var(--line); padding: 10px 0; }
.profile-row:first-of-type { border-top: 0; }
.profile-main { display: flex; align-items: flex-end; flex-wrap: wrap; gap: 8px; }
.profile-main label { display: flex; flex-direction: column; gap: 3px; min-width: 72px; font-size: 12px; color: var(--ink-2); }
.profile-main label.grow { flex: 1 1 240px; }
.profile-main .import-check { flex-direction: row; align-items: center; align-self: center; }
.clone-row { display: grid; grid-template-columns: 1fr 1fr auto; gap: 8px; align-items: end; }
.clone-row label { display: flex; flex-direction: column; gap: 3px; font-size: 12px; color: var(--ink-2); }
@media (max-width: 720px) { .clone-row { grid-template-columns: 1fr; } }
</style>
