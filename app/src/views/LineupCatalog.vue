<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { assetUrl, engineRequest } from "../api";

type TagOption = { id: string; label: string };
type TagGroup = { id: string; label: string; multiple?: boolean; options: TagOption[] };
type Category = { id: string; label?: string; title?: string; position?: number };
type Entry = {
  id: string; title: string; categoryId: string;
  difficulty?: { stars?: number; label?: string; displayLabel?: string; scaleMaximum?: number };
  schemeCode?: string; compositionText?: string; notes?: string;
  curator?: string; originalAuthor?: string; authorUrl?: string;
  tagIds?: string[]; configurationComplete?: boolean;
  source?: { title?: string; url?: string; compiler?: string };
};
type LineupDoc = { categories: Category[]; tagGroups: TagGroup[]; entries: Entry[]; revision?: number; published_at?: string; total?: number };

const doc = ref<LineupDoc | null>(null);
const roster = ref<{ name: string; rarity: string; avatar: string }[]>([]);
const category = ref("");
const q = ref("");
const config = ref("all");
const incompleteFirst = ref(true);
const busy = ref(false);
const error = ref("");
const selected = ref<Entry | null>(null);
const copied = ref("");
const page = ref(1);
const pageSize = 24;
const filters = reactive<Record<string, string>>({ gameplay: "", difficulty: "", investment: "", operation: "", purpose: "", requirements: "" });
// 隐藏版本活动相关分类与阵容。
const hiddenCategoryIds = new Set(["event"]);

const tagLabel = computed(() => {
  const map = new Map<string, string>();
  for (const group of doc.value?.tagGroups || []) for (const option of group.options) map.set(option.id, option.label);
  return map;
});
const filterGroups = computed(() => (doc.value?.tagGroups || []).filter((group) =>
  ["gameplay", "difficulty", "investment", "operation", "purpose", "requirements"].includes(group.id)));
const entries = computed(() => {
  const needle = q.value.trim().toLowerCase();
  const activeTags = Object.values(filters).filter(Boolean);
  const rows = (doc.value?.entries || []).filter((entry) => {
    if (hiddenCategoryIds.has(entry.categoryId)) return false;
    if (category.value && entry.categoryId !== category.value) return false;
    if (config.value === "complete" && !entry.configurationComplete) return false;
    if (config.value === "incomplete" && entry.configurationComplete) return false;
    if (activeTags.some((tag) => !(entry.tagIds || []).includes(tag))) return false;
    if (!needle) return true;
    return [entry.title, entry.compositionText, entry.notes, entry.curator, entry.originalAuthor,
      ...(entry.tagIds || []).map((tag) => tagLabel.value.get(tag) || "")].join(" ").toLowerCase().includes(needle);
  });
  return [...rows].sort((a, b) => {
    if (incompleteFirst.value && Boolean(a.configurationComplete) !== Boolean(b.configurationComplete)) {
      return a.configurationComplete ? 1 : -1;
    }
    return (a.difficulty?.stars || 0) - (b.difficulty?.stars || 0) || a.title.localeCompare(b.title, "zh-CN");
  });
});
const categories = computed(() => (doc.value?.categories || [])
  .filter((item) => !hiddenCategoryIds.has(item.id))
  .map((item) => ({
    ...item,
    label: item.label || item.title || item.id,
  })));
const totalEntries = computed(() => (doc.value?.entries || [])
  .filter((entry) => !hiddenCategoryIds.has(entry.categoryId)).length);
const totalPages = computed(() => Math.max(1, Math.ceil(entries.value.length / pageSize)));
const paged = computed(() => entries.value.slice((page.value - 1) * pageSize, page.value * pageSize));
watch([category, q, config, incompleteFirst, () => Object.values(filters).join("|")], () => { page.value = 1; });
watch(totalPages, (value) => { if (page.value > value) page.value = value; });

async function load() {
  busy.value = true;
  error.value = "";
  try {
    const [document, catalog] = await Promise.all([
      engineRequest<LineupDoc>("GET", "/catalog/lineups"),
      engineRequest<{ items: { name: string; rarity: string; avatar: string }[] }>("GET", "/catalog/shikigami").catch(() => ({ items: [] })),
    ]);
    doc.value = document;
    roster.value = (catalog.items || []).filter((item) => item.avatar)
      .map((item) => ({ ...item, avatar: assetUrl(item.avatar) }));
  } catch (err) {
    error.value = String((err as Error)?.message || err);
  } finally {
    busy.value = false;
  }
}

