<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import CharacterPicker from "../components/CharacterPicker.vue";
import { engineRequest } from "../api";
import { fmt } from "../store";

type Panel = { attack?: number; speed?: number; critRate?: number; critDamage?: number; hp?: number; defense?: number };
type Owned = { count?: number; six_star?: number; max_star?: number; max_level?: number };
type Shikigami = { id: string; name: string; rarity: string; panel?: Panel; panel_level?: number; owned?: Owned };
type SpeedPanel = { speed: number; gap: number; unknown_main_count: number; loadout: { id: string; slot: number; set: string; bonus: number }[] };
type SetProgress = { set: string; count: number; enhanced: number; avg_score: number; slots: number[] };
type Soul = { id: string; set: string; slot: number; star: number; level: number; main_attr: string; main_value?: number; sub_attrs: [string, number, string][] };
type Plan = {
  attack: number; crit: number; crit_damage: number; speed: number; output: number;
  meets_targets: boolean; crit_gap: number; speed_gap: number; output_gap: number;
  attack_gap: number; crit_damage_gap: number; items: Soul[];
};
type Plans = { items: Plan[]; missing_slots: number[]; unknown_main_count: number };
type Upgrade = { item: Soul; replaces: Soul; rolls: string[]; output: number; gain: number; crit: number };
type Options = { four_sets: string[]; two_sets: string[]; boss_sets: string[] };

const mode = ref<"面板提升" | "一速配速" | "套装进度">("面板提升");
const shikigami = ref<Shikigami[]>([]);
const selectedId = ref("");
const speedBase = ref<number | string>(100);
const speedTarget = ref<number | string>(150);
const speedResult = ref<SpeedPanel | null>(null);
const progress = ref<SetProgress[]>([]);
const options = ref<Options>({ four_sets: [], two_sets: [], boss_sets: [] });
const plans = ref<Plans | null>(null);
const upgrades = ref<Upgrade[]>([]);
const busy = ref(false);
const error = ref("");
const source = reactive({
  base_attack: 4154, base_speed: 100, base_crit: 12, base_crit_damage: 150,
  min_attack: 0, min_speed: 0, min_crit: 100, min_crit_damage: 0, min_output: 0,
  four_set: "", two_set: "", enhanced_only: true,
});
const selected = computed(() => shikigami.value.find((item) => item.id === selectedId.value) || null);
const best = computed(() => plans.value?.items?.[0] || null);

function baseCrit(item: Shikigami) {
  const value = Number(item.panel?.critRate || 0);
  return Math.round((value <= 1 ? value * 100 : value) * 100) / 100;
}
function baseCritDamage(item: Shikigami) {
  const value = Number(item.panel?.critDamage || 0);
  return Math.round((value <= 1 ? 100 + value * 100 : value) * 100) / 100;
}
function applyShikigami() {
  const item = selected.value;
  if (!item?.panel) return;
  source.base_attack = Number(item.panel.attack || 0);
  source.base_speed = Number(item.panel.speed || 0);
  source.base_crit = baseCrit(item);
  source.base_crit_damage = baseCritDamage(item);
  speedBase.value = source.base_speed;
  plans.value = null;
  upgrades.value = [];
}
function subText(soul: Soul) {
  return (soul.sub_attrs || []).map(([name, value]) => `${name}+${value}`).join(" / ") || "—";
}
function gapText(label: string, value: number) {
  return value > 0 ? `${label}还差 ${fmt(value)}` : `${label}已达标`;
}
async function calculate() {
  busy.value = true;
  error.value = "";
  upgrades.value = [];
  try {
    plans.value = await engineRequest<Plans>("POST", "/souls/pve-plans", { ...source });
    if (source.four_set && source.two_set) await loadUpgrades();
  } catch (err) {
    error.value = String((err as Error)?.message || err);
  } finally {
    busy.value = false;
  }
}
async function loadUpgrades() {
  if (!source.four_set || !source.two_set) return;
  try {
    const query = new URLSearchParams({ four_set: source.four_set, two_set: source.two_set });
    const data = await engineRequest<{ items: Upgrade[] }>("GET", `/souls/pve-upgrades?${query}`);
    upgrades.value = data.items || [];
  } catch {
    upgrades.value = [];
  }
}
async function speedCalculate() {
  busy.value = true;
  try {
    speedResult.value = await engineRequest<SpeedPanel>("GET", `/souls/speed-panel?base_speed=${Number(speedBase.value)}&target=${Number(speedTarget.value)}`);
  } finally {
    busy.value = false;
  }
}
async function init() {
  busy.value = true;
  try {
    const [list, opts, sets] = await Promise.all([
      engineRequest<{ items: Shikigami[] }>("GET", "/catalog/shikigami"),
      engineRequest<Options>("GET", "/souls/pve-options"),
      engineRequest<{ items: SetProgress[] }>("GET", "/souls/pve-panel"),
    ]);
    shikigami.value = list.items || [];
    options.value = opts;
    progress.value = sets.items || [];
    const firstOwned = shikigami.value.find((item) => (item.owned?.count || 0) > 0 && item.panel);
    selectedId.value = (firstOwned || shikigami.value.find((item) => item.panel))?.id || "";
    applyShikigami();
  } catch (err) {
    error.value = String((err as Error)?.message || err);
  } finally {
    busy.value = false;
  }
}
onMounted(init);
</script>

