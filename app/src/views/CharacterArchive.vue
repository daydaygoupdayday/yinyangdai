<script setup lang="ts">
import { ref } from "vue";
import Icon from "../components/Icon.vue";
import CharacterPicker from "../components/CharacterPicker.vue";
import { state, current, setCurrent, fmt, loadCharacters } from "../store";
import { engineRequest } from "../api";

const toggling = ref(false);

async function toggle() {
  if (!current.value) return;
  toggling.value = true;
  try {
    await engineRequest(
      "PATCH",
      `/characters/${encodeURIComponent(current.value.id)}/toggle?enabled=${!current.value.enabled}`,
    );
    await loadCharacters();
  } finally {
    toggling.value = false;
  }
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="page-title">角色档案</div>
        <div class="page-sub">已导入角色的完整档案与读取时间</div>
      </div>
      <CharacterPicker />
    </div>

    <div v-if="!state.characters.length" class="empty">尚未导入角色，请先前往「数据读取」。</div>

    <div v-else class="grid-2" style="align-items: start">
      <!-- 角色列表 -->
      <div class="card" style="padding: 10px">
        <div
          v-for="c in state.characters"
          :key="c.id"
          class="nav-item"
          :class="{ active: c.id === state.currentId }"
          style="border-radius: 8px"
          @click="setCurrent(c.id)"
        >
          <div class="avatar" :class="{ ok: c.enabled }">{{ c.avatar_char }}</div>
          <div style="flex: 1; min-width: 0">
            <div style="font-weight: 700">{{ c.name }}</div>
            <div style="color: var(--ink-3); font-size: 12px">{{ c.server }} · {{ c.guild }}</div>
          </div>
          <span class="tag" :class="c.enabled ? 'ok' : 'gray'">{{ c.enabled ? "启用" : "停用" }}</span>
        </div>
      </div>

      <!-- 详情 -->
      <div v-if="current" class="card">
        <div
          style="display: flex; gap: 20px; align-items: center; border-bottom: 1px solid var(--line); padding-bottom: 20px; margin-bottom: 20px"
        >
          <div class="avatar" style="width: 72px; height: 72px; border-radius: 16px; font-size: 28px">
            {{ current.avatar_char }}
          </div>
          <div style="flex: 1">
            <div style="font-size: 22px; font-weight: 800">{{ current.name }}</div>
            <div style="color: var(--ink-3); margin-top: 4px">
              {{ current.server }} · {{ current.platform }} · {{ current.guild }}
            </div>
          </div>
          <button class="btn" :disabled="toggling" @click="toggle">
            {{ toggling ? "处理中…" : current.enabled ? "停用角色" : "启用角色" }}
          </button>
        </div>

        <div class="grid-2" style="gap: 4px 40px">
          <div class="kv">
            <span class="k"><Icon name="database" :size="14" /> 数据来源</span>
            <span class="v">{{ current.source }}</span>
          </div>
          <div class="kv"><span class="k">角色 ID</span><span class="v">{{ current.id }}</span></div>
          <div class="kv"><span class="k">御魂总数</span><span class="v">{{ fmt(current.soul_count) }}</span></div>
          <div class="kv"><span class="k">六星御魂</span><span class="v">{{ fmt(current.six_star_soul) }}</span></div>
          <div class="kv"><span class="k">强化 +15</span><span class="v">{{ fmt(current.enhanced15) }}</span></div>
          <div class="kv"><span class="k">式神总数</span><span class="v">{{ fmt(current.shikigami_count) }}</span></div>
          <div class="kv"><span class="k">最近读取</span><span class="v">{{ current.last_update }}</span></div>
          <div class="kv">
            <span class="k">状态</span>
            <span class="v"><span class="tag" :class="current.enabled ? 'ok' : 'gray'">{{ current.enabled ? "已启用" : "已停用" }}</span></span>
          </div>
        </div>

        <div class="banner warn" style="margin-top: 20px">
          <Icon name="help" :size="16" />
           <span>档案来自本地已导入快照；演示角色另有标记。如需更新，请在「数据读取」走现有采集/导入流程。</span>
        </div>
      </div>
    </div>
  </div>
</template>