function resolveMember(label: string) {
  const token = label.trim().replace(/^sp/i, "SP");
  const exact = roster.value.find((item) => item.name === token);
  if (exact) return exact;
  const prefixed = /^(SP|SSR|SR|R|UR)(.+)$/.exec(token);
  if (prefixed) {
    const candidates = roster.value.filter((item) => item.rarity === prefixed[1] && item.name.includes(prefixed[2]));
    if (candidates.length === 1) return candidates[0];
  }
  const contains = roster.value.filter((item) => item.name.includes(token));
  return contains.length === 1 ? contains[0] : null;
}
function memberChips(entry: Entry) {
  return (entry.compositionText || "").split(/[+＋、/]/).map((part) => part.trim()).filter(Boolean)
    .map((label) => ({ label, avatar: resolveMember(label)?.avatar || "" }));
}
function resetFilters() {
  category.value = "";
  q.value = "";
  config.value = "all";
  for (const key of Object.keys(filters)) filters[key] = "";
}
function difficultyTag(entry: Entry) {
  return entry.difficulty?.displayLabel || entry.difficulty?.label || "难度未标注";
}
async function copyCode(entry: Entry) {
  if (!entry.schemeCode) return;
  try {
    await navigator.clipboard.writeText(entry.schemeCode);
  } catch {
    const area = document.createElement("textarea");
    area.value = entry.schemeCode;
    document.body.appendChild(area);
    area.select();
    document.execCommand("copy");
    area.remove();
  }
  copied.value = entry.id;
  window.setTimeout(() => { if (copied.value === entry.id) copied.value = ""; }, 1800);
}
onMounted(load);
</script>