<template>
  <section>
    <header class="page-head">
      <div>
        <h2 class="page-title">面板计算 / 提升</h2>
        <p class="page-sub">选择式神基础面板，输入目标属性与套装约束，计算当前最优方案、差距和强化候选。</p>
      </div>
      <CharacterPicker />
    </header>

    <div class="pill-tabs" style="margin-bottom:16px">
      <button v-for="item in (['面板提升', '一速配速', '套装进度'] as const)" :key="item" class="pill" :class="{ active: mode === item }" @click="mode = item">{{ item }}</button>
    </div>

    <p v-if="error" class="banner warn">{{ error }}</p>

    <template v-if="mode === '面板提升'">
      <div class="grid-2" style="--g:14px; align-items:start">
        <form class="card" @submit.prevent="calculate">
          <h3 style="margin-top:0">基础面板与目标</h3>
          <label style="display:block; margin-bottom:10px">
            <span class="page-sub">式神（含基础面板）</span>
            <select v-model="selectedId" class="input" style="width:100%" @change="applyShikigami">
              <option value="">请选择式神</option>
              <option v-for="item in shikigami" :key="item.id" :value="item.id">
                {{ item.name }} · {{ item.rarity }}{{ item.owned?.count ? ` · 已拥有 ${item.owned.count}` : "" }}
              </option>
            </select>
          </label>
          <p v-if="selected?.panel" class="page-sub" style="margin-top:-4px">
            基础攻击 {{ fmt(selected.panel.attack || 0) }} · 速度 {{ fmt(selected.panel.speed || 0) }} ·
            暴击 {{ baseCrit(selected) }}% · 爆伤 {{ baseCritDamage(selected) }}% · 等级 {{ selected.panel_level || "—" }}
          </p>
          <div class="grid-2" style="--g:8px">
            <label><span class="page-sub">基础攻击</span><input v-model.number="source.base_attack" class="input" style="width:100%" type="number" min="1" step="any" /></label>
            <label><span class="page-sub">基础速度</span><input v-model.number="source.base_speed" class="input" style="width:100%" type="number" min="0" step="any" /></label>
            <label><span class="page-sub">基础暴击 %</span><input v-model.number="source.base_crit" class="input" style="width:100%" type="number" min="0" max="100" step="any" /></label>
            <label><span class="page-sub">基础爆伤 %</span><input v-model.number="source.base_crit_damage" class="input" style="width:100%" type="number" min="100" step="any" /></label>
            <label><span class="page-sub">目标攻击</span><input v-model.number="source.min_attack" class="input" style="width:100%" type="number" min="0" step="any" /></label>
            <label><span class="page-sub">目标速度</span><input v-model.number="source.min_speed" class="input" style="width:100%" type="number" min="0" step="any" /></label>
            <label><span class="page-sub">目标暴击 %</span><input v-model.number="source.min_crit" class="input" style="width:100%" type="number" min="0" max="100" step="any" /></label>
            <label><span class="page-sub">目标爆伤 %</span><input v-model.number="source.min_crit_damage" class="input" style="width:100%" type="number" min="0" step="any" /></label>
            <label><span class="page-sub">目标面板伤害</span><input v-model.number="source.min_output" class="input" style="width:100%" type="number" min="0" step="any" /></label>
            <label><span class="page-sub">四件套约束</span>
              <select v-model="source.four_set" class="input" style="width:100%"><option value="">不限</option><option v-for="name in options.four_sets" :key="name" :value="name">{{ name }}</option></select>
            </label>
            <label><span class="page-sub">两件套约束</span>
              <select v-model="source.two_set" class="input" style="width:100%"><option value="">不限</option><option v-for="name in options.two_sets" :key="name" :value="name">{{ name }}</option></select>
            </label>
          </div>
          <label class="check" style="margin:10px 0"><input v-model="source.enhanced_only" type="checkbox" /> 只使用六星满强化御魂</label>
          <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap">
            <button class="btn primary" :disabled="busy || !source.base_attack">{{ busy ? "计算中…" : "计算最优方案" }}</button>
            <button type="button" class="btn" :disabled="busy || !source.four_set || !source.two_set" @click="loadUpgrades">读取强化候选</button>
          </div>
          <p class="page-sub" style="margin-bottom:0">理论上限按“每次强化都命中所需属性”计算，是理想命中值，不代表成功率或必然结果。</p>
        </form>

        <div class="card">
          <div class="page-head" style="margin-bottom:8px">
            <div><h3 style="margin:0">最优方案</h3><p class="page-sub">按目标差距和面板伤害排序，最多保留 5 套。</p></div>
            <span v-if="best" class="tag" :class="best.meets_targets ? 'ok' : 'warn'">{{ best.meets_targets ? "全部达标" : "仍有差距" }}</span>
          </div>
          <p v-if="busy" class="empty">正在组合御魂…</p>
          <p v-else-if="!plans" class="empty">请选择式神并计算</p>
          <template v-else-if="!plans.items.length">
            <p class="banner warn">当前库存无法组成完整方案{{ plans.missing_slots.length ? `，缺少号位：${plans.missing_slots.join("、")}` : "，请检查套装约束" }}。</p>
          </template>
          <template v-else>
            <div v-if="best" class="stat-grid" style="margin-bottom:10px">
              <div class="stat"><span class="value">{{ fmt(best.attack) }}</span><span class="hint">攻击</span></div>
              <div class="stat"><span class="value">{{ fmt(best.speed) }}</span><span class="hint">速度</span></div>
              <div class="stat"><span class="value">{{ fmt(best.crit) }}%</span><span class="hint">暴击</span></div>
              <div class="stat"><span class="value">{{ fmt(best.crit_damage) }}%</span><span class="hint">爆伤</span></div>
              <div class="stat"><span class="value">{{ fmt(best.output) }}</span><span class="hint">面板伤害</span></div>
            </div>
            <div v-if="best" style="display:flex; gap:6px; flex-wrap:wrap; margin-bottom:10px">
              <span class="tag" :class="best.attack_gap ? 'warn' : 'ok'">{{ gapText("攻击", best.attack_gap) }}</span>
              <span class="tag" :class="best.speed_gap ? 'warn' : 'ok'">{{ gapText("速度", best.speed_gap) }}</span>
              <span class="tag" :class="best.crit_gap ? 'warn' : 'ok'">{{ gapText("暴击", best.crit_gap) }}</span>
              <span class="tag" :class="best.crit_damage_gap ? 'warn' : 'ok'">{{ gapText("爆伤", best.crit_damage_gap) }}</span>
              <span class="tag" :class="best.output_gap ? 'warn' : 'ok'">{{ gapText("伤害", best.output_gap) }}</span>
            </div>
            <p v-if="plans.unknown_main_count" class="banner warn">有 {{ plans.unknown_main_count }} 件御魂缺少主属性数值，已跳过或使用已有明细。</p>
            <table v-if="best" class="tbl">
              <thead><tr><th>号位</th><th>套装</th><th>主属性</th><th>副属性</th></tr></thead>
              <tbody><tr v-for="soul in best.items" :key="soul.id">
                <td>{{ soul.slot }}</td><td>{{ soul.set }}</td><td>{{ soul.main_attr }}{{ soul.main_value != null ? ` +${fmt(soul.main_value)}` : "" }}</td><td>{{ subText(soul) }}</td>
              </tr></tbody>
            </table>
            <details v-if="plans.items.length > 1" style="margin-top:10px">
              <summary>其他 {{ plans.items.length - 1 }} 个候选方案</summary>
              <table class="tbl" style="margin-top:6px">
                <thead><tr><th>攻击</th><th>速度</th><th>暴击</th><th>爆伤</th><th>伤害</th><th>状态</th></tr></thead>
                <tbody><tr v-for="(plan, index) in plans.items.slice(1)" :key="index">
                  <td>{{ fmt(plan.attack) }}</td><td>{{ fmt(plan.speed) }}</td><td>{{ fmt(plan.crit) }}%</td><td>{{ fmt(plan.crit_damage) }}%</td><td>{{ fmt(plan.output) }}</td>
                  <td><span class="tag" :class="plan.meets_targets ? 'ok' : 'warn'">{{ plan.meets_targets ? "达标" : "有差距" }}</span></td>
                </tr></tbody>
              </table>
            </details>
          </template>

          <template v-if="source.four_set && source.two_set">
            <h3 style="margin-top:16px">强化候选 / 替换号位</h3>
            <p v-if="!upgrades.length" class="empty">当前方案下没有可继续强化且能提升伤害的御魂，或尚未读取候选。</p>
            <table v-else class="tbl">
              <thead><tr><th>候选御魂</th><th>替换</th><th>建议强化</th><th>预计伤害</th><th>提升</th></tr></thead>
              <tbody><tr v-for="row in upgrades.slice(0, 12)" :key="row.item.id">
                <td>#{{ row.item.slot }} {{ row.item.set }} · {{ row.item.main_attr }}</td>
                <td>{{ row.replaces.id }}</td>
                <td>{{ row.rolls.join("、") }}</td>
                <td>{{ fmt(row.output) }}</td>
                <td><span class="tag ok">+{{ fmt(row.gain) }}</span></td>
              </tr></tbody>
            </table>
          </template>
        </div>
      </div>
    </template>

    <form v-else-if="mode === '一速配速'" class="card" @submit.prevent="speedCalculate">
      <h3 style="margin-top:0">速度上限估算</h3>
      <div style="display:flex; gap:12px; align-items:center; flex-wrap:wrap">
        <label>式神基础速度 <input v-model.number="speedBase" class="input" style="width:106px" type="number" min="0" max="1000" step="any" required /></label>
        <label>目标速度 <input v-model.number="speedTarget" class="input" style="width:106px" type="number" min="0" max="1000" step="any" required /></label>
        <button class="btn primary" :disabled="busy">计算</button>
        <button type="button" class="btn" @click="speedBase = Number(selected?.panel?.speed || speedBase)">使用式神基础速度</button>
      </div>
      <p class="page-sub">每个号位选择速度最高的一件，结果适用于散件配速。</p>
      <div v-if="speedResult" style="margin-top:16px">
        <div class="kv"><span>预计速度</span><b>{{ fmt(speedResult.speed) }}</b></div>
        <div class="kv"><span>距离目标</span><b>{{ speedResult.gap > 0 ? fmt(speedResult.gap) : "已达到" }}</b></div>
        <p v-if="speedResult.unknown_main_count" class="banner warn">有 {{ speedResult.unknown_main_count }} 件速度主属性御魂缺少主属性数值，计算使用已有明细。</p>
        <p v-if="!speedResult.loadout.length" class="empty">暂无可参与计算的御魂明细</p>
        <table v-else class="tbl">
          <thead><tr><th>号位</th><th>套装</th><th>御魂编号</th><th>速度加成</th></tr></thead>
          <tbody><tr v-for="item in speedResult.loadout" :key="item.slot"><td>{{ item.slot }}</td><td>{{ item.set }}</td><td>{{ item.id }}</td><td>+{{ fmt(item.bonus) }}</td></tr></tbody>
        </table>
      </div>
    </form>

    <div v-else class="card">
      <h3 style="margin-top:0">六星满强化号位</h3>
      <p v-if="!progress.length" class="empty">暂无套装明细</p>
      <table v-else class="tbl">
        <thead><tr><th>套装</th><th>库存</th><th>满强化</th><th>已有号位</th><th>缺少号位</th></tr></thead>
        <tbody><tr v-for="item in progress" :key="item.set">
          <td>{{ item.set }}</td><td>{{ item.count }}</td><td>{{ item.enhanced }}</td>
          <td>{{ item.slots.join('、') || '—' }}</td><td>{{ [1,2,3,4,5,6].filter((slot) => !item.slots.includes(slot)).join('、') || '齐全' }}</td>
        </tr></tbody>
      </table>
    </div>
  </section>
</template>
