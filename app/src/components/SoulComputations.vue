<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { engineRequest } from "../api";
import { fmt } from "../store";
import type { Soul, SpeedSoul } from "../types";
import SoulLoadoutTable from "./SoulLoadoutTable.vue";

const props = defineProps<{ mode: "一速御魂" | "PVE 面板" | "头尾分析" | "契灵分析" | "御魂雷达"; sets: string[] }>();
type Loadout = { set_name: string | null; bonus: number; speed: number; items: SpeedSoul[] };
type SpeedResults = { loose: Loadout | null; sets: Loadout[]; slots: (SpeedSoul | null)[]; missing_slots: number[]; unknown_main_count: number };
type Growth = { head: SpeedSoul[]; tail: SpeedSoul[]; potential: (SpeedSoul & { potential_sub_speed: number })[] };
type HeadTail = Record<"head" | "tail" | "foot", (Soul & { sub_speed: number; bonus: number | null; main_speed: number | null })[]>
  & { unknown_count: number };
type PvePlan = {
  attack: number; crit: number; crit_damage: number; speed: number; output: number; meets_targets: boolean;
  crit_gap: number; speed_gap: number; output_gap: number; items: Soul[];
};
type PveCell = {
  four_set: string; two_set: string; status: "qualified" | "below_target" | "no_full_crit" | "missing_slots";
  plan: Pick<PvePlan, "attack" | "crit" | "crit_damage" | "output" | "items"> | null;
};
type PveOptions = { four_sets: string[]; two_sets: string[]; boss_sets: string[] };
type PveMatrix = { cells: PveCell[]; unknown_main_count: number };
type PveUpgrade = { item: Soul; replaces: Soul; rolls: string[]; output: number; gain: number; crit: number };
type SupportPlan = { hero: string; label: string; attribute: string; unit: string; target: number; graduate: number;
  value: number | null; crit: number | null; requires_crit: boolean; mains: Record<string, string[]>; items: Soul[] };
type Hunling = { id: string; species: string; level: number; star: number; marks: number[]; mark_group?: number };
type RadarSlot = { slot: number; fixed: Partial<Record<RadarKey, number>> } & Record<RadarKey, number>;
type RadarSet = { name: string; slots: RadarSlot[] };

const busy = ref(false);
const error = ref("");
const speedResults = ref<SpeedResults>();
const speedMode = ref<"散件一速" | "套装一速" | "号位库存">("散件一速");
const maxed = ref(true);
const slot = ref(1);
const candidates = ref<SpeedSoul[]>([]);
const candidatesTotal = ref(0);
const growth = ref<Growth>();
const growthSet = ref("");
const headTail = ref<HeadTail>();
const headTailGroups = [
  { id: "head", title: "头", description: "二号位 · 速度主属性" },
  { id: "tail", title: "尾", description: "四号位 · 效果命中主属性" },
  { id: "foot", title: "脚", description: "四号位 · 效果抵抗主属性" },
] as const;
const headTailMode = ref<"head" | "tail" | "foot" | "potential">("head");
const pveMode = ref<"matrix" | "support" | "custom">("matrix");
const supports = ref<SupportPlan[]>();
const pveOptions = ref<PveOptions>();
const fourSets = ref<string[]>([]);
const twoSets = ref<string[]>([]);
const targetScore = ref(28000);
const matrix = ref<PveMatrix>();
const selectedCell = ref<PveCell>();
const upgrades = ref<PveUpgrade[]>();
const defaultFourSets = ["狂骨", "隐念", "片叶之苇", "破势", "心眼", "针女", "兵主部", "网切", "伤魂鸟", "镇墓兽", "无刀取", "恶楼", "海月火玉"];
const cellStatus = { qualified: "达标", below_target: "未达标", no_full_crit: "无法满暴", missing_slots: "缺少合适御魂" };
const matrixCells = computed(() => new Map(matrix.value?.cells.map((cell) => [JSON.stringify([cell.four_set, cell.two_set]), cell])));
const matrixCell = (four: string, two: string) => matrixCells.value.get(JSON.stringify([four, two]));
const fourSetOptions = computed(() => [...new Set([...defaultFourSets, ...pveOptions.value?.four_sets ?? []])]);
const twoSetOptions = computed(() => [...new Set([...(pveOptions.value?.boss_sets ?? []), ...(pveOptions.value?.two_sets ?? [])])]);
function averagePve(four: string) {
  const results = twoSets.value.flatMap((two) => matrixCell(four, two)?.plan?.output ?? []);
  return results.length ? results.reduce((sum, value) => sum + value, 0) / results.length : undefined;
}
const pve = ref<{ items: PvePlan[]; missing_slots: number[]; unknown_main_count: number }>();
const pveFilters = reactive({
  base_attack: null as number | null, base_speed: 0, base_crit: 0, base_crit_damage: 150,
  min_speed: 0, min_crit: 100, min_output: 0, enhanced_only: true, four_set: "", two_set: "",
});
const spirits = ref<Hunling[] | null>(null);
const spiritType = ref("");
const spiritGroup = ref(0);
const requestedMark = ref(0);
const requestedCount = ref(3);
const secondMark = ref(0);
const secondCount = ref(3);
const spiritStatus = ref("");
const radar = ref<RadarSlot[]>([]);
const radarSet = ref("");
const radarSets = ref<RadarSet[]>([]);
const radarCompare = ref(false);
const radarEnhanced = ref(true);
const radarMains = reactive<Record<number, string>>({ 2: "", 4: "", 6: "" });
const radarMainOptions = {
  2: ["攻击加成", "生命加成", "防御加成", "速度"],
  4: ["攻击加成", "生命加成", "防御加成", "效果命中", "效果抵抗"],
  6: ["攻击加成", "生命加成", "防御加成", "暴击", "暴击伤害"],
};
const metrics = [
  { key: "sub_speed", label: "最高副速度", color: "#236e62" },
  { key: "crit", label: "暴击", color: "#bd5635" },
  { key: "crit_damage", label: "暴击伤害", color: "#8b4972" },
  { key: "hit", label: "效果命中", color: "#5265a0" },
  { key: "resist", label: "效果抵抗", color: "#63687e" },
  { key: "attack_percent", label: "攻击加成", color: "#93502e" },
  { key: "hp_percent", label: "生命加成", color: "#57832d" },
  { key: "defense_percent", label: "防御加成", color: "#267b9d" },
  { key: "attack", label: "攻击", color: "#b45c5c" },
  { key: "hp", label: "生命", color: "#5a6b37" },
  { key: "defense", label: "防御", color: "#4c8190" },
  { key: "output_score", label: "最高输出评分", color: "#5265a0" },
  { key: "enhanced", label: "六星满强化数量", color: "#966429" },
  { key: "total", label: "库存数量", color: "#8b4972" },
] as const;
type RadarKey = (typeof metrics)[number]["key"];
const activeMetrics = ref<RadarKey[]>(["sub_speed"]);
const comparisonMetric = ref<RadarKey>("sub_speed");
const rankedRadarSets = computed(() => [...radarSets.value].sort((first, second) =>
  Math.max(...second.slots.map((row) => row[comparisonMetric.value])) - Math.max(...first.slots.map((row) => row[comparisonMetric.value]))));
