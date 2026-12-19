<script setup lang="ts">
import { computed, ref } from "vue";
import { fmt, refreshEngine, loadCharacters, state } from "../store";

const busy = ref(false);
const latest = computed(() => [...state.characters]
  .filter((row) => !row.demo)
  .sort((a, b) => b.last_update.localeCompare(a.last_update)));

async function refresh() {
  busy.value = true;
  try {
    await refreshEngine();
    if (state.engine.ready) await loadCharacters();
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <section>
    <header class="page-head">
      <div><h2 class="page-title">本地数据监控</h2><p class="page-sub">查看引擎状态和角色的最近导入记录。</p></div>
      <button class="btn" :disabled="busy" @click="refresh">{{ busy ? "检查中…" : "刷新状态" }}</button>
    </header>
    <div class="grid-3" style="margin-bottom: 16px">
      <div class="stat"><div class="value">{{ state.engine.ready ? "已连接" : "离线" }}</div><div class="hint">本地引擎</div></div>
      <div class="stat"><div class="value">{{ latest.length }}</div><div class="hint">已导入角色</div></div>
      <div class="stat"><div class="value">{{ latest.filter((row) => row.enabled).length }}</div><div class="hint">启用的角色</div></div>
    </div>
    <div class="card">
      <h3>最近导入</h3>
      <div v-if="!latest.length" class="empty">前往「数据读取」导入角色后，这里会显示记录。</div>
      <table v-else class="tbl">
        <thead><tr><th>角色</th><th>区服</th><th>文件来源</th><th>御魂</th><th>最近导入</th></tr></thead>
        <tbody><tr v-for="row in latest" :key="row.id">
          <td>{{ row.name }}</td><td>{{ row.server || "—" }}</td><td>{{ row.source }}</td>
          <td>{{ fmt(row.soul_count) }}</td><td>{{ row.last_update || "—" }}</td>
        </tr></tbody>
      </table>
    </div>
  </section>
</template>
