<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import Icon from "../components/Icon.vue";
import CharacterPicker from "../components/CharacterPicker.vue";
import SoulComputations from "../components/SoulComputations.vue";
import { engineRequest } from "../api";
import { current, fmt } from "../store";
import type { Soul, SoulStats } from "../types";

const tabs = ["御魂库存", "一速御魂", "PVE 面板", "契灵分析", "头尾分析", "御魂雷达", "评分标准"] as const;
type Tab = (typeof tabs)[number];
const tab = ref<Tab>("御魂库存");

const stats = ref<SoulStats | null>(null);

// ---- 库存 ----
const inv = ref<Soul[]>([]);
const invTotal = ref(0);
const inventoryTotal = ref(0);
const discardedTotal = ref(0);
const review = ref<"inventory" | "discarded">("inventory");
const checked = ref<string[]>([]);
const notice = ref("");
const more = ref(false);
const defaultFilters = { slot: 0, main_attr: "", set_name: "", sub_attr: [] as string[], star: 0,
  min_level: 0, max_level: 15, locked: "", enhanced_only: false, sort: "score", sort_attr: "" };
const filters = ref({ ...defaultFilters });
const applied = ref({ ...defaultFilters });
type InventoryFilters = typeof filters.value;
type FilterPreset = { name: string; filters: InventoryFilters };
const presetStorage = "yinyangdai.soul-filter-presets.v1";
const presets = ref<FilterPreset[]>(loadPresets());
const presetName = ref("");
const presetStatus = ref("");
const offset = ref(0);
const PAGE = 40;
const detail = ref<Soul>();
const detailDialog = ref<HTMLDialogElement>();
const evaluation = ref<{ total: number; high_count?: number; weights?: Record<string, number>;
  counts?: Record<string, number>; category_counts?: Record<string, number>;
  aggregate_counts?: Record<string, number>; data_quality_counts?: Record<string, number>;
  average?: number; median?: number; approximate?: boolean; method?: string }>();
const equipPresets = ref<{ name: string; souls: { id: string }[] }[]>([]);
const detailPresets = computed(() => equipPresets.value.filter(p => p.souls.some(s => s.id === detail.value?.id)));
const attributeValue = (name: string, value: number | null | undefined, unit = "") =>
  value == null ? "—" : unit === "%" || name.includes("加成") || ["暴击", "暴击伤害", "效果命中", "效果抵抗"].includes(name)
    ? `${value.toFixed(2)}%` : fmt(value);
const advice: Record<string, string> = { keep: "建议保留", observe: "建议观察", recycle: "建议回收", stop: "建议停止", unmatched: "规则不适用" };
const categoryLabels: Record<string, string> = {
  new_embryo: "新胚子", conflict: "用途冲突", continue: "继续强化", stop: "停止培养", uncertain: "数据不足",
};
const dataQualityLabels: Record<string, string> = { complete: "完整", unknown: "未知" };
const attrTypeLabels: Record<string, string> = {
  hp_flat: "生命", attack_flat: "攻击", defense_flat: "防御", speed: "速度", hp_rate: "生命加成",
  attack_rate: "攻击加成", defense_rate: "防御加成", crit_rate: "暴击", crit_damage: "暴伤",
  effect_hit: "效果命中", effect_resist: "效果抵抗",
};
const contributionName = (type: string) => attrTypeLabels[type] ?? type;
const contributionSign = (value: number) => (value >= 0 ? "+" : "");
const useDescription = (rec: string) => advice[rec] ?? rec;

function loadPresets(): FilterPreset[] {
  try {
    const data: unknown = JSON.parse(localStorage.getItem(presetStorage) ?? "[]");
    if (!Array.isArray(data)) return [];
    return data.filter((entry): entry is FilterPreset => {
      const saved = entry?.filters;
      return typeof entry?.name === "string" && entry.name.trim().length > 0 && !!saved
        && Number.isInteger(saved.slot) && saved.slot >= 0 && saved.slot <= 6
        && typeof saved.main_attr === "string" && typeof saved.set_name === "string"
        && typeof saved.enhanced_only === "boolean" && ["score", "level", "speed", "captured_at"].includes(saved.sort);
    }).map(({ name, filters }) => ({ name, filters: { ...defaultFilters, ...filters,
      sub_attr: Array.isArray(filters.sub_attr) ? filters.sub_attr.filter((item) => typeof item === "string") : [],
    } }));
  } catch {
    return [];
  }
}