const comparisonColors = ["#236e62", "#bd5635", "#5265a0"];
const comparisonScale = computed(() => Math.max(1, ...rankedRadarSets.value.slice(0, 3)
  .flatMap((group) => group.slots.map((row) => row[comparisonMetric.value]))));
const spiritSpecies = computed(() => [...new Set((spirits.value ?? []).map((row) => row.species))].sort());
const spiritGroups = computed(() => [...new Set((spirits.value ?? []).flatMap((row) => row.mark_group ?? []))].sort((a, b) => a - b));
const groupsByMark = computed(() => {
  const groups = new Map<number, Set<number>>();
  for (const row of spirits.value ?? []) {
    if (!row.mark_group) continue;
    for (const mark of row.marks) {
      const matches = groups.get(mark) ?? new Set<number>();
      matches.add(row.mark_group);
      groups.set(mark, matches);
    }
  }
  return groups;
});
const spiritMarks = computed(() => [...new Set((spirits.value ?? []).filter((row) => !spiritGroup.value || row.mark_group === spiritGroup.value)
  .flatMap((row) => row.marks).filter((mark) => mark > 0))].sort((a, b) => a - b));
const spiritRanks = { graduated: 0, potential: 1, short: 2 };
const spiritLabels = { graduated: "毕业", potential: "可强化", short: "术印不足" };
const spiritRequirements = computed(() => {
  const targets = new Map<number, number>();
  if (!requestedMark.value) return targets;
  targets.set(requestedMark.value, requestedCount.value);
  if (secondMark.value && secondMark.value !== requestedMark.value) targets.set(secondMark.value, secondCount.value);
  return targets;
});
const spiritRows = computed(() => (spirits.value ?? [])
  .filter((row) => (!spiritType.value || row.species === spiritType.value) && (!spiritGroup.value || row.mark_group === spiritGroup.value))
  .map((row) => {
    let missing = 0;
    let incompatible = false;
    for (const [mark, count] of spiritRequirements.value) {
      missing += Math.max(0, count - row.marks.filter((value) => value === mark).length);
      const groups = groupsByMark.value.get(mark);
      if (row.mark_group && groups && !groups.has(row.mark_group)) incompatible = true;
    }
    const capacity = [0, 0, 1, 2, 2, 3, 4][row.star];
    const earned = Number(row.level >= 10) + Number(row.level >= 20);
    const locked = capacity === undefined ? 0 : Math.max(0, Math.min(2 - earned, capacity + 2 - row.marks.filter((mark) => mark > 0).length));
    const status: keyof typeof spiritRanks = missing === 0 ? "graduated" : !incompatible && missing <= locked ? "potential" : "short";
    return { ...row, missing, locked, status };
  }).sort((a, b) => spiritRanks[a.status] - spiritRanks[b.status] || a.missing - b.missing || b.star - a.star || b.level - a.level));
