<script setup lang="ts">
import { onMounted, ref } from "vue";
import Icon from "../components/Icon.vue";
import CharacterPicker from "../components/CharacterPicker.vue";
import { assetUrl, engineRequest } from "../api";
import { fmt } from "../store";
import type { ShikigamiStats } from "../types";

const stats = ref<ShikigamiStats | null>(null);
const catalog = ref<Record<string, string[]>>({});
const collected = ref<Record<string, string[]>>({});
const avatars = ref<Record<string, string>>({});
const rarity = ref("SP");
const error = ref("");

onMounted(async () => {
  try {
    const r = await engineRequest<{ stats: ShikigamiStats; collected: Record<string, string[]>; catalog: Record<string, string[]> }>(
      "GET",
      "/analysis/shikigami",
    );
    stats.value = r.stats;
    catalog.value = r.catalog;
    collected.value = r.collected;
  } catch (err) {
    error.value = String((err as Error)?.message || err);
  }
  try {
    const list = await engineRequest<{ items: { name: string; avatar: string }[] }>("GET", "/catalog/shikigami");
    avatars.value = Object.fromEntries(list.items.filter((item) => item.avatar).map((item) => [item.name, assetUrl(item.avatar)]));
  } catch {
    avatars.value = {};
  }
});

const order = ["UR", "SP", "SSR", "SR", "R", "联动"];
const colors: Record<string, string> = {
  UR: "#8b5cf6", SP: "#ef4444", SSR: "#f59e0b", SR: "#3b82f6", R: "#6b7280", 联动: "#10b981",
};
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="page-title">式神录</div>
        <div class="page-sub">式神收藏统计与图鉴收录进度</div>
      </div>
      <CharacterPicker />
    </div>

    <p v-if="error" class="banner warn">{{ error }}</p>

    <div v-if="stats" class="grid-2" style="--g: 150px; margin-bottom: 16px">
      <div class="stat"><div class="value">{{ fmt(stats.total) }}</div><div class="hint">式神总数</div></div>
      <div class="stat"><div class="value">{{ fmt(stats.max_level) }}</div><div class="hint">最高等级</div></div>
      <div v-if="stats.hunling_count != null" class="stat"><div class="value">{{ fmt(stats.hunling_count) }}</div><div class="hint">契灵总数</div></div>
      <div class="stat"><div class="value">{{ fmt(stats.biography_shards) }}</div><div class="hint">传记碎片</div></div>
    </div>

    <!-- 稀有度收录卡片 -->
    <div class="grid-3" style="margin-bottom: 16px">
      <div
        v-for="k in order"
        :key="k"
        class="card"
        style="padding: 16px; cursor: pointer"
        :style="rarity === k ? 'outline: 2px solid ' + colors[k] : ''"
        @click="rarity = k"
      >
        <div style="display: flex; justify-content: space-between; align-items: center">
          <b :style="{ color: colors[k], fontSize: '17px' }">{{ k }}</b>
          <span style="font-size: 13px; color: var(--ink-3)">
            {{ stats?.rarity_counts[k]?.[0] }} / {{ stats?.rarity_counts[k]?.[1] }}
          </span>
        </div>
        <div class="progress" style="margin-top: 10px">
          <div
            class="bar"
            :style="{ width: ((stats?.rarity_counts[k]?.[0] ?? 0) / Math.max(1, stats?.rarity_counts[k]?.[1] ?? 1)) * 100 + '%', background: colors[k] }"
          ></div>
        </div>
      </div>
    </div>

    <!-- 图鉴列表 -->
    <div class="card">
      <h3><Icon name="book-open" :size="16" /> {{ rarity }} 图鉴收录</h3>
      <div style="display: flex; flex-wrap: wrap; gap: 10px; margin-top: 14px">
        <div
          v-for="name in catalog[rarity] ?? []"
          :key="name"
          class="shik-card"
          :class="{ got: (collected[rarity] ?? []).includes(name) }"
          :style="{ '--c': colors[rarity] }"
        >
          <img v-if="avatars[name]" class="ava-img" :src="avatars[name]" :alt="name" loading="lazy" />
          <div v-else class="ava">{{ name.slice(0, 1) }}</div>
          <div class="nm">{{ name }}</div>
        </div>
      </div>
      <div style="color: var(--ink-3); font-size: 12.5px; margin-top: 14px">
        高亮 = 已收录；灰色 = 未获得。数据来自最近一次「式神与契灵」读取。
      </div>
    </div>
  </div>
</template>

<style scoped>
.shik-card {
  width: 76px;
  text-align: center;
  padding: 10px 4px 8px;
  border-radius: 10px;
  border: 1px solid var(--line);
  opacity: 0.45;
  filter: grayscale(0.9);
  transition: all 0.15s;
}
.shik-card.got {
  opacity: 1;
  filter: none;
  border-color: color-mix(in srgb, var(--c) 45%, white);
  background: color-mix(in srgb, var(--c) 6%, white);
}
.shik-card .ava {
  width: 40px;
  height: 40px;
  margin: 0 auto 6px;
  border-radius: 50%;
  background: linear-gradient(135deg, var(--c), color-mix(in srgb, var(--c) 55%, #000));
  color: #fff;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
}
.shik-card .ava-img {
  width: 40px;
  height: 40px;
  margin: 0 auto 6px;
  border-radius: 50%;
  object-fit: cover;
  display: block;
  background: var(--soft);
}
.shik-card .nm {
  font-size: 11.5px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
