<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import CharacterPicker from "../components/CharacterPicker.vue";
import { engineRequest } from "../api";
import { fmt, state } from "../store";
import type { PreviewCard, ScoreStandard } from "../types";

type CompareRow = { id: string; name: string; server: string; samples: number; soul_count: number | null; avg_score: number | null; top_speed: number | null };
const cards = ref<PreviewCard[]>([]);
const standards = ref<ScoreStandard[]>([]);
const standard = ref("mid");
const available = computed(() => state.characters.filter((character) => character.enabled));
const chosen = ref(available.value.filter((row) => !row.demo || row.id === state.currentId).map((row) => row.id));
const comparing = ref(false);
const rows = ref<CompareRow[]>([]);
const resultStandard = ref("");

onMounted(async () => {
  const [preview, config] = await Promise.all([
    engineRequest<{ cards: PreviewCard[] }>("GET", "/analysis/preview"),
    engineRequest<{ standards: ScoreStandard[]; active: string }>("GET", "/souls/score-standards"),
  ]);
  cards.value = preview.cards;
  standards.value = config.standards;
  if (standards.value.some((item) => item.id === config.active)) standard.value = config.active;
});

async function compare() {
  comparing.value = true;
  try {
    const result = await engineRequest<{ items: CompareRow[]; standard: string }>("POST", "/analysis/compare", {
      char_ids: chosen.value, standard: standard.value,
    });
    rows.value = result.items;
    resultStandard.value = standards.value.find((item) => item.id === result.standard)?.name ?? result.standard;
  } finally {
    comparing.value = false;
  }
}
</script>

<template>
  <section>
    <header class="page-head">
      <div><h2 class="page-title">角色分析</h2><p class="page-sub">按角色查看汇总，使用统一标准比较已导入的御魂明细。</p></div>
      <CharacterPicker />
    </header>
    <div class="grid-2" style="margin-bottom: 16px">
      <div v-for="card in cards" :key="card.key" class="stat">
        <div class="hint">{{ card.title }}</div>
        <div class="value">{{ fmt(card.value) }} <small v-if="card.value !== null">{{ card.unit }}</small></div>
        <div class="hint">{{ card.value === null ? "尚无相关数据" : card.hint }}</div>
      </div>
    </div>
    <form class="card" @submit.prevent="compare">
      <h3>角色对比</h3>
      <label>评分标准 <select class="input" v-model="standard" :disabled="comparing">
        <option v-for="item in standards" :key="item.id" :value="item.id">{{ item.name }}</option>
      </select></label>
      <p class="page-sub">通用标准使用导入评分。速度和输出标准按副属性计算。</p>
      <div style="display:flex; gap:12px; flex-wrap:wrap; margin:15px 0">
        <label v-for="row in available" :key="row.id" style="display:flex; gap:5px; align-items:center">
          <input type="checkbox" v-model="chosen" :value="row.id" :disabled="comparing" /> {{ row.name }}{{ row.demo ? "（演示）" : "" }}
        </label>
        <span v-if="!available.length">暂无可比较的角色</span>
      </div>
      <button class="btn primary" :disabled="!chosen.length || comparing || !standards.length">{{ comparing ? "计算中…" : "计算对比" }}</button>
      <div v-if="rows.length" style="margin-top: 18px">
        <p class="page-sub">{{ resultStandard }}</p>
        <table class="tbl">
          <thead><tr><th>角色</th><th>区服</th><th>档案数量</th><th>明细样本</th><th>平均评分</th><th>最高副速度</th></tr></thead>
          <tbody><tr v-for="row in rows" :key="row.id">
            <td>{{ row.name }}</td><td>{{ row.server || "—" }}</td><td>{{ fmt(row.soul_count) }}</td>
            <td>{{ fmt(row.samples) }}</td><td>{{ fmt(row.avg_score) }}</td><td>{{ fmt(row.top_speed) }}</td>
          </tr></tbody>
        </table>
      </div>
    </form>
  </section>
</template>