const visibleSpirits = computed(() => spiritRows.value.filter((row) => !spiritStatus.value || row.status === spiritStatus.value));
const bestSpirits = computed(() => [...new Map([...spiritRows.value].reverse().map((row) => [row.species, row])).values()]);
watch(spiritGroup, () => { requestedMark.value = 0; secondMark.value = 0; spiritStatus.value = ""; });
watch(requestedMark, (mark) => { if (!mark || mark === secondMark.value) secondMark.value = 0; });
const headTailItems = computed(() => headTailMode.value === "potential" ? [] : headTail.value?.[headTailMode.value] ?? []);
const averageSpeed = computed(() => headTailItems.value.reduce((sum, row) => sum + row.sub_speed, 0) / headTailItems.value.length);
const speedModified = ref(false);
watch(pveFilters, () => { pve.value = undefined; });
watch([fourSets, twoSets, targetScore], () => { matrix.value = undefined; selectedCell.value = undefined; });
watch(selectedCell, () => { upgrades.value = undefined; });

async function query(action: () => Promise<void>) {
  if (busy.value) return;
  busy.value = true;
  error.value = "";
  try {
    await action();
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  } finally {
    busy.value = false;
  }
}

function requestCandidates(offset = 0) {
  return engineRequest<{ items: SpeedSoul[]; total: number }>("GET",
    `/souls/speed-candidates?slot=${slot.value}&enhanced_only=${maxed.value}&offset=${offset}`);
}

function viewSlot(next: number) {
  if (busy.value) return;
  slot.value = next;
  candidates.value = [];
  candidatesTotal.value = 0;
  void moreCandidates();
}

function moreCandidates() {
  return query(async () => {
    const response = await requestCandidates(candidates.value.length);
    candidates.value = [...candidates.value, ...response.items];
    candidatesTotal.value = response.total;
  });
}

function calculateSpeed() {
  return query(async () => {
    const maxedAtRequest = maxed.value;
    const [result, pool] = await Promise.all([
      engineRequest<SpeedResults>("GET", `/souls/speed-loadouts?enhanced_only=${maxedAtRequest}`),
      requestCandidates(),
    ]);
    if (maxed.value !== maxedAtRequest) return;
    speedResults.value = result;
    candidates.value = pool.items;
    candidatesTotal.value = pool.total;
    speedModified.value = false;
  });
}

function calculatePve() {
  return query(async () => {
    const input = { ...pveFilters };
    const result = await engineRequest<NonNullable<typeof pve.value>>("POST", "/souls/pve-plans", input);
    if (Object.entries(input).every(([key, value]) => pveFilters[key as keyof typeof input] === value)) pve.value = result;
  });
}

function matrixInput() {
  return { four_sets: fourSets.value, two_sets: twoSets.value, target_score: targetScore.value };
}

async function loadPveMatrix() {
  if (!fourSets.value.length || !twoSets.value.length) return;
  const input = matrixInput();
  const result = await engineRequest<PveMatrix>("POST", "/souls/pve-matrix", input);
  if (JSON.stringify(matrixInput()) === JSON.stringify(input)) {
    matrix.value = result;
    selectedCell.value = undefined;
  }
}

function loadPveUpgrades(cell: PveCell) {
  return query(async () => {
    const params = new URLSearchParams({ four_set: cell.four_set, two_set: cell.two_set });
    const response = await engineRequest<{ items: PveUpgrade[] }>("GET", `/souls/pve-upgrades?${params}`);
    if (selectedCell.value === cell) upgrades.value = response.items;
  });
}

function loadSupportPlans() {
  return query(async () => {
    supports.value = (await engineRequest<{ items: SupportPlan[] }>("GET", "/souls/pve-support")).items;
  });
}

watch(pveMode, (mode) => { if (mode === "support" && !supports.value && !busy.value) void loadSupportPlans(); });

function calculateHeadTail() {
  return query(async () => {
    const selectedSet = growthSet.value;
    const params = new URLSearchParams({ set_name: selectedSet });
    const [rankings, tips] = await Promise.all([
      engineRequest<HeadTail>("GET", `/souls/head-tail-rankings?${params}`),
      engineRequest<Growth>("GET", `/souls/speed-growth?${params}`),
    ]);
    headTail.value = rankings;
    growth.value = tips;
  });
}

function loadRadar() {
  return query(async () => {
    const params = new URLSearchParams({ set_name: radarCompare.value ? "" : radarSet.value,
      group_sets: String(radarCompare.value), enhanced_only: String(radarEnhanced.value) });
    Object.entries(radarMains).forEach(([slot, name]) => { if (name) params.set(`main_${slot}`, name); });
    const response = await engineRequest<{ items: RadarSlot[]; sets: RadarSet[] }>("GET", `/souls/radar?${params}`);
    radar.value = response.items;
    radarSets.value = response.sets;
  });
}

