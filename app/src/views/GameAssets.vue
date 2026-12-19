<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import Icon from "../components/Icon.vue";
import CharacterPicker from "../components/CharacterPicker.vue";
import { engineRequest } from "../api";
import { fmt } from "../store";
import type { Assets, BarrierCard } from "../types";

type Tab = "核心资源" | "结界卡" | "外观收集";
const tab = ref<Tab>("核心资源");
const assets = ref<Assets | null>(null);
const cards = ref<BarrierCard[]>([]);
const appearance = ref<any>(null);

onMounted(async () => {
  assets.value = await engineRequest<Assets>("GET", "/assets/core");
  cards.value = (await engineRequest<{ items: BarrierCard[] }>("GET", "/assets/barrier-cards")).items;
  appearance.value = await engineRequest("GET", "/assets/appearance");
});

const coreList = computed(() => [
  { k: "金币", icon: "gem", get: () => assets.value?.gold_label ?? "—" },
  { k: "勾玉", icon: "ticket", get: () => fmt(assets.value?.magatama) },
  { k: "魂玉", icon: "heart", get: () => fmt(assets.value?.soul_jade) },
  { k: "体力", icon: "zap", get: () => fmt(assets.value?.stamina) },
  { k: "蓝票", icon: "card", get: () => fmt(assets.value?.blue_ticket) },
  { k: "斗技分", icon: "swords", get: () => fmt(assets.value?.arena_score) },
  ...[
    { k: "樱饼", icon: "gem", value: assets.value?.sakura_cake },
    { k: "御札", icon: "card", value: assets.value?.ofuda },
    { k: "逆鳞", icon: "zap", value: assets.value?.reverse_scale },
    { k: "勋章", icon: "crown", value: assets.value?.medal },
    { k: "功勋", icon: "swords", value: assets.value?.merit },
  ].filter(({ value }) => value != null).map(({ k, icon, value }) => ({ k, icon, get: () => fmt(value) })),
]);
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="page-title">游戏资产</div>
        <div class="page-sub">资源 / 结界卡 / 外观 — 最近一次读取的快照</div>
      </div>
      <CharacterPicker />
    </div>

    <div class="pill-tabs" style="margin-bottom: 16px">
      <div v-for="t in (['核心资源', '结界卡', '外观收集'] as Tab[])" :key="t" class="pill" :class="{ active: tab === t }" @click="tab = t">
        {{ t }}
      </div>
    </div>

    <div v-if="tab === '核心资源'" class="grid-3">
      <div v-for="c in coreList" :key="c.k" class="card" style="display: flex; align-items: center; gap: 16px">
        <div style="width: 46px; height: 46px; border-radius: 12px; background: var(--accent-soft); color: var(--accent-deep); display: flex; align-items: center; justify-content: center">
          <Icon :name="c.icon" :size="22" />
        </div>
        <div>
          <div style="color: var(--ink-3); font-size: 13px">{{ c.k }}</div>
          <div style="font-size: 22px; font-weight: 800">{{ c.get() }}</div>
        </div>
      </div>
    </div>

    <div v-else-if="tab === '结界卡'" class="card">
      <table class="tbl">
        <thead><tr><th>卡片</th><th>星级</th><th>类型</th><th>到期</th><th>预计收益</th></tr></thead>
        <tbody>
          <tr v-for="c in cards" :key="c.id">
            <td style="font-weight: 600">{{ c.name }}</td>
            <td><span class="tag warn">{{ c.grade }}</span></td>
            <td>{{ c.hosted }}</td>
            <td>{{ c.expire }}</td>
            <td style="color: var(--accent)">{{ c.income }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-else class="grid-3" style="--g: 120px">
      <div v-for="a in [
        { k: '皮肤', v: appearance?.skins, icon: 'brush' },
        { k: '头像框', v: appearance?.avatar_frames, icon: 'card' },
        { k: '庭院主题', v: appearance?.courtyard_themes, icon: 'home' },
        { k: '战斗主题', v: appearance?.battle_themes, icon: 'swords' },
        { k: '风姿度', v: appearance?.charms, icon: 'crown' },
      ]" :key="a.k" class="stat">
        <Icon :name="a.icon" :size="22" />
        <div class="value" style="margin-top: 8px">{{ fmt(a.v) }}</div>
        <div class="hint">{{ a.k }}</div>
      </div>
    </div>
  </div>
</template>
