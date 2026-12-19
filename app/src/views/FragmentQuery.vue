<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import CharacterPicker from "../components/CharacterPicker.vue";
import { assetUrl, engineRequest } from "../api";

type Account = { id: string; name: string; have: number };
type Fragment = { shikigami: string; rarity: string; have: number; need: number; from?: string; accounts?: Account[]; remaining?: number; foster_gap?: number };
type CatalogItem = { id: string; name: string; rarity: string; avatar?: string };
type FragmentDoc = { items: Fragment[] };

const all = ref<Fragment[]>([]);
const catalog = ref<CatalogItem[]>([]);
const avatars = ref<Record<string, string>>({});
const overview = ref(true);
const rarity = ref("");
const q = ref("");
const targetName = ref("");
const busy = ref(false);
const error = ref("");
let requestId = 0;

const filtered = computed(() => all.value.filter((item) =>
  (!rarity.value || item.rarity === rarity.value) &&
  (!q.value.trim() || item.shikigami.toLowerCase().includes(q.value.trim().toLowerCase()))));
const names = computed(() => Array.from(new Set([...all.value.map((item) => item.shikigami), ...catalog.value.filter((item) => ["UR", "SP", "SSR", "SR", "R"].includes(item.rarity)).map((item) => item.name)])));
const target = computed(() => all.value.find((item) => item.shikigami === targetName.value) || null);
const needMore = computed(() => all.value.filter((item) => item.have < item.need).length);
const craftable = computed(() => all.value.filter((item) => item.have >= item.need).length);
const totalHave = computed(() => all.value.reduce((sum, item) => sum + item.have, 0));
const targetGap = computed(() => target.value ? Math.max(0, target.value.need - target.value.have) : 0);
const targetAvatar = computed(() => (target.value ? avatars.value[target.value.shikigami] || "" : ""));
const targetAccounts = computed(() => {
  if (!target.value) return [];
  const rows = (target.value.accounts || []).map((account) => ({ ...account, gap: Math.max(0, target.value!.need - account.have) }));
  return rows.sort((a, b) => b.have - a.have);
});

function dailyMethods(rarity: string) {
  if (rarity === "UR") return ["限时活动与活动商店", "神龛/返场兑换（以当期开放为准）", "寮祈愿与好友碎片交换"];
  if (rarity === "SP" || rarity === "SSR") return ["百鬼夜行撒豆", "悬赏封印奖励", "寮祈愿 / 好友捐赠", "寮宴会与活动商店", "地域鬼王/秘闻副本相关掉落"];
  if (rarity === "SR") return ["百鬼夜行撒豆", "悬赏封印奖励", "寮祈愿 / 好友捐赠", "探索/御魂副本掉落", "活动商店"];
  return ["百鬼夜行撒豆", "探索副本掉落", "悬赏封印奖励", "活动商店"];
}
async function load() {
  const id = ++requestId;
  busy.value = true;
  error.value = "";
  try {
    const data = await engineRequest<FragmentDoc>("GET", overview.value ? "/assets/fragments/overview" : "/assets/fragments");
    if (id === requestId) all.value = data.items || [];
  } catch (err) {
    if (id === requestId) error.value = String((err as Error)?.message || err);
  } finally {
    if (id === requestId) busy.value = false;
  }
}
async function init() {
  try {
    const [list] = await Promise.all([
      engineRequest<{ items: CatalogItem[] }>("GET", "/catalog/shikigami"),
      load(),
    ]);
    catalog.value = list.items || [];
    avatars.value = Object.fromEntries(catalog.value.filter((item) => item.avatar).map((item) => [item.name, assetUrl(item.avatar!)]));
    targetName.value = all.value.find((item) => item.have < item.need)?.shikigami || all.value[0]?.shikigami || "";
  } catch (err) {
    error.value = String((err as Error)?.message || err);
  }
}
function choose(item: Fragment) {
  targetName.value = item.shikigami;
  window.scrollTo({ top: 0, behavior: "smooth" });
}
watch(overview, load);
onMounted(init);
</script>