const radarPoint = (slotNumber: number, scale: number) => {
  const angle = (slotNumber - 1) * Math.PI / 3 - Math.PI / 2;
  return [160 + Math.cos(angle) * 105 * scale, 143 + Math.sin(angle) * 105 * scale];
};
const radarPolygon = (scale: number) => Array.from({ length: 6 }, (_, i) => radarPoint(i + 1, scale).join(",")).join(" ");
function series(key: RadarKey, rows = radar.value, scale = Math.max(1, ...rows.map((row) => row[key]))) {
  return rows.map((row) => radarPoint(row.slot, row[key] / scale).join(",")).join(" ");
}

onMounted(() => {
  if (props.mode === "一速御魂") void calculateSpeed();
  if (props.mode === "头尾分析") void calculateHeadTail();
  if (props.mode === "PVE 面板") void query(async () => {
    const options = await engineRequest<PveOptions>("GET", "/souls/pve-options");
    pveOptions.value = options;
    fourSets.value = [...defaultFourSets];
    twoSets.value = options.boss_sets;
    await loadPveMatrix();
  });
  if (props.mode === "契灵分析") void query(async () => {
    spirits.value = (await engineRequest<{ items: Hunling[] | null }>("GET", "/souls/hunlings")).items;
  });
  if (props.mode === "御魂雷达") void loadRadar();
});
</script>

