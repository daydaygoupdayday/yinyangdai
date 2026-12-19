<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import CharacterPicker from "../components/CharacterPicker.vue";
import { engineRequest } from "../api";
import { importLocalCapture, localReadBusy, scanLocalCaptures } from "../localSync";
import { current, fmt } from "../store";
import type { Guild, GuildMember } from "../types";

type GuildSummary = {
  members?: number; active?: number; weekly_honor?: number; total_honor?: number;
  average_level?: number; zero_honor?: number; inactive_7d?: number;
  leaders?: { name: string; contribution?: number }[];
};
const guild = ref<Guild | null>(null);
const summary = ref<GuildSummary | null>(null);
const roster = ref<GuildMember[]>([]);
const total = ref(0);
const offset = ref(0);
const q = ref("");
const ranked = ref(true);
const refreshing = ref(false);
const refreshMessage = ref("");
const PAGE = 30;
let rosterRequest = 0;
const activity = computed(() => {
  if (guild.value?.members_active == null || !guild.value.members_total) return 0;
  return Math.min(100, guild.value.members_active / guild.value.members_total * 100);
});

async function loadRoster() {
  const request = ++rosterRequest;
  const p = new URLSearchParams({ offset: String(offset.value), limit: String(PAGE), sort: ranked.value ? "contribution" : "source" });
  if (q.value.trim()) p.set("q", q.value.trim());
  const r = await engineRequest<{ total: number; items: GuildMember[] }>("GET", `/guild/roster?${p}`);
  if (request !== rosterRequest) return;
  roster.value = r.items;
  total.value = r.total;
}

async function readGuildSnapshot() {
  if (refreshing.value || localReadBusy.value) return;
  const id = current.value?.id;
  refreshing.value = true;
  refreshMessage.value = "";
  try {
    const rows = await scanLocalCaptures();
    if (id !== current.value?.id) return;
    const row = rows.find((capture) => capture.id === id && !capture.raw_mumu);
    if (!row) {
      refreshMessage.value = "当前角色没有已保存的本机快照。";
      return;
    }
    const result = await importLocalCapture(row, ["寮信息"]);
    if (result?.unchanged) refreshMessage.value = "当前寮信息已是快照中的最新版本。";
  } catch (error) {
    refreshMessage.value = typeof error === "object" && error && "message" in error
      ? String(error.message) : String(error);
  } finally {
    refreshing.value = false;
  }
}

