<script setup lang="ts">
import { computed } from "vue";
import { current, state, setCurrent } from "../store";

withDefaults(defineProps<{ showTime?: boolean }>(), { showTime: true });

const dataTime = computed(() => current.value?.source_captured_at
  ? `采集于 ${new Date(current.value.source_captured_at).toLocaleString("zh-CN", { timeZone: "Asia/Shanghai", hour12: false })}`
  : current.value?.last_update || "无导入时间");
</script>

<template>
  <label class="character-picker">
    <span class="picker-label">当前角色</span>
    <select
      class="input"
      aria-label="当前角色"
      :value="state.currentId"
      @change="setCurrent(($event.target as HTMLSelectElement).value)"
    >
      <option v-for="c in state.characters" :key="c.id" :value="c.id">
        {{ c.name }} · {{ c.demo ? "演示数据" : c.server || "区服未填" }}
      </option>
      <option v-if="!state.characters.length" value="">未导入角色</option>
    </select>
    <small v-if="showTime && state.characters.length">
      {{ dataTime }}
    </small>
  </label>
</template>

<style scoped>
.character-picker { display: grid; gap: 3px 9px; grid-template-columns: auto minmax(137px, 245px); align-items: center; max-width: 100%; }
.picker-label { color: var(--ink-3); font-size: 12px; white-space: nowrap; }
select { min-width: 0; font-weight: 600; text-overflow: ellipsis; }
small { grid-column: 2; color: var(--ink-3); font-size: 11.5px; }
</style>