<template>
  <section>
    <div v-if="error" class="banner warn" role="alert">{{ error }}</div>

    <template v-if="mode === '一速御魂'">
      <form class="card layout-form" @submit.prevent="calculateSpeed">
        <label><input v-model="maxed" type="checkbox" :disabled="busy" @change="speedModified = true" /> 仅六星 +15</label>
        <button type="submit" class="btn primary" :disabled="busy">{{ busy ? "计算中…" : "重新计算" }}</button>
        <p class="page-sub">显示御魂提供的速度。套装一速按同套装四件搭配任意两件计算。</p>
      </form>
      <div class="pill-tabs result-tabs">
        <button v-for="choice in (['散件一速','套装一速','号位库存'] as const)" :key="choice" type="button" class="pill" :class="{ active: speedMode === choice }" @click="speedMode = choice">{{ choice }}</button>
      </div>
      <p v-if="speedModified" class="page-sub">参数已修改，请重新计算。</p>
      <p v-if="speedResults?.unknown_main_count" class="page-sub">已排除 {{ speedResults.unknown_main_count }} 件主速度数值缺失的御魂。</p>
      <div v-if="speedResults && speedMode === '散件一速'" class="card">
        <p v-if="!speedResults.loose" class="empty">无法组成六件套，缺少 {{ speedResults.missing_slots.join("、") }} 号位。</p>
        <template v-else>
          <div class="result-heading"><h3>散件速度 +{{ fmt(speedResults.loose.bonus) }}</h3></div>
          <SoulLoadoutTable :items="speedResults.loose.items" speed />
        </template>
      </div>
      <div v-else-if="speedResults && speedMode === '套装一速'" class="card">
        <p v-if="!speedResults.sets.length" class="empty">暂无符合四件套要求的完整组合。</p>
        <details v-for="plan in speedResults.sets" :key="plan.set_name || ''" class="result-details">
          <summary>{{ plan.set_name }}四件套 · 御魂 +{{ fmt(plan.bonus) }}</summary>
          <SoulLoadoutTable :items="plan.items" speed />
        </details>
      </div>
      <div v-else-if="speedResults" class="card">
        <div class="slot-picks"><button v-for="i in 6" :key="i" class="btn" :class="{ primary: slot === i }" :disabled="busy || speedModified" @click="viewSlot(i)">{{ i }} 号位</button></div>
        <p v-if="!candidates.length" class="empty">这个号位暂无可比较的御魂。</p>
        <SoulLoadoutTable v-else :items="candidates" speed />
        <button v-if="candidates.length < candidatesTotal" class="btn" :disabled="busy || speedModified" @click="moreCandidates">查看更多 · {{ candidates.length }} / {{ candidatesTotal }}</button>
      </div>
    </template>

    <template v-else-if="mode === 'PVE 面板'">
      <div class="pill-tabs result-tabs">
        <button class="pill" type="button" :class="{ active: pveMode === 'matrix' }" @click="pveMode = 'matrix'">须佐之男套装对比</button>
        <button class="pill" type="button" :disabled="busy" :class="{ active: pveMode === 'support' }" @click="pveMode = 'support'">辅助式神</button>
        <button class="pill" type="button" :class="{ active: pveMode === 'custom' }" @click="pveMode = 'custom'">自定义配装</button>
      </div>
      <template v-if="pveMode === 'matrix'">
        <form class="card layout-form" @submit.prevent="query(loadPveMatrix)">
          <label>达标分数 <input v-model.number="targetScore" class="input" type="number" min="0" max="10000000" step="any" required :disabled="busy" /></label>
          <button class="btn primary" type="submit" :disabled="busy || !fourSets.length || !twoSets.length">{{ busy ? "计算中…" : "计算套装" }}</button>
          <p class="page-sub">仅六星 +15。二、四号位选攻击加成，六号位选暴击或暴伤。满暴后按攻击 × 暴伤比较。</p>
          <div v-if="pveOptions" class="matrix-options">
            <details class="result-details">
              <summary>四件套 {{ fourSets.length }} / 13</summary>
              <div class="set-picks">
                <label v-for="name in fourSetOptions" :key="name"><input v-model="fourSets" type="checkbox" :value="name" :disabled="busy || (fourSets.length >= 13 && !fourSets.includes(name))" /> {{ name }}</label>
              </div>
            </details>
            <details class="result-details">
              <summary>两件套 {{ twoSets.length }} / 4</summary>
              <div class="set-picks">
                <label v-for="name in twoSetOptions" :key="name"><input v-model="twoSets" type="checkbox" :value="name" :disabled="busy || (twoSets.length >= 4 && !twoSets.includes(name))" /> {{ name }}</label>
              </div>
            </details>
          </div>
          <p v-if="pveOptions && (!fourSets.length || !twoSets.length)" class="page-sub">需要至少一种四件套和一种两件套才能计算。</p>
        </form>
        <div v-if="matrix" class="card">
          <p v-if="matrix.unknown_main_count" class="page-sub">已排除 {{ matrix.unknown_main_count }} 件主属性数值缺失的御魂。</p>
          <div class="matrix-scroll">
            <table class="tbl pve-matrix">
              <thead><tr><th scope="col">四件套 / 两件套</th><th v-for="two in twoSets" :key="two" scope="col">{{ two }}</th><th scope="col">可用组合均分</th></tr></thead>
              <tbody><template v-for="four in fourSets" :key="four"><tr>
                <th scope="row">{{ four }}</th>
                <td v-for="two in twoSets" :key="two">
                  <template v-for="cell in [matrixCell(four, two)]" :key="two">
                    <button v-if="cell?.plan" class="btn matrix-score" type="button" :class="{ primary: selectedCell === cell }" :aria-pressed="selectedCell === cell" @click="selectedCell = cell">
                      <strong>{{ fmt(cell.plan.output) }}</strong><span>{{ cell.status === 'qualified' && cell.plan.output >= 30000 ? '毕业' : cellStatus[cell.status] }}</span>
                    </button>
                    <span v-else class="muted">{{ cell ? cellStatus[cell.status] : "同一套装" }}</span>
                  </template>
                </td>
                <td>{{ fmt(averagePve(four)) }}</td>
              </tr>
              <tr v-if="selectedCell?.four_set === four && selectedCell.plan">
                <td :colspan="twoSets.length + 2" class="matrix-detail">
                  <h3>{{ selectedCell.four_set }} × {{ selectedCell.two_set }}</h3>
                  <p class="page-sub">攻击 {{ fmt(selectedCell.plan.attack) }} · 暴击 {{ fmt(selectedCell.plan.crit) }}% · 暴伤 {{ fmt(selectedCell.plan.crit_damage) }}%</p>
                  <SoulLoadoutTable :items="selectedCell.plan.items" />
                  <button class="btn" type="button" :disabled="busy" @click="loadPveUpgrades(selectedCell)">查找可强化替换件</button>
                  <div v-if="upgrades" class="pve-upgrades">
                    <p class="page-sub">按同号位、同套装逐件替换。假定剩余有效强化都命中所列属性并取该手上限。</p>
                    <p v-if="!upgrades.length" class="empty">没有能在满暴下提升这套分数的现有胚子。</p>
                    <details v-for="entry in upgrades" :key="entry.item.id" class="result-details">
                      <summary>{{ entry.item.slot }} 号位 {{ entry.item.set }} +{{ entry.item.level }} · 最高 {{ fmt(entry.output) }} · 提升 {{ fmt(entry.gain) }}</summary>
                      <p class="page-sub">强化分配 {{ entry.rolls.join('、') }} · 预计暴击 {{ fmt(entry.crit) }}%</p>
                      <SoulLoadoutTable :items="[entry.item, entry.replaces]" />
                    </details>
                  </div>
                </td>
              </tr></template></tbody>
            </table>
          </div>
        </div>
      </template>
      <div v-else-if="pveMode === 'support'" class="card">
        <div class="result-heading">
          <h3>辅助式神六件配装</h3>
          <button type="button" class="btn" :disabled="busy" @click="loadSupportPlans">{{ busy ? '计算中…' : '重新计算' }}</button>
        </div>
        <p class="page-sub">从六星 +15 御魂中按套装、主属性和满暴要求计算。卑弥呼只统计御魂速度。</p>
        <details v-for="plan in supports" :key="plan.hero + plan.label" class="result-details">
          <summary>{{ plan.hero }} · {{ plan.label }} ·
            {{ plan.value === null ? '缺少合适配装' : `${plan.attribute} ${fmt(plan.value)}${plan.unit} · ${plan.value >= plan.graduate ? '毕业' : plan.value >= plan.target ? '达标' : '未达标'}` }}
          </summary>
          <p class="page-sub">{{ plan.attribute }} {{ plan.target }}{{ plan.unit }} 达标 · {{ plan.graduate }}{{ plan.unit }} 毕业<span v-if="plan.crit !== null"> · 暴击 {{ fmt(plan.crit) }}%</span></p>
          <p v-if="Object.keys(plan.mains).length || plan.requires_crit" class="page-sub">
            {{ Object.entries(plan.mains).map(([slotNumber, attrs]) => `${slotNumber} 号位 ${attrs.join(' / ')}`).join(' · ') }}{{ plan.requires_crit ? ' · 满暴' : '' }}
          </p>
          <SoulLoadoutTable v-if="plan.items.length" :items="plan.items" />
        </details>
      </div>
      <template v-else>
      <form class="card layout-form" @submit.prevent="calculatePve">
        <label>基础攻击 <input v-model.number="pveFilters.base_attack" class="input" type="number" min="1" max="100000" step="any" required placeholder="填入式神面板" /></label>
        <label>基础速度 <input v-model.number="pveFilters.base_speed" class="input" type="number" min="0" max="1000" step="any" required /></label>
        <label>基础暴击 % <input v-model.number="pveFilters.base_crit" class="input" type="number" min="0" max="100" step="any" required /></label>
        <label>基础暴伤 % <input v-model.number="pveFilters.base_crit_damage" class="input" type="number" min="100" max="1000" step="any" required /></label>
        <label>目标速度 <input v-model.number="pveFilters.min_speed" class="input" type="number" min="0" max="1000" step="any" required /></label>
        <label>目标暴击 % <input v-model.number="pveFilters.min_crit" class="input" type="number" min="0" max="100" step="any" required /></label>
        <label>输出指标下限 <input v-model.number="pveFilters.min_output" class="input" type="number" min="0" max="10000000" step="any" required /></label>
        <label>四件套 <select v-model="pveFilters.four_set" class="input"><option value="">不限</option><option v-for="set in sets" :key="set">{{ set }}</option></select></label>
        <label>两件套 <select v-model="pveFilters.two_set" class="input"><option value="">不限</option><option v-for="set in sets" :key="set">{{ set }}</option></select></label>
        <label><input v-model="pveFilters.enhanced_only" type="checkbox" /> 仅满强化</label>
        <button class="btn primary" type="submit" :disabled="busy">{{ busy ? "搜索中…" : "计算六件方案" }}</button>
        <p class="page-sub">从六星御魂中搜索候选组合。输出按攻击与期望暴击倍率计算，套装要求筛选件数，套装效果和敌方防御不计入。</p>
      </form>
      <div v-if="pve" class="card">
        <h3>候选配装</h3>
        <p v-if="pve.unknown_main_count" class="page-sub">已排除 {{ pve.unknown_main_count }} 件相关主属性缺失的御魂。</p>
        <p v-if="pve.missing_slots.length" class="empty">缺少 {{ pve.missing_slots.join("、") }} 号位的可用御魂。</p>
        <p v-else-if="!pve.items.length" class="empty">当前搜索未找到满足套装限制的完整组合。</p>
        <details v-for="(plan, i) in pve.items" :key="i" class="result-details">
          <summary>方案 {{ i + 1 }} · 输出 {{ fmt(plan.output) }} · {{ plan.meets_targets ? "达到目标" : "未达目标" }}</summary>
          <p class="page-sub">攻击 {{ fmt(plan.attack) }} · 速度 {{ fmt(plan.speed) }} · 暴击 {{ fmt(plan.crit) }}% · 暴伤 {{ fmt(plan.crit_damage) }}%</p>
          <p v-if="!plan.meets_targets" class="page-sub">差值 · 速度 {{ fmt(plan.speed_gap) }} · 暴击 {{ fmt(plan.crit_gap) }}% · 输出 {{ fmt(plan.output_gap) }}</p>
          <SoulLoadoutTable :items="plan.items" />
        </details>
      </div>
      </template>
    </template>

    <template v-else-if="mode === '头尾分析'">
      <form class="card layout-form" @submit.prevent="calculateHeadTail">
        <label>套装 <select v-model="growthSet" class="input" :disabled="busy" @change="calculateHeadTail"><option value="">全部</option><option v-for="set in sets" :key="set">{{ set }}</option></select></label>
        <button class="btn primary" type="submit" :disabled="busy">{{ busy ? "计算中…" : "重新分析" }}</button>
        <p class="page-sub">六星 +15，副速度有明确的五次强化记录。缺少强化次数的御魂不会进入排行。</p>
      </form>
      <div class="pill-tabs result-tabs">
        <button v-for="group in headTailGroups" :key="group.id" type="button" class="pill" :class="{ active: headTailMode === group.id }" @click="headTailMode = group.id">{{ group.title }} · {{ group.description }} ({{ headTail?.[group.id].length ?? 0 }})</button>
        <button class="pill" type="button" :class="{ active: headTailMode === 'potential' }" @click="headTailMode = 'potential'">速度胚子</button>
      </div>
      <div v-if="headTail && headTailMode !== 'potential'" class="card">
        <p v-if="headTailItems.length" class="page-sub">共 {{ headTailItems.length }} 件 · 平均副速度 {{ fmt(averageSpeed) }}</p>
        <SoulLoadoutTable v-if="headTailItems.length" :items="headTailItems" speed />
        <p v-else class="empty">此分类没有满足五手速度条件的御魂。</p>
        <p v-if="headTail.unknown_count" class="page-sub">所选范围有 {{ headTail.unknown_count }} 件御魂缺少副速度强化次数。</p>
      </div>
      <div v-else-if="growth" class="card">
        <p class="page-sub">副速度上限按每次剩余强化最多 +3 估算。</p>
        <SoulLoadoutTable v-if="growth.potential.length" :items="growth.potential" speed growth />
        <p v-else class="empty">没有可比较的速度胚子。</p>
      </div>
    </template>

    <div v-else-if="mode === '契灵分析'" class="card">
      <h3>契灵术印配对</h3>
      <p v-if="!spirits?.length" class="empty">{{ busy ? "读取中…" : "暂无契灵明细，请读取包含式神与契灵的快照。" }}</p>
      <template v-else>
        <div class="layout-form">
          <label>契灵编号 <select v-model="spiritType" class="input"><option value="">全部</option><option v-for="kind in spiritSpecies" :key="kind">{{ kind }}</option></select></label>
          <label>术印组 <select v-model.number="spiritGroup" class="input"><option :value="0">全部</option><option v-for="group in spiritGroups" :key="group" :value="group">{{ group }}</option></select></label>
          <label>目标术印 <select v-model.number="requestedMark" class="input"><option :value="0">不限</option><option v-for="mark in spiritMarks" :key="mark" :value="mark">{{ mark }}</option></select></label>
          <label v-if="requestedMark">数量 <select v-model="requestedCount" class="input"><option v-for="n in 6" :key="n" :value="n">{{ n }}</option></select></label>
          <label v-if="requestedMark">第二术印 <select v-model="secondMark" class="input"><option :value="0">不限</option><option v-for="mark in spiritMarks.filter((item) => item !== requestedMark)" :key="mark" :value="mark">{{ mark }}</option></select></label>
          <label v-if="requestedMark && secondMark">数量 <select v-model="secondCount" class="input"><option v-for="n in 6" :key="n" :value="n">{{ n }}</option></select></label>
          <label v-if="spiritRequirements.size">结果 <select v-model="spiritStatus" class="input"><option value="">全部</option><option v-for="(label, status) in spiritLabels" :key="status" :value="status">{{ label }}</option></select></label>
        </div>
        <p v-if="spiritRequirements.size" class="page-sub">匹配术印数量后判定毕业。尚未到 10 级或 20 级的契灵，会按剩余可解锁的术印位筛出可强化候选。</p>
        <div v-if="spiritRequirements.size && bestSpirits.length" class="slot-picks">
          <span>各契灵最佳持有</span>
          <span v-for="row in bestSpirits" :key="row.id" class="tag">{{ row.species }} · {{ spiritLabels[row.status] }}</span>
        </div>
        <table class="tbl">
          <thead><tr><th>契灵编号</th><th>等级</th><th>星级</th><th>术印编号</th><template v-if="spiritRequirements.size"><th>缺少术印</th><th>可解锁术印位</th><th>结果</th></template></tr></thead>
          <tbody><tr v-for="row in visibleSpirits" :key="row.id">
            <td>{{ row.species }}</td><td>{{ row.level }}</td><td>{{ row.star }}</td>
            <td>{{ row.marks.map((mark) => mark || "—").join(" · ") }}</td>
            <template v-if="spiritRequirements.size"><td>{{ row.missing }}</td><td>{{ row.locked }}</td><td>{{ spiritLabels[row.status] }}</td></template>
          </tr></tbody>
        </table>
        <p v-if="!visibleSpirits.length" class="empty">没有符合当前筛选条件的契灵。</p>
      </template>
    </div>

    <div v-else class="card">
      <h3>六号位横向比较</h3>
      <div class="layout-form">
        <label>视图 <select v-model="radarCompare" class="input" :disabled="busy" @change="loadRadar"><option :value="false">号位属性</option><option :value="true">套装排行</option></select></label>
        <label v-if="!radarCompare">套装 <select v-model="radarSet" class="input" :disabled="busy" @change="loadRadar"><option value="">全部</option><option v-for="set in sets" :key="set">{{ set }}</option></select></label>
        <label><input v-model="radarEnhanced" type="checkbox" :disabled="busy" @change="loadRadar" /> 仅六星 +15</label>
        <label v-for="(options, slotNumber) in radarMainOptions" :key="slotNumber">{{ slotNumber }} 号位主属性
          <select v-model="radarMains[slotNumber]" class="input" :disabled="busy" @change="loadRadar">
            <option value="">不限</option><option v-for="name in options" :key="name">{{ name }}</option>
          </select>
        </label>
        <label v-if="radarCompare">排行指标 <select v-model="comparisonMetric" class="input"><option v-for="metric in metrics" :key="metric.key" :value="metric.key">{{ metric.label }}</option></select></label>
      </div>
      <div v-if="!radarCompare" class="layout-form set-picks">
        <label v-for="metric in metrics" :key="metric.key"><input v-model="activeMetrics" type="checkbox" :value="metric.key" /> {{ metric.label }}</label>
      </div>
      <div v-if="radar.length" class="radar-layout">
        <svg viewBox="0 0 320 286" role="img" aria-label="六个号位的选中指标雷达图">
          <polygon v-for="scale in [.25,.5,.75,1]" :key="scale" :points="radarPolygon(scale)" fill="none" stroke="#dce4dd" />
          <line v-for="i in 6" :key="i" x1="160" y1="143" :x2="radarPoint(i, 1)[0]" :y2="radarPoint(i, 1)[1]" stroke="#dce4dd" />
          <text v-for="i in 6" :key="i" :x="radarPoint(i, 1.22)[0]" :y="radarPoint(i, 1.22)[1]" text-anchor="middle" dominant-baseline="middle">{{ i }}号</text>
          <template v-if="radarCompare">
            <polygon v-for="(group, i) in rankedRadarSets.slice(0, 3)" :key="group.name" :points="series(comparisonMetric, group.slots, comparisonScale)" :stroke="comparisonColors[i]" :fill="comparisonColors[i]" stroke-width="2" fill-opacity=".12"><title>{{ group.name }}</title></polygon>
          </template>
          <template v-else v-for="metric in metrics" :key="metric.key"><polygon v-if="activeMetrics.includes(metric.key)" :points="series(metric.key)" :stroke="metric.color" :fill="metric.color" stroke-width="2" fill-opacity=".12" /></template>
        </svg>
        <div class="matrix-scroll">
          <table v-if="radarCompare" class="tbl">
            <thead><tr><th>套装</th><th v-for="i in 6" :key="i">{{ i }} 号位</th></tr></thead>
            <tbody><tr v-for="(group, i) in rankedRadarSets" :key="group.name">
              <td :style="{ color: comparisonColors[i] }">{{ group.name }}</td>
              <td v-for="row in group.slots" :key="row.slot">{{ row.total ? fmt(row[comparisonMetric]) : '—' }}</td>
            </tr></tbody>
          </table>
          <table v-else class="tbl">
            <thead><tr><th>号位</th><template v-for="m in metrics" :key="m.key"><th v-if="activeMetrics.includes(m.key)">{{ m.label }}</th></template></tr></thead>
            <tbody><tr v-for="row in radar" :key="row.slot"><td>{{ row.slot }}号</td><template v-for="m in metrics" :key="m.key">
              <td v-if="activeMetrics.includes(m.key)">{{ row.total ? fmt(row[m.key]) : '—' }}<small v-if="row.fixed[m.key]"> · 固有 {{ fmt(row.fixed[m.key]) }}</small></td>
            </template></tr></tbody>
          </table>
        </div>
      </div>
      <p v-if="radarCompare && !rankedRadarSets.length" class="empty">当前条件下没有可比较的套装。</p>
    </div>
  </section>