function writePresets(next: FilterPreset[], status: string) {
  try {
    localStorage.setItem(presetStorage, JSON.stringify(next));
    presets.value = next;
    presetStatus.value = status;
  } catch {
    presetStatus.value = "无法保存到本机，请检查调试窗口的存储权限。";
  }
}

function usePreset(event: Event) {
  const name = (event.target as HTMLSelectElement).value;
  presetName.value = name;
  const selected = presets.value.find((entry) => entry.name === name);
  if (!selected) return;
  filters.value = { ...selected.filters, sub_attr: [...selected.filters.sub_attr] };
  presetStatus.value = `已应用「${name}」。`;
  void applyFilters();
}

function savePreset() {
  const name = presetName.value.trim();
  if (!name) return;
  writePresets([...presets.value.filter((entry) => entry.name !== name),
    { name, filters: { ...filters.value, sub_attr: [...filters.value.sub_attr] } }],
    `已保存「${name}」。`);
  presetName.value = name;
}

function removePreset() {
  const name = presetName.value.trim();
  writePresets(presets.value.filter((entry) => entry.name !== name), `已删除「${name}」。`);
}

let inventoryRequest = 0;
async function loadInv() {
  const request = ++inventoryRequest;
  const f = applied.value;
  const q = new URLSearchParams({ sort: f.sort, review: review.value, evaluate: String(!!evaluation.value),
    limit: String(PAGE), offset: String(offset.value) });
  if (f.slot) q.set("slot", String(f.slot));
  if (f.main_attr) q.set("main_attr", f.main_attr);
  if (f.set_name) q.set("set_name", f.set_name);
  if (f.star) q.set("star", String(f.star));
  if (f.min_level > 0) q.set("min_level", String(f.min_level));
  if (f.max_level < 15) q.set("max_level", String(f.max_level));
  if (f.locked) q.set("locked", f.locked);
  if (f.sort_attr) q.set("sort_attr", f.sort_attr);
  if (f.enhanced_only) q.set("enhanced_only", "true");
  f.sub_attr.forEach((value) => q.append("sub_attr", value));
  try {
    const result = await engineRequest<{ total: number; inventory_total: number; discarded_total: number; items: Soul[] }>("GET", `/souls/inventory?${q}`);
    if (request !== inventoryRequest) return;
    inv.value = result.items;
    invTotal.value = result.total;
    inventoryTotal.value = result.inventory_total ?? result.total;
    discardedTotal.value = result.discarded_total ?? 0;
  } catch (reason) {
    if (request === inventoryRequest) notice.value = reason instanceof Error ? reason.message : String(reason);
  }
}

async function applyFilters() {
  notice.value = "";
  if (filters.value.min_level > filters.value.max_level) {
    notice.value = "最低强化等级不能超过最高等级。";
    return;
  }
  applied.value = { ...filters.value, sub_attr: [...filters.value.sub_attr] };
  await pageTo(0);
}

async function pageTo(next: number) {
  checked.value = [];
  offset.value = next;
  await loadInv();
}

async function changeReview(next: typeof review.value) {
  review.value = next;
  await pageTo(0);
}

async function markReview() {
  if (!checked.value.length) return;
  try {
    await engineRequest("POST", "/souls/local-review", { ids: checked.value, discarded: review.value === "inventory" });
    checked.value = [];
    offset.value = 0;
    if (evaluation.value) await calculateScores();
    else await loadInv();
  } catch (reason) {
    notice.value = reason instanceof Error ? reason.message : String(reason);
  }
}

function showDetail(row: Soul) {
  detail.value = row;
  detailDialog.value?.showModal();
}