<template>
  <section>
    <header class="page-head">
      <div>
        <h2 class="page-title">碎片查询</h2>
        <p class="page-sub">按式神名称选择目标，对比各导入角色的碎片数量、合成缺口与每日获取方式。</p>
      </div>
      <CharacterPicker />
    </header>

    <p v-if="error" class="banner warn">{{ error }}</p>

    <div class="card" style="margin-bottom:14px">
      <div style="display:flex; gap:10px; align-items:end; flex-wrap:wrap">
        <label style="flex:1; min-width:260px">
          <span class="page-sub">目标式神（名称候选）</span>
          <input v-model="targetName" class="input" style="width:100%" list="fragment-targets" placeholder="输入或选择式神名称" />
          <datalist id="fragment-targets"><option v-for="name in names" :key="name" :value="name" /></datalist>
        </label>
        <label class="check" style="padding-bottom:8px"><input v-model="overview" type="checkbox" /> 汇总已启用的导入角色</label>
        <span class="tag gray">{{ all.length }} 条碎片记录 · 合计 {{ totalHave }} 片</span>
      </div>
      <p class="page-sub" style="margin-bottom:0">读取状态：仅统计已启用且已导入碎片的角色；未读取或禁用的角色不会出现在对比中。</p>
    </div>

    <div v-if="target" class="grid-2" style="--g:14px; align-items:start; margin-bottom:14px">
      <div class="card">
        <div class="page-head" style="margin-bottom:6px">
          <div style="display:flex; gap:10px; align-items:center">
            <img v-if="targetAvatar" class="frag-avatar" :src="targetAvatar" :alt="target.shikigami" loading="lazy" />
            <div><h3 style="margin:0">{{ target.shikigami }}</h3><p class="page-sub">{{ target.rarity }} · 合成需求 {{ target.need }} 片</p></div>
          </div>
          <span class="tag" :class="targetGap === 0 ? 'ok' : 'warn'">{{ targetGap === 0 ? "可合成" : `还差 ${targetGap} 片` }}</span>
        </div>
        <div class="stat-grid" style="margin-bottom:10px">
          <div class="stat"><span class="value">{{ target.have }}</span><span class="hint">合计持有</span></div>
          <div class="stat"><span class="value">{{ targetGap }}</span><span class="hint">合成缺口</span></div>
          <div class="stat"><span class="value">{{ targetAccounts.length }}</span><span class="hint">已读取角色</span></div>
        </div>
        <div class="progress"><div class="bar" :style="{ width: `${Math.min(100, target.need ? target.have / target.need * 100 : 0)}%` }"></div></div>
        <p v-if="!overview" class="banner warn">当前只看本角色；勾选“汇总已启用的导入角色”后可对比多个角色。</p>
      </div>
      <div class="card">
        <h3 style="margin-top:0">每日获取方式</h3>
        <ul style="margin:0; padding-left:18px; line-height:1.9">
          <li v-for="method in dailyMethods(target.rarity)" :key="method">{{ method }}</li>
        </ul>
        <p class="page-sub" style="margin-bottom:0">不同区服与活动期开放内容可能不同，以游戏内实际掉落为准。</p>
      </div>
    </div>

    <div v-if="target && overview" class="card" style="margin-bottom:14px">
      <h3 style="margin-top:0">角色对比</h3>
      <p v-if="!targetAccounts.length" class="empty">该式神在已启用角色中没有碎片记录</p>
      <table v-else class="tbl">
        <thead><tr><th>角色</th><th>持有碎片</th><th>需求</th><th>差距</th><th>状态</th></tr></thead>
        <tbody><tr v-for="account in targetAccounts" :key="account.id">
          <td>{{ account.name }}</td><td>{{ account.have }}</td><td>{{ target.need }}</td><td>{{ account.gap }}</td>
          <td><span class="tag" :class="account.gap === 0 ? 'ok' : 'warn'">{{ account.gap === 0 ? "可合成" : "未达合成" }}</span></td>
        </tr></tbody>
      </table>
      <p class="page-sub" style="margin-bottom:0">寄养/祈愿缺口按“合成需求 - 当前持有”计算；可与寮友或好友按缺口数量互换。</p>
    </div>

    <div class="card">
      <div class="page-head" style="margin-bottom:8px">
        <div><h3 style="margin:0">全部碎片</h3><p class="page-sub">点击任意行可切换到该式神的角色对比。</p></div>
        <div style="display:flex; gap:8px; flex-wrap:wrap">
          <select v-model="rarity" class="input"><option value="">全部稀有度</option><option v-for="item in ['UR','SP','SSR','SR','R']" :key="item" :value="item">{{ item }}</option></select>
          <input v-model="q" class="input" placeholder="搜索式神" />
        </div>
      </div>
      <div style="display:flex; gap:12px; margin-bottom:8px">
        <span class="tag gray">未达合成 {{ needMore }}</span>
        <span class="tag ok">可合成 {{ craftable }}</span>
      </div>
      <p v-if="busy" class="empty">正在读取碎片数据…</p>
      <p v-else-if="!filtered.length" class="empty">没有匹配的碎片记录</p>
      <table v-else class="tbl">
        <thead><tr><th>式神</th><th>稀有度</th><th>来源</th><th>持有 / 需求</th><th>进度</th><th>操作</th></tr></thead>
        <tbody><tr v-for="item in filtered" :key="`${item.shikigami}-${item.rarity}-${item.from || ''}`" style="cursor:pointer" @click="choose(item)">
          <td><span v-if="avatars[item.shikigami]" class="frag-avatar frag-avatar-sm"><img :src="avatars[item.shikigami]" :alt="item.shikigami" loading="lazy" /></span><b>{{ item.shikigami }}</b></td><td>{{ item.rarity }}</td><td>{{ item.from || (overview ? "多角色汇总" : "本角色") }}</td>
          <td>{{ item.have }} / {{ item.need }}</td>
          <td><div class="progress" style="min-width:90px"><div class="bar" :style="{ width: `${Math.min(100, item.need ? item.have / item.need * 100 : 0)}%` }"></div></div></td>
          <td><button class="btn" style="padding:3px 8px" @click.stop="choose(item)">对比</button></td>
        </tr></tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.frag-avatar { display:inline-block; width:48px; height:48px; border-radius:8px; object-fit:cover; background:var(--soft); }
.frag-avatar-sm { width:28px; height:28px; border-radius:5px; vertical-align:middle; margin-right:8px; }
.frag-avatar-sm img { width:100%; height:100%; object-fit:cover; border-radius:5px; }
</style>