</template>

<style scoped>
.layout-form { display: flex; align-items: center; flex-wrap: wrap; gap: 9px 13px; }
.layout-form label { display: flex; align-items: center; gap: 6px; }
.layout-form input[type="number"], .layout-form select { width: 128px; }
.layout-form .page-sub { width: 100%; }
.result-tabs { margin-bottom: 12px; }
.result-heading, .slot-picks { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }
.result-heading h3 { margin: 0; }
.result-details { padding: 7px 0; border-bottom: 1px solid var(--line); }
.result-details summary { cursor: pointer; color: var(--accent-deep); font-weight: 600; }
.result-details .gear-scroll { margin-top: 8px; }
.matrix-options { flex: 1 0 100%; }
.set-picks { display: flex; flex-wrap: wrap; gap: 8px 16px; margin: 8px 0 4px; }
.matrix-scroll { overflow-x: auto; }
.pve-matrix td, .pve-matrix th { min-width: 104px; white-space: nowrap; }
.matrix-score { display: inline-flex; align-items: baseline; flex-wrap: wrap; gap: 5px; }
.matrix-detail { white-space: normal !important; background: var(--panel); }
.matrix-detail > .btn, .pve-upgrades { margin-top: 8px; }
.radar-layout { display: grid; grid-template-columns: minmax(0, 300px) minmax(0, 1fr); align-items: center; gap: 14px; }
.radar-layout svg { width: 100%; font-size: 12px; fill: var(--ink); }
@media (max-width: 930px) { .radar-layout { grid-template-columns: minmax(0, 1fr); } }
</style>