function exportPage() {
  const csvCell = (value: string | number) => {
    const text = typeof value === "string" && /^[\s]*[=+\-@]/.test(value) ? "'" + value : String(value);
    return '"' + text.replaceAll('"', '""') + '"';
  };
  const rows = [["套装", "号位", "星级", "强化", "主属性", "副属性", "本地评分", "聚合建议", "类别"],
    ...inv.value.map((row) => [row.set, row.slot, row.star, row.level,
      `${row.main_attr} ${row.main_value ?? ""}`,
      row.sub_attrs.map(([name, value, unit]) => `${name} ${value}${unit}`).join(" / "),
      evaluation.value ? row.score : "", evaluation.value ? (row.aggregateRecommendation ?? "") : "",
      evaluation.value ? (categoryLabels[row.category ?? ""] ?? row.category ?? "") : ""])];
  const url = URL.createObjectURL(new Blob(["\uFEFF", rows.map((row) => row.map(csvCell).join(",")).join("\r\n")],
    { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "阴阳代-御魂筛选结果.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const filterOptions = ref({ sets: [] as string[], main_attrs: [] as string[], sub_attrs: [] as string[] });
const mainAttrs = computed(() => [...new Set([...filterOptions.value.main_attrs, filters.value.main_attr])].filter(Boolean));
const soulSets = computed(() => [...new Set([...filterOptions.value.sets, filters.value.set_name])].filter(Boolean));

const standards = ref<{ id: string; name: string; desc: string; builtin: boolean; title?: string; description?: string }[]>([]);
const activeStd = ref("");
const scoring = ref(false);

async function activate(id: string) {
  await engineRequest("POST", "/souls/score-standards/activate", { id });
  activeStd.value = id;
  evaluation.value = undefined;
  await loadInv();
}

async function calculateScores() {
  scoring.value = true;
  notice.value = "";
  try {
    evaluation.value = await engineRequest("GET", "/souls/evaluation");
    await loadInv();
  } catch (reason) {
    notice.value = reason instanceof Error ? reason.message : String(reason);
  } finally {
    scoring.value = false;
  }
}

onMounted(async () => {
  const [summary, options, rules] = await Promise.all([
    engineRequest<SoulStats>("GET", "/souls/stats"),
    engineRequest<typeof filterOptions.value>("GET", "/souls/filter-options"),
    engineRequest<{ standards: typeof standards.value; active: string }>("GET", "/souls/score-standards"),
    loadInv(),
  ]);
  stats.value = summary;
  filterOptions.value = { ...filterOptions.value, ...options };
  standards.value = rules.standards.map(r => ({ ...r, name: r.name || r.title || r.id, desc: r.desc || r.description || "内置评分标准，使用内置精确评分算法（规则准入、标准评分、成长分、用途评估与聚合建议）" }));
  activeStd.value = rules.active;
  equipPresets.value = (await engineRequest<{ items: typeof equipPresets.value }>("GET", "/profile/equip-presets")).items;
});
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="page-title">御魂分析</div>
        <div class="page-sub">当前角色的御魂、六件配装与术印查询</div>
      </div>
      <CharacterPicker />
    </div>

    <div class="pill-tabs" style="margin-bottom: 16px">
      <button v-for="t in tabs" :key="t" type="button" class="pill"
        :class="{ active: tab === t }" @click="tab = t">{{ t }}</button>
    </div>

    <div v-if="current?.demo" class="banner warn" style="margin-bottom: 16px">
      <Icon name="help" :size="16" />
      <span>当前显示本地演示御魂库存。</span>
    </div>

    <p v-if="notice" class="banner warn" role="status">{{ notice }}</p>
    <div v-if="tab === '御魂库存' && stats" class="grid-2" style="--g: 150px; margin-bottom: 16px">
      <div class="stat"><div class="value">{{ fmt(stats.total) }}</div><div class="hint">御魂总数</div></div>
      <div class="stat"><div class="value">{{ fmt(stats.six_star) }}</div><div class="hint">六星御魂</div></div>
      <div class="stat"><div class="value">{{ fmt(stats.enhanced15) }}</div><div class="hint">强化 +15</div></div>
      <div class="stat"><div class="value">{{ fmt(stats.baby) }}</div><div class="hint">0 强化胚子</div></div>
    </div>

    <!-- 御魂库存 -->
    <div v-if="tab === '御魂库存'" class="card">
      <div class="inventory-actions">
        <label>评分标准
          <select :value="activeStd" class="input" :disabled="scoring" @change="activate(($event.target as HTMLSelectElement).value)">
            <option v-for="standard in standards" :key="standard.id" :value="standard.id">{{ standard.name }}</option>
          </select>
        </label>
        <button type="button" class="btn primary" :disabled="scoring" @click="calculateScores">
          {{ scoring ? "计算中…" : "计算库存评分" }}
        </button>
        <span v-if="evaluation" class="page-sub">已分析 {{ fmt(evaluation.total) }} 枚<span v-if="evaluation.counts"> · 保留 {{ evaluation.counts.keep ?? 0 }} · 观察 {{ evaluation.counts.observe ?? 0 }} · 回收建议 {{ evaluation.counts.recycle ?? 0 }} · 停止 {{ evaluation.counts.stop ?? 0 }}</span><span v-else> · 20 分及以上 {{ fmt(evaluation.high_count) }} 枚</span></span>
      </div>
      <details v-if="evaluation" class="score-info">
        <summary>查看评分说明（内置精确评分算法）</summary>
        <p class="page-sub">{{ evaluation.method }}。未命中的御魂仍可能具有其他搭配价值；本地评分不会自动弃置御魂。</p>
        <p v-if="evaluation.category_counts" class="page-sub">
          类别：{{ Object.entries(evaluation.category_counts).map(([key, count]) => `${categoryLabels[key] ?? key} ${count}`).join(" · ") }}
        </p>
        <p v-if="evaluation.data_quality_counts" class="page-sub">
          数据质量：{{ Object.entries(evaluation.data_quality_counts).map(([key, count]) => `${dataQualityLabels[key] ?? key} ${count}`).join(" · ") }}
        </p>
        <p v-if="evaluation.weights" class="page-sub">{{ Object.entries(evaluation.weights).map(([attr, weight]) => `${attr} × ${weight}`).join(" · ") }}</p>
      </details>
      <form class="filter-presets" @submit.prevent="savePreset">
        <select class="input" aria-label="应用筛选预设" :value="presetName" @change="usePreset">
          <option value="">筛选预设</option>
          <option v-for="preset in presets" :key="preset.name" :value="preset.name">{{ preset.name }}</option>
        </select>
        <input class="input" v-model="presetName" maxlength="40" placeholder="预设名称" aria-label="预设名称" />
        <button type="submit" class="btn" :disabled="!presetName.trim()">
          {{ presets.some((preset) => preset.name === presetName.trim()) ? "更新预设" : "保存当前筛选" }}
        </button>
        <button type="button" class="btn" :disabled="!presets.some((preset) => preset.name === presetName.trim())" @click="removePreset">删除预设</button>
        <span v-if="presetStatus" class="preset-status" role="status">{{ presetStatus }}</span>
      </form>
      <form class="inventory-filters" @submit.prevent="applyFilters">
        <select class="input" aria-label="号位" v-model.number="filters.slot">
          <option :value="0">全部号位</option>
          <option v-for="i in 6" :key="i" :value="i">{{ i }} 号位</option>
        </select>
        <select class="input" aria-label="主属性" v-model="filters.main_attr">
          <option value="">全部主属性</option>
          <option v-for="m in mainAttrs" :key="m" :value="m">{{ m }}</option>
        </select>
        <select class="input" aria-label="套装" v-model="filters.set_name">
          <option value="">全部套装</option>
          <option v-for="s in soulSets" :key="s" :value="s">{{ s }}</option>
        </select>
        <select class="input" aria-label="排序" v-model="filters.sort">
          <option value="score">按评分</option>
          <option value="level">按强化等级</option>
          <option value="speed">按副速度</option>
          <option value="captured_at">按采集时间</option>
        </select>
        <button type="button" class="btn" :aria-expanded="more" @click="more = !more">更多筛选</button>
        <button type="submit" class="btn primary">应用筛选</button>
        <fieldset v-show="more" class="more-filters">
          <legend>高级筛选</legend>
          <label>星级 <select v-model.number="filters.star" class="input"><option :value="0">全部</option><option v-for="i in 6" :key="i" :value="i">{{ i }} 星</option></select></label>
          <label>最低强化 <input v-model.number="filters.min_level" class="input" type="number" min="0" max="15" required /></label>
          <label>最高强化 <input v-model.number="filters.max_level" class="input" type="number" min="0" max="15" required /></label>
          <label><input type="checkbox" v-model="filters.enhanced_only" /> 仅满强化</label>
          <label>锁定状态 <select v-model="filters.locked" class="input"><option value="">全部</option><option value="true">已锁定</option><option value="false">未锁定</option></select></label>
          <label>按属性总值排序 <select v-model="filters.sort_attr" class="input"><option value="">不限</option><option v-for="attr in [...new Set([...mainAttrs, ...filterOptions.sub_attrs])]" :key="attr">{{ attr }}</option></select></label>
          <div class="sub-attribute-filters">
            <span>须包含全部勾选的副属性</span>
            <label v-for="attr in filterOptions.sub_attrs" :key="attr"><input v-model="filters.sub_attr" type="checkbox" :value="attr" /> {{ attr }}</label>
          </div>
        </fieldset>
      </form>

      <div class="inventory-actions review-actions">
        <button class="btn" type="button" :class="{ primary: review === 'inventory' }" @click="changeReview('inventory')">库存</button>
        <button class="btn" type="button" :class="{ primary: review === 'discarded' }" @click="changeReview('discarded')">本地弃置 {{ discardedTotal }}</button>
        <button class="btn" type="button" :disabled="!checked.length" @click="markReview">{{ review === "discarded" ? "恢复所选" : "本地弃置所选" }}</button>
        <button class="btn" type="button" :disabled="!inv.length" @click="exportPage">导出本页 CSV</button>
      </div>
      <table class="tbl inventory-table">
        <thead>
          <tr>
            <th>选中</th><th>套装</th><th>号位</th><th>星级</th><th>强化</th><th>主属性</th><th>副属性</th><th>评分</th><th>状态</th><th>详情</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="s in inv" :key="s.id">
            <td><input v-model="checked" type="checkbox" :value="s.id" :aria-label="`选择 ${s.set} ${s.slot} 号位`" /></td>
            <td style="font-weight: 600">{{ s.set }}</td>
            <td>{{ s.slot }}</td>
            <td>{{ s.star }}</td>
            <td>+{{ s.level }}</td>
             <td>{{ s.main_attr }} {{ attributeValue(s.main_attr, s.main_value) }}</td>
            <td style="font-size: 12.5px; color: var(--ink-2)">
              <span v-for="(a, i) in s.sub_attrs" :key="i" style="margin-right: 10px; white-space: nowrap">
                 {{ a[0] }} +{{ attributeValue(a[0], a[1], a[2]) }}
              </span>
            </td>
             <td>
              <b>{{ evaluation && s.recommendation !== 'unmatched' ? fmt(s.score) : '—' }}</b>
              <small v-if="evaluation && s.recommendation" style="display: block">{{ advice[s.recommendation] ?? s.recommendation }}</small>
              <small v-if="evaluation && s.aggregateRecommendation" class="page-sub" style="display: block">聚合：{{ advice[s.aggregateRecommendation] ?? s.aggregateRecommendation }}</small>
            </td>
            <td>
              <span v-if="s.enhanced" class="tag ok">满强化</span>
              <span v-else-if="s.is_baby" class="tag gray">胚子</span>
              <span v-else class="tag warn">+{{ s.level }}</span>
              <span v-if="s.locked_in_source" class="tag gray source-label">锁定</span>
              <span v-if="s.equipped_state" class="tag gray source-label">{{ s.equipped_state }}</span>
            </td>
            <td><button type="button" class="btn table-action" @click="showDetail(s)">详情</button></td>
          </tr>
        </tbody>
      </table>
      <div v-if="!inv.length" class="empty">没有符合筛选条件的御魂</div>

      <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 14px">
        <span style="color: var(--ink-3); font-size: 13px">共 {{ fmt(invTotal) }} 条 · 总库存 {{ fmt(inventoryTotal) }}</span>
        <div style="display: flex; gap: 8px">
          <button class="btn" :disabled="offset === 0" @click="pageTo(Math.max(0, offset - PAGE))">上一页</button>
          <span style="line-height: 32px; font-size: 13px; color: var(--ink-2)">
            {{ Math.floor(offset / PAGE) + 1 }} / {{ Math.max(1, Math.ceil(invTotal / PAGE)) }}</span>
          <button class="btn" :disabled="offset + PAGE >= invTotal" @click="pageTo(offset + PAGE)">下一页</button>
        </div>
      </div>
      <dialog ref="detailDialog" class="soul-detail">
        <template v-if="detail">
          <div class="inventory-actions">
            <h3>{{ detail.set }} · {{ detail.slot }} 号位 · {{ detail.star }} 星 +{{ detail.level }}</h3>
            <button type="button" class="btn" @click="detailDialog?.close()">关闭</button>
          </div>
           <div class="kv"><span>主属性</span><b>{{ detail.main_attr }} {{ attributeValue(detail.main_attr, detail.main_value) }}</b></div>
          <div v-if="detail.initial_substat_count != null" class="kv"><span>初始副属性条数</span><b>{{ detail.initial_substat_count }}</b></div>
          <div v-for="([name, value, unit], index) in detail.sub_attrs" :key="index" class="kv">
            <span>{{ name }} <small v-if="detail.sub_attr_details?.[index]?.fixed">固有属性</small></span>
             <b>+{{ attributeValue(name, value, unit) }}</b>
            <template v-for="info in [detail.sub_attr_details?.[index]]" :key="index">
              <small v-if="info && !info.fixed && info.enhancement_count != null">
                 强化 {{ info.enhancement_count }} 次 · 平均 {{ attributeValue(name, value / (info.enhancement_count + 1), unit) }} / 手
              </small>
            </template>
          </div>
           <template v-if="evaluation">
             <h4>内置精确评估</h4>
             <div v-if="detail.standardScore" class="kv">
               <span>标准评分</span>
               <b>{{ fmt(detail.standardScore.score) }} 分</b>
             </div>
             <p v-if="detail.standardScore" class="page-sub" style="margin-top: 0">
               {{ detail.standardScore.matchedRuleName }}（{{ detail.standardScore.matchedRuleId }}）<br />
               {{ detail.standardScore.formula }}
             </p>
             <div v-if="detail.standardScore?.contributions?.length" class="soul-detail-list">
               <div v-for="(c, i) in detail.standardScore.contributions" :key="i" class="soul-detail-row">
                 <span>{{ c.attributeName }}（{{ c.kind === "core" ? "核心" : "一般" }}）</span>
                 <b>{{ c.baseWeight }} {{ contributionSign(c.enhancementCount) }}{{ c.enhancementCount }}×{{ c.enhancementWeight }} = {{ c.contribution }}</b>
               </div>
             </div>
             <div v-if="detail.aggregateRecommendation" class="kv">
               <span>聚合建议</span>
               <b>{{ advice[detail.aggregateRecommendation] ?? detail.aggregateRecommendation }}（{{ detail.aggregateRecommendation }}）</b>
             </div>
             <div v-if="detail.category" class="kv">
               <span>分类 / 数据质量</span>
               <b>{{ categoryLabels[detail.category] ?? detail.category }}（{{ detail.category }}） / {{ dataQualityLabels[detail.data_quality ?? ""] ?? detail.data_quality }}</b>
             </div>
             <div v-if="detail.composite_score != null" class="kv">
               <span>综合评分（7 项用途最高）</span>
               <b>{{ fmt(detail.composite_score) }}</b>
             </div>
             <p v-if="detail.reason_summary" class="page-sub">{{ detail.reason_summary }}</p>
             <p v-if="detail.aggregateDetail" class="page-sub">{{ detail.aggregateDetail }}</p>
             <div v-if="detail.admission" class="soul-detail-block">
               <b>启用规则准入：{{ detail.admission.admitted ? "命中" : "未命中" }}</b>
               <div v-if="detail.admission.rules?.length" class="page-sub">
                 命中规则：
                 <span v-for="(rule, i) in detail.admission.rules" :key="i">{{ i ? "；" : "" }}{{ rule[1] }}（{{ rule[0] }}）</span>
               </div>
               <div v-if="detail.admission.candidateUses?.length" class="page-sub">
                 候选用途：{{ detail.admission.candidateUses.join("、") }}
               </div>
             </div>
             <div v-if="detail.uses?.length" class="soul-detail-block">
               <b>7 项固定用途评估</b>
               <div v-for="use in detail.uses" :key="use.useId" class="use-card">
                 <div class="use-head">
                   <span>{{ use.title }}</span>
                   <b>{{ fmt(use.score) }} 分 · {{ useDescription(use.recommendation) }}</b>
                 </div>
                 <div class="page-sub">
                   原始分 {{ use.rawScore.toFixed(4) }} · 有效成长 {{ use.effectiveGrowthCount ?? "未知" }} · 歪点 {{ use.crookedPoints }}
                   · 下一节点 {{ use.nextCheckpoint ?? "已满/无" }} · 剩余上限 {{ fmt(use.remainingUpperBound) }}
                 </div>
                 <div class="page-sub">
                   <span v-for="c in use.attributeContributions" :key="c.attribute" style="margin-right: 8px">
                     {{ contributionName(c.attribute) }} {{ c.value.toFixed(4) }}×{{ c.weight.toFixed(3) }}={{ c.contribution.toFixed(4) }}
                   </span>
                 </div>
               </div>
             </div>
             <div v-if="detail.growthScores?.length" class="soul-detail-block">
               <b>副属性成长分</b>
               <div v-for="g in detail.growthScores" :key="g.attributeIndex" class="soul-detail-row">
                 <span>{{ contributionName(g.attributeType) }}</span>
                 <span v-if="g.score.status === 'scoreable'">
                   <b>{{ fmt(g.score.averageScore) }}</b>
                   <small class="page-sub"> 平均 {{ g.score.averageValue != null ? g.score.averageValue.toFixed(2) : "—" }}{{ g.score.averageUnit ?? "" }} · {{ g.score.handCount }} 手 · 总 {{ fmt(g.score.totalScore) }}</small>
                 </span>
                 <span v-else class="page-sub">不可评分：{{ g.score.reason }}</span>
               </div>
             </div>
           </template>
           <h4>装备预设成员关系</h4>
           <p>{{ detailPresets.map(p => p.name).join('、') || '未出现在已读取的装备预设中' }}</p>
           <p class="page-sub">仅表示该御魂被预设引用，不代表当前装备在式神身上。</p>
        </template>
      </dialog>
    </div>

    <SoulComputations v-else-if="tab !== '评分标准'" :key="tab" :mode="tab" :sets="soulSets" />

    <!-- 评分标准 -->
    <div v-else class="card">
      <h3>御魂评分标准</h3>
      <div style="color: var(--ink-3); font-size: 13px; margin: 8px 0 16px">
        选择标准后，可在库存页按内置精确评分算法计算规则贡献、成长分、用途评估与聚合建议。
      </div>
      <div
        v-for="st in standards"
        :key="st.id"
        class="task-row"
        style="display: flex; align-items: center; gap: 14px; padding: 14px 12px; border-radius: 10px; cursor: pointer"
        :style="activeStd === st.id ? 'background:var(--accent-soft); outline:1.5px solid var(--accent)' : ''"
        @click="activate(st.id)"
      >
        <span class="check" :class="{ on: activeStd === st.id }">{{ activeStd === st.id ? "✓" : "" }}</span>
        <div style="flex: 1">
          <div style="font-weight: 700">{{ st.name }}</div>
          <div style="color: var(--ink-3); font-size: 12.5px; margin-top: 3px">{{ st.desc }}</div>
        </div>
        <span class="tag" :class="st.builtin ? 'gray' : 'ok'">{{ st.builtin ? "内置" : "自定义" }}</span>
        <span v-if="activeStd === st.id" class="tag ok">使用中</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.filter-presets {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 14px;
}
.filter-presets .input { width: min(175px, 100%); }
.preset-status { color: var(--ink-2); font-size: 13px; }
.inventory-table td:not(:nth-child(7)) { white-space: nowrap; }
.inventory-actions, .inventory-filters {
  display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 12px;
}
.inventory-actions label, .more-filters label { display: inline-flex; align-items: center; gap: 6px; }
.more-filters {
  flex: 1 0 100%; display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px;
  padding: 9px 12px; border: 1px solid var(--line); border-radius: 9px;
}
.more-filters input[type="number"] { width: 70px; }
.sub-attribute-filters { flex: 1 0 100%; display: flex; flex-wrap: wrap; gap: 6px 12px; }
.sub-attribute-filters span { flex-basis: 100%; color: var(--ink-3); font-size: 12px; }
.review-actions { margin-top: 9px; border-top: 1px solid var(--line); padding-top: 9px; }
.score-info { margin-bottom: 12px; color: var(--ink-2); }
.score-info summary { cursor: pointer; }
.table-action { min-height: 28px; padding: 3px 7px; font-size: 12px; }
.source-label { margin: 1px 2px; }
.soul-detail { margin: auto; width: min(680px, 94vw); max-height: 88vh; overflow: auto; padding: 18px; border: 1px solid var(--line);
  border-radius: var(--radius); color: var(--ink); background: var(--card); }
.soul-detail::backdrop { background: rgba(20, 40, 33, .32); }
.soul-detail h3 { margin: 0; flex: 1; }
.soul-detail h4 { margin: 14px 0 6px; }
.soul-detail-block { margin-top: 10px; }
.soul-detail-list { margin-top: 4px; }
.soul-detail-row { display: flex; justify-content: space-between; gap: 12px; padding: 3px 0; font-size: 13px; }
.use-card { border: 1px solid var(--line); border-radius: 8px; padding: 8px 10px; margin-top: 6px; }
.use-head { display: flex; justify-content: space-between; gap: 10px; font-size: 13px; }
</style>