<template>
  <section>
    <header class="page-head">
      <div>
        <h2 class="page-title">阵容图鉴 / 阵容助手</h2>
        <p class="page-sub">按副本、难度、玩法和配置筛选真实阵容目录；配置不完整的卡片会优先展示难度信息。</p>
      </div>
      <button class="btn" :disabled="busy" @click="load">刷新目录</button>
    </header>

    <p v-if="error" class="banner warn">{{ error }}</p>

    <div class="card" style="margin-bottom:14px">
      <div class="pill-tabs" style="margin-bottom:10px">
        <button class="pill" :class="{ active: category === '' }" @click="category = ''">全部副本</button>
        <button v-for="item in categories" :key="item.id" class="pill" :class="{ active: category === item.id }" @click="category = item.id">{{ item.label }}</button>
      </div>
      <div style="display:flex; gap:10px; flex-wrap:wrap; align-items:end">
        <label style="flex:1; min-width:220px"><span class="page-sub">搜索</span><input v-model="q" class="input" style="width:100%" placeholder="阵容名、式神、作者或标签" /></label>
        <label v-for="group in filterGroups" :key="group.id" style="min-width:120px">
          <span class="page-sub">{{ group.label }}</span>
          <select v-model="filters[group.id]" class="input" style="width:100%">
            <option value="">全部</option>
            <option v-for="option in group.options" :key="option.id" :value="option.id">{{ option.label }}</option>
          </select>
        </label>
        <label style="min-width:130px"><span class="page-sub">配置</span>
          <select v-model="config" class="input" style="width:100%">
            <option value="all">全部</option><option value="complete">配置完整</option><option value="incomplete">配置不完整</option>
          </select>
        </label>
        <button class="btn" @click="resetFilters">清空筛选</button>
      </div>
      <div style="display:flex; justify-content:space-between; align-items:center; margin-top:12px">
        <label class="check"><input v-model="incompleteFirst" type="checkbox" /> 未完整配置优先（按难度）</label>
        <span class="tag gray">{{ entries.length }} / {{ totalEntries }} 套阵容 · 修订 {{ doc?.revision || "—" }}</span>
      </div>
    </div>

    <p v-if="busy" class="empty">正在读取阵容目录…</p>
    <p v-else-if="!entries.length" class="empty">没有符合筛选条件的阵容</p>
    <div v-else class="grid-2">
      <article v-for="entry in paged" :key="entry.id" class="card" style="display:flex; flex-direction:column; gap:8px">
        <div style="display:flex; justify-content:space-between; gap:10px; align-items:start">
          <div>
            <h3 style="margin:0 0 4px">{{ entry.title }}</h3>
            <p class="page-sub" style="margin:0">{{ categories.find((item) => item.id === entry.categoryId)?.label || entry.categoryId }}</p>
          </div>
          <span class="tag" :class="entry.configurationComplete ? 'ok' : 'warn'">{{ entry.configurationComplete ? "配置完整" : difficultyTag(entry) }}</span>
        </div>
        <p style="margin:0"><b>阵容：</b>{{ entry.compositionText || "未标注" }}</p>
        <div v-if="memberChips(entry).length" style="display:flex; gap:6px; flex-wrap:wrap">
          <span v-for="member in memberChips(entry)" :key="member.label" class="lineup-member">
            <img v-if="member.avatar" :src="member.avatar" :alt="member.label" loading="lazy" />
            <span>{{ member.label }}</span>
          </span>
        </div>
        <p v-if="entry.notes" class="page-sub" style="margin:0">{{ entry.notes }}</p>
        <div style="display:flex; gap:5px; flex-wrap:wrap">
          <span v-for="tag in entry.tagIds || []" :key="tag" class="tag gray">{{ tagLabel.get(tag) || tag }}</span>
        </div>
        <div style="display:flex; gap:8px; align-items:center; margin-top:auto">
          <button class="btn" @click="selected = entry">详情</button>
          <button class="btn primary" :disabled="!entry.schemeCode" :title="entry.schemeCode ? '复制方案码' : '该阵容暂未提供方案码'" @click="copyCode(entry)">
            {{ copied === entry.id ? "已复制" : "复制方案码" }}
          </button>
          <span v-if="!entry.schemeCode" class="page-sub" style="margin:0">暂无方案码</span>
          <span style="flex:1"></span>
          <span class="page-sub" style="margin:0">{{ entry.curator || entry.originalAuthor || "" }}</span>
        </div>
      </article>
    </div>

    <div v-if="entries.length > pageSize" style="display:flex; justify-content:center; align-items:center; gap:10px; margin-top:14px">
      <button class="btn" :disabled="page <= 1" @click="page -= 1">上一页</button>
      <span class="page-sub" style="margin:0">第 {{ page }} / {{ totalPages }} 页 · 每页 {{ pageSize }} 套</span>
      <button class="btn" :disabled="page >= totalPages" @click="page += 1">下一页</button>
    </div>

    <div v-if="selected" class="modal-mask" @click.self="selected = null">
      <div class="card" style="max-width:760px; width:92%; max-height:86vh; overflow:auto">
        <div class="page-head" style="margin-bottom:8px">
          <div><h2 class="page-title">{{ selected.title }}</h2><p class="page-sub">{{ difficultyTag(selected) }} · {{ selected.compositionText }}</p></div>
          <button class="btn" @click="selected = null">关闭</button>
        </div>
        <div class="kv"><span>副本分类</span><b>{{ categories.find((item) => item.id === selected?.categoryId)?.label || "—" }}</b></div>
        <div class="kv"><span>配置状态</span><b>{{ selected.configurationComplete ? "资源标记完整" : "资源标记不完整" }}</b></div>
        <div class="kv"><span>作者</span><b>{{ selected.curator || selected.originalAuthor || "—" }}</b></div>
        <div style="display:flex; gap:6px; flex-wrap:wrap; margin:8px 0">
          <span v-for="member in memberChips(selected)" :key="member.label" class="lineup-member">
            <img v-if="member.avatar" :src="member.avatar" :alt="member.label" loading="lazy" />
            <span>{{ member.label }}</span>
          </span>
        </div>
        <p v-if="selected.notes"><b>备注：</b>{{ selected.notes }}</p>
        <div style="display:flex; gap:5px; flex-wrap:wrap; margin:8px 0">
          <span v-for="tag in selected.tagIds || []" :key="tag" class="tag gray">{{ tagLabel.get(tag) || tag }}</span>
        </div>
        <p class="page-sub">方案码</p>
        <pre style="white-space:pre-wrap; word-break:break-all; background:var(--soft); padding:10px; border-radius:8px">{{ selected.schemeCode || "该阵容暂无方案码" }}</pre>
        <p v-if="!selected.schemeCode" class="banner warn">未提供方案码，无法复制；请参考阵容组成与备注手动配置。</p>
        <div style="display:flex; gap:8px; margin-top:10px">
          <button class="btn primary" :disabled="!selected.schemeCode" @click="copyCode(selected)">{{ copied === selected.id ? "已复制" : "复制方案码" }}</button>
          <a v-if="selected.source?.url || selected.authorUrl" class="btn" :href="selected.source?.url || selected.authorUrl" target="_blank" rel="noreferrer">打开来源</a>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.lineup-member { display:inline-flex; align-items:center; gap:5px; padding:2px 8px 2px 3px; border:1px solid var(--line); border-radius:999px; background:var(--soft); font-size:12px; }
.lineup-member img { width:22px; height:22px; border-radius:50%; object-fit:cover; background:var(--card); }
</style>
