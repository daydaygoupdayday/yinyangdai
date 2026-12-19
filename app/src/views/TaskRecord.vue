<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import CharacterPicker from "../components/CharacterPicker.vue";
import { engineRequest } from "../api";
import type { TaskItem } from "../types";

const scope = ref<"daily" | "weekly">("daily");
const daily = ref<TaskItem[]>([]);
const weekly = ref<TaskItem[]>([]);
const saving = ref(false);

onMounted(async () => {
  daily.value = (await engineRequest<{ items: TaskItem[] }>("GET", "/tasks/daily")).items;
  weekly.value = (await engineRequest<{ items: TaskItem[] }>("GET", "/tasks/weekly")).items;
});

const items = computed(() => (scope.value === "daily" ? daily.value : weekly.value));
const doneCount = computed(() => items.value.filter((t) => t.done).length);

async function toggle(t: TaskItem) {
  if (saving.value) return;
  const requestedScope = scope.value;
  saving.value = true;
  try {
    const res = await engineRequest<{ items: TaskItem[] }>("POST", "/tasks/toggle", {
      scope: requestedScope, no: t.no, done: !t.done,
    });
    (requestedScope === "daily" ? daily : weekly).value = res.items;
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="page-title">任务记录</div>
        <div class="page-sub">每日任务可查看游戏快照记录和本机手动勾选</div>
      </div>
      <CharacterPicker />
    </div>

    <div class="card">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px">
        <div class="pill-tabs">
          <div class="pill" :class="{ active: scope === 'daily' }" @click="scope = 'daily'">每日任务</div>
          <div class="pill" :class="{ active: scope === 'weekly' }" @click="scope = 'weekly'">每周任务</div>
        </div>
        <div style="color: var(--ink-2); font-size: 13.5px">
          进度 <b style="color: var(--accent); font-size: 16px">{{ doneCount }}</b> / {{ items.length }}
        </div>
      </div>

      <div class="progress" style="margin-bottom: 20px">
        <div
          class="bar"
          :style="{ width: items.length ? (doneCount / items.length) * 100 + '%' : '0%' }"
        ></div>
      </div>

      <div
        v-for="t in items"
        :key="t.no"
        class="task-row"
        :class="{ done: t.done }"
        @click="toggle(t)"
      >
        <span class="check" :class="{ on: t.done }">{{ t.done ? "✓" : "" }}</span>
        <span class="no">{{ t.no }}</span>
        <div style="flex: 1">
          <div class="title">{{ t.title }}</div>
          <div class="desc">{{ t.desc }}</div>
           <div class="desc task-origin">
             <span v-if="t.game_done != null">游戏快照 {{ t.game_done ? "已完成" : "未完成" }}</span>
             <span v-else>游戏完成状态未知</span>
             <span v-if="t.manual_done != null">手动记录 {{ t.manual_done ? "已完成" : "未完成" }}</span>
             <span v-if="t.reward_claimed != null">奖励{{ t.reward_claimed ? '已领取' : '未领取' }}</span>
             <span v-if="t.progress">次数/进度 {{ t.progress.current }} / {{ t.progress.target }}<template v-if="t.progress.unknown">（{{ t.progress.unknown }} 项未知）</template></span>
             <span v-if="t.available === false">当前不可用</span>
          </div>
        </div>
         <button type="button" class="btn" :disabled="saving" @click.stop="toggle(t)">{{ t.done ? '手动取消' : '手动完成' }}</button>
         <span class="tag" :class="t.done ? 'ok' : 'gray'">{{ t.done == null ? '未知' : t.done ? "已完成" : "未完成" }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.task-row {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 13px 12px;
  border-radius: 10px;
  cursor: pointer;
  transition: background 0.15s;
}
.task-row:hover {
  background: #f7f9fd;
}
.task-row + .task-row {
  border-top: 1px solid var(--line);
}
.task-row .no {
  font-family: Consolas, monospace;
  color: var(--ink-3);
  font-size: 12.5px;
  background: #f0f2f7;
  border-radius: 6px;
  padding: 2px 7px;
}
.task-row .title {
  font-weight: 600;
}
.task-row.done .title {
  color: var(--ink-3);
  text-decoration: line-through;
}
.task-row .desc {
  color: var(--ink-3);
  font-size: 12.5px;
  margin-top: 2px;
}
.task-origin { display: flex; flex-wrap: wrap; gap: 6px 14px; }
</style>
