<script setup lang="ts">
import { onMounted, onUnmounted, ref } from "vue";
import Icon from "../components/Icon.vue";
import CharacterPicker from "../components/CharacterPicker.vue";
import { engineRequest } from "../api";
import type { Soul } from "../types";

// 模拟强化：选一个胚子，模拟 +0 → +15 的副属性成长（每 3 级强 1 次副属性）
const babies = ref<Soul[]>([]);
const picked = ref<Soul | null>(null);
const log = ref<{ lvl: number; text: string }[]>([]);
const running = ref(false);
let timer: ReturnType<typeof setInterval> | undefined;
onUnmounted(() => clearInterval(timer));

onMounted(async () => {
  const r = await engineRequest<{ items: Soul[] }>("GET", "/souls/inventory?baby_only=true&sort=score&limit=24");
  babies.value = r.items;
  if (babies.value.length) picked.value = babies.value[0];
});

function start() {
  if (!picked.value || running.value) return;
  running.value = true;
  log.value = [];
  const subs = picked.value.sub_attrs.map((a) => ({ name: a[0], val: Number(a[1]), unit: a[2] }));
  if (subs.length < 4) {
    const pool = ["攻击", "生命", "防御", "速度", "暴击", "暴击伤害"].filter((p) => !subs.some((s) => s.name === p));
    const n = pool[Math.floor(Math.random() * pool.length)];
    subs.push({ name: n, val: +(Math.random() * 9 + 2).toFixed(1), unit: n === "暴击" ? "%" : n === "暴击伤害" ? "%" : "" });
    log.value.push({ lvl: 0, text: `+0 新增副属性：${n}` });
  }
  let lvl = 1;
  timer = setInterval(() => {
    if (lvl % 3 === 0) {
      const s = subs[Math.floor(Math.random() * subs.length)];
      const step = s.name === "速度" ? +(Math.random() * 3 + 1).toFixed(1) : +(Math.random() * 4 + 1).toFixed(1);
      s.val = +(s.val + step).toFixed(1);
      log.value.push({ lvl, text: `+${lvl} 「${s.name}」 +${step}${s.unit} → ${s.val}${s.unit}` });
    } else {
      log.value.push({ lvl, text: `+${lvl} 无副属性成长` });
    }
    lvl += 1;
    if (lvl > 15) {
      clearInterval(timer);
      running.value = false;
      subs.sort((a, b) => b.val - a.val);
      log.value.push({ lvl: 15, text: `✦ 强化完成：${subs.map((s) => `${s.name}+${s.val}${s.unit}`).join(" / ")}` });
    }
  }, 160);
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="page-title">模拟玩法</div>
        <div class="page-sub">御魂强化模拟器 — 用库存胚子模拟 +15 过程</div>
      </div>
      <CharacterPicker />
    </div>

    <div class="grid-2" style="align-items: start">
      <div class="card">
        <h3>选择一个胚子（0 强化）</h3>
        <div class="grid-3" style="gap: 10px; margin-top: 14px">
          <div
            v-for="b in babies"
            :key="b.id"
            class="stat"
            style="padding: 10px; cursor: pointer; text-align: center"
            :style="picked?.id === b.id ? 'border-color: var(--accent); background: var(--accent-soft)' : ''"
            @click="!running && (picked = b)"
          >
            <div style="font-weight: 700; font-size: 13px">{{ b.set }}</div>
            <div style="color: var(--ink-3); font-size: 12px; margin-top: 3px">{{ b.slot }}号 · {{ b.main_attr }}</div>
          </div>
        </div>
        <div v-if="!babies.length" class="empty">库存中暂无 0 强化胚子</div>
        <div v-if="picked" style="margin-top: 16px; display: flex; gap: 10px; align-items: center">
          <button class="btn primary" :disabled="running" @click="start">
            <Icon name="zap" :size="15" /> {{ running ? "强化中…" : `模拟强化 ${picked.set}·${picked.slot}号` }}
          </button>
          <button class="btn" :disabled="running" @click="log = []">清空</button>
        </div>
      </div>

      <div class="card">
        <h3>强化记录</h3>
        <div style="margin-top: 12px; min-height: 320px; font-family: Consolas, monospace; font-size: 13px; line-height: 2">
          <div v-if="!log.length" class="empty">点击左侧「模拟强化」开始</div>
          <div
            v-for="(l, i) in log"
            :key="i"
            :style="l.text.startsWith('✦') ? 'color: var(--ok); font-weight: 700' : l.text.includes('无副属性') ? 'color: var(--ink-3)' : 'color: var(--ink)'"
          >
            {{ l.text }}
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
