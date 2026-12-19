<script setup lang="ts">
import { fmt } from "../store";
import type { Soul } from "../types";

defineProps<{ items: (Soul & { main_speed?: number | null; sub_speed?: number; bonus?: number | null; potential_sub_speed?: number })[]; speed?: boolean; growth?: boolean }>();
</script>

<template>
  <div class="gear-scroll">
    <table class="tbl">
      <thead><tr>
        <th>号位</th><th>套装</th><th>强化</th><th>主属性</th>
        <template v-if="speed"><th>主速度</th><th>副速度</th><th>速度合计</th></template>
        <th v-if="growth">副速度上限</th><th>副属性</th>
      </tr></thead>
      <tbody>
        <tr v-for="item in items" :key="item.id">
          <td>{{ item.slot }}号</td><td :title="'御魂编号 ' + item.id">{{ item.set }}</td><td>+{{ item.level }}</td>
          <td>{{ item.main_attr }} {{ fmt(item.main_value) }}</td>
          <template v-if="speed">
            <td>{{ fmt(item.main_speed) }}</td><td>{{ fmt(item.sub_speed) }}</td><td><b>{{ fmt(item.bonus) }}</b></td>
          </template>
          <td v-if="growth"><b>{{ fmt(item.potential_sub_speed) }}</b></td>
          <td><span v-for="([name, value, unit], index) in item.sub_attrs" :key="index">
            {{ name }} +{{ fmt(value) }}{{ unit }}
            <small v-if="item.sub_attr_details?.[index]?.fixed">（固有）</small>
            <small v-else-if="item.sub_attr_details?.[index]?.enhancement_count">（强化 {{ item.sub_attr_details[index].enhancement_count }} 次）</small>
          </span></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.gear-scroll { overflow-x: auto; }
td:not(:last-child), td span { white-space: nowrap; }
td span { display: inline-block; margin-right: 8px; }
</style>