onMounted(async () => {
  const [guildData, summaryData] = await Promise.all([
    engineRequest<Guild>("GET", "/guild"),
    engineRequest<{ summary?: GuildSummary }>("GET", "/profile/guild").catch(() => ({}) as { summary?: GuildSummary }),
  ]);
  guild.value = guildData;
  summary.value = summaryData.summary || null;
  await loadRoster();
});
watch([q, ranked], () => { offset.value = 0; }, { flush: "sync" });
watch([offset, q, ranked], loadRoster);
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="page-title">寮管理</div>
        <div class="page-sub">阴阳寮信息、成员活跃与贡献</div>
        <button type="button" class="btn guild-read" :disabled="!current || localReadBusy || refreshing" @click="readGuildSnapshot">
          {{ refreshing ? "读取中…" : "从本机快照刷新寮信息" }}
        </button>
        <p v-if="refreshMessage" class="page-sub" role="status">{{ refreshMessage }}</p>
      </div>
      <CharacterPicker />
    </div>

    <div v-if="guild" class="grid-2" style="align-items: start">
      <div class="card" style="text-align: center">
        <div
          style="width: 96px; height: 96px; margin: 8px auto 14px; border-radius: 50%; display: flex; align-items: center; justify-content: center"
          :style="{ background: `conic-gradient(var(--accent) ${activity}%, #e8ebf2 0)` }"
        >
          <div style="width: 78px; height: 78px; border-radius: 50%; background: #fff; display: flex; flex-direction: column; align-items: center; justify-content: center">
            <span style="font-size: 22px; font-weight: 800; color: var(--accent)">Lv{{ guild.level }}</span>
            <span style="font-size: 11px; color: var(--ink-3)">寮等级</span>
          </div>
        </div>
        <div style="font-size: 20px; font-weight: 800">{{ guild.name }}</div>
        <p v-if="guild.captured_at" class="page-sub">
          采集于 {{ new Date(guild.captured_at).toLocaleString("zh-CN", { timeZone: "Asia/Shanghai", hour12: false }) }}
        </p>

        <div style="text-align: left; margin-top: 18px">
          <div class="kv"><span class="k">活跃 / 总人数</span><span class="v">{{ fmt(guild.members_active) }} / {{ fmt(guild.members_total) }}</span></div>
          <div class="kv"><span class="k">寮资金</span><span class="v">{{ fmt(guild.funds) }}</span></div>
          <div class="kv"><span class="k">活跃排名</span><span class="v">第 {{ guild.active_rank }} 名</span></div>
          <div class="kv"><span class="k">寮激排名</span><span class="v">第 {{ guild.war_rank }} 名</span></div>
        </div>
      </div>

      <div class="card">
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px">
          <h3>成员名册</h3>
          <input class="input" style="width: 200px" placeholder="搜索成员名" v-model="q" />
        </div>
        <label class="roster-sort"><input type="checkbox" v-model="ranked" /> 按本周寮勋排列</label>
        <table class="tbl">
          <thead><tr><th>#</th><th>成员</th><th>本周寮勋</th><th>快照活跃</th></tr></thead>
          <tbody>
            <tr v-for="(m, i) in roster" :key="offset + i">
              <td style="color: var(--ink-3)">{{ offset + i + 1 }}</td>
              <td style="font-weight: 600">{{ m.name }}</td>
              <td>{{ fmt(m.contribution) }}</td>
              <td><span class="tag" :class="m.active ? 'ok' : 'gray'">{{ m.active == null ? "未知" : m.active ? "活跃" : "未活跃" }}</span></td>
            </tr>
          </tbody>
        </table>
        <div v-if="!roster.length" class="empty">{{ q ? "没有匹配的成员" : "快照未包含成员名册" }}</div>
        <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 14px">
          <span style="color: var(--ink-3); font-size: 13px">共 {{ total }} 人</span>
          <div style="display: flex; gap: 8px">
            <button class="btn" :disabled="offset === 0" @click="offset = Math.max(0, offset - PAGE)">上一页</button>
            <span style="line-height: 32px; font-size: 13px">{{ Math.floor(offset / PAGE) + 1 }} / {{ Math.max(1, Math.ceil(total / PAGE)) }}</span>
            <button class="btn" :disabled="offset + PAGE >= total" @click="offset += PAGE">下一页</button>
          </div>
        </div>
      </div>
    </div>
    <div v-if="guild && summary" class="card" style="margin-top: 14px">
      <div class="page-head" style="margin-bottom: 8px">
        <div><h3 style="margin: 0">寮活跃概览</h3><p class="page-sub">零贡献与近期未活跃成员会单独统计，便于安排寮突与清理。</p></div>
        <span class="tag gray">平均等级 {{ summary.average_level ?? "—" }}</span>
      </div>
      <div class="stat-grid">
        <div class="stat"><span class="value">{{ summary.members ?? "—" }}</span><span class="hint">名册人数</span></div>
        <div class="stat"><span class="value">{{ summary.active ?? "—" }}</span><span class="hint">活跃成员</span></div>
        <div class="stat"><span class="value">{{ fmt(summary.weekly_honor) }}</span><span class="hint">本周寮勋</span></div>
        <div class="stat"><span class="value">{{ summary.zero_honor ?? "—" }}</span><span class="hint">零贡献</span></div>
        <div class="stat"><span class="value">{{ summary.inactive_7d ?? "—" }}</span><span class="hint">7 日未活跃</span></div>
        <div class="stat"><span class="value">{{ fmt(summary.total_honor) }}</span><span class="hint">累计寮勋</span></div>
      </div>
      <div v-if="summary.leaders?.length" style="margin-top: 10px">
        <span class="page-sub">贡献前列</span>
        <div style="display: flex; gap: 6px; flex-wrap: wrap; margin-top: 6px">
          <span v-for="leader in summary.leaders" :key="leader.name" class="tag ok">{{ leader.name }} · {{ fmt(leader.contribution) }}</span>
        </div>
      </div>
    </div>
    <div v-else-if="!guild" class="card empty">当前角色的快照未包含寮信息</div>
  </div>
</template>

<style scoped>
.guild-read { margin-top: 10px; }
.roster-sort { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; color: var(--ink-2); }
</style>
