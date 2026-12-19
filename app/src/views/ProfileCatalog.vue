<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import CharacterPicker from "../components/CharacterPicker.vue";
import { assetUrl, engineRequest } from "../api";
import { fmt } from "../store";

const props = defineProps<{ section: string }>();
const titles: Record<string, string> = { overview: "档案概览", presets: "装备预设", shikigami: "式神图鉴与实例", lineup: "真实阵容目录", bounty: "悬赏查询", collections: "外观收藏", cards: "结界卡", members: "寮成员详情" };
const routes: Record<string, string> = { overview: "/profile/overview", presets: "/profile/equip-presets", shikigami: "/catalog/shikigami", lineup: "/catalog/lineups", bounty: "/catalog/bounty", collections: "/catalog/collections?limit=3000", cards: "/catalog/realm-cards", members: "/profile/guild" };
const data = ref<any>(null);
const error = ref("");
const query = ref("");
const category = ref("");
const ownership = ref("");
const page = ref(0);
const selected = ref<any>(null);
const dialog = ref<HTMLDialogElement>();
const busy = ref(false);
const rows = computed<any[]>(() => {
  const all = data.value?.items || data.value?.entries || data.value?.stages || data.value?.members || [];
  const needle = query.value.trim().toLocaleLowerCase();
  const targets = props.section === 'bounty' ? Object.entries(data.value?.clues || {}).filter(([name, clues]) => `${name} ${clues}`.toLocaleLowerCase().includes(needle)).map(([name]) => name) : [];
  return all.filter((r: any) => (!needle || JSON.stringify(r).toLocaleLowerCase().includes(needle) || targets.some(name => JSON.stringify(r).includes(name)))
    && (!category.value || [r.rarity, r.kind, r.categoryId, r.category].includes(category.value))
    && (!ownership.value || (typeof r.owned === "object" ? !!r.owned.count : typeof r.owned === "boolean" ? r.owned : r.count > 0) === (ownership.value === "owned")));
});
const categories = computed<string[]>(() => [...new Set<string>((data.value?.items || data.value?.entries || data.value?.stages || []).map((r: any) => r.rarity || r.kind || r.categoryId || r.category).filter(Boolean))]);
const visible = computed(() => rows.value.slice(page.value * 40, (page.value + 1) * 40));
const pretty = (value: unknown) => JSON.stringify(value, null, 2);
const statLabels: Record<string, string> = { total: "总数", six_star: "六星", enhanced15: "强化 +15", sets: "套装种类", baby: "0 强化胚子", distinct: "种类", instances: "实例数", level40: "40 级实例", bag_count: "袋中数量", awakened: "已觉醒", hunlings: "契灵", shards: "碎片种类" };
const panelLabels: Record<string, string> = { attack: "攻击", hp: "生命", defense: "防御", speed: "速度", critRate: "暴击", critDamage: "暴击伤害" };
const panelOrder = ["attack", "hp", "defense", "speed", "critRate", "critDamage"];
const panelStats = computed(() => {
  const panel = selected.value?.panel || {};
  const grades = panel.grades || {};
  return panelOrder.filter((key) => panel[key] !== undefined && panel[key] !== null).map((key) => {
    const raw = Number(panel[key]);
    const isRate = key === "critRate" || key === "critDamage";
    const value = Number.isFinite(raw)
      ? (isRate ? `${Number((raw * 100).toFixed(2))}%` : fmt(raw))
      : String(panel[key]);
    return { key, label: panelLabels[key] || key, value, grade: grades[key] || "" };
  });
});
const biographyEntries = computed<Record<string, any>[]>(() =>
  Array.isArray(selected.value?.biography) ? selected.value.biography : []);
function skillIdOf(skill: any) {
  return String(skill?.skillId ?? skill?.id ?? "");
}
function skillName(skillId: string) {
  const skill = (selected.value?.skills || []).find((item: any) => skillIdOf(item) === skillId);
  return skill?.name ? `${skill.name}（${skillId}）` : skillId;
}
function instanceSkillText(row: any) {
  const entries = (row?.skills || []).map((skill: any) => `${skillName(String(skill.skillId ?? skill.id ?? ""))} Lv.${skill.level ?? 1}`);
  return entries.length ? entries.join(" · ") : "无技能数据";
}
function biographyReward(reward: any) {
  return reward.name ? `${reward.name} × ${reward.amount ?? 1}` : `物品 ${reward.itemId ?? "未知"} × ${reward.amount ?? 1}`;
}
async function load() {
  error.value = "";
  try { data.value = await engineRequest("GET", routes[props.section]); }
  catch (e) { error.value = String(e); }
}
async function detail(row: any) {
  busy.value = true;
  error.value = "";
  try {
    selected.value = props.section === "shikigami" ? await engineRequest("GET", `/catalog/shikigami/${encodeURIComponent(row.id)}`) : row;
    dialog.value?.showModal();
  } catch (e) { error.value = String(e); }
  finally { busy.value = false; }
}
onMounted(load);
</script>

<template>
  <div>
    <div class="page-head"><div><div class="page-title">{{ titles[section] }}</div><div class="page-sub">角色数据来自最近一次导入快照；目录来自已提取的本地资源，并非实时游戏数据。</div></div><CharacterPicker /></div>
    <p v-if="error" class="banner warn" role="alert">{{ error }} <button class="btn" @click="load">重试</button></p>
    <div v-if="!data && !error" class="empty">正在加载…</div>
    <template v-if="data">
      <template v-if="section === 'overview'">
        <div class="card"><h3>{{ data.profile.name }} · {{ data.profile.server_name }} · {{ data.profile.short_id }}</h3><p>等级 {{ data.profile.level ?? '未知' }} · 采集时间 {{ data.captured_at || '未知' }} · 装备预设 {{ data.equip_presets }}</p></div>
        <div class="grid-2" style="margin-top:16px">
          <div v-for="(group, key) in { '御魂': data.souls, '式神': data.shikigami }" :key="key" class="card"><h3>{{ key }}</h3><div v-for="(value, stat) in group" :key="stat" class="kv"><span>{{ statLabels[String(stat)] || stat }}</span><b>{{ fmt(value) }}</b></div></div>
          <div class="card"><h3>资产</h3><div v-for="c in data.currency" :key="c.key" class="kv"><span>{{ c.label }}</span><b>{{ fmt(c.value) }}</b></div></div>
          <div class="card"><h3>任务快照</h3><p v-for="(t, key) in data.tasks" :key="key">{{ String(key) === 'daily' ? '每日' : '每周' }}：完成 {{ t.done }} / {{ t.total }} · 未知 {{ t.unknown ?? '未统计' }}</p><h3>寮</h3><p>{{ data.guild.name }} · {{ data.guild.members }} 名成员</p><h3>外观</h3><p v-for="(c, kind) in data.collections" :key="kind">{{ kind }}：{{ c.owned }} / {{ c.total }}</p></div>
        </div>
      </template>
      <template v-else>
        <div class="card">
          <form class="filters" @submit.prevent="page = 0">
            <input v-model="query" class="input" aria-label="搜索名称或线索" placeholder="搜索名称、式神、线索或编号" @input="page = 0" />
            <select v-if="categories.length" v-model="category" class="input" aria-label="分类" @change="page = 0"><option value="">全部分类</option><option v-for="c in categories" :key="c">{{ c }}</option></select>
            <select v-if="['shikigami', 'collections', 'cards'].includes(section)" v-model="ownership" class="input" aria-label="拥有状态" @change="page = 0"><option value="">全部拥有状态</option><option value="owned">已拥有</option><option value="missing">未拥有</option></select>
            <span>匹配 {{ rows.length }} 条</span>
          </form>
          <p v-if="section === 'presets'" class="banner warn">预设仅表示御魂引用关系，不代表当前式神装备。速度为六枚御魂的属性合计，不含式神基础速度和未计算的套装效果。</p>
          <p v-if="section === 'lineup'" class="banner warn">真实目录不等于已还原完整配装；标记“配置不完整”的条目仅提供资源中已有的阵容说明与方案码。</p>
          <div v-if="section === 'bounty' && query" class="banner">线索匹配：<span v-for="(clues, name) in data.clues" :key="name"><template v-if="`${name} ${clues}`.includes(query)">{{ name }}（{{ clues.join('、') }}）；</template></span></div>
          <table class="tbl"><thead><tr><th>名称 / 编号</th><th>信息</th><th>详情</th></tr></thead><tbody>
            <tr v-for="(r, i) in visible" :key="r.id || r.instance_id || i">
              <td><span v-if="section === 'shikigami' && r.avatar" class="catalog-avatar"><img :src="assetUrl(r.avatar)" :alt="''" loading="lazy" /></span><span v-if="section === 'collections' && r.image" class="catalog-avatar"><img :src="assetUrl(r.image)" :alt="''" loading="lazy" /></span>{{ r.name || r.title || r.stage || r.id }}<small v-if="r.id"> · {{ r.id }}</small></td>
              <td>
                <template v-if="section === 'shikigami'">{{ r.rarity }} · 持有 {{ r.owned.count }} · 最高 {{ r.owned.max_level }} 级</template>
                <template v-else-if="section === 'presets'">{{ r.souls.length }} 枚 · 御魂速度合计 {{ r.speed }}</template>
                <template v-else-if="section === 'lineup'">{{ r.compositionText }} · {{ r.difficulty?.displayLabel }} · {{ r.configurationComplete ? '资源标记配置完整' : '配置不完整' }}</template>
                <template v-else-if="section === 'bounty'">{{ r.category }} · {{ r.encounters?.length || 0 }} 个位置</template>
                <template v-else-if="section === 'collections'">{{ r.kind }} · {{ r.category }} · {{ r.owned ? '已拥有' : '未拥有' }} · {{ r.owner }}</template>
                <template v-else-if="section === 'cards'">{{ r.star }} 星 · {{ r.count }} 张</template>
                <template v-else-if="section === 'members'">{{ r.position }} · {{ r.level }} 级 · 周功勋 {{ r.weekly_honor }} · 最后在线 {{ r.last_seen_iso || '未知' }}</template>
              </td>
              <td><button class="btn" :disabled="busy" @click="detail(r)">详情</button></td>
            </tr>
          </tbody></table>
          <p v-if="!rows.length" class="empty">没有匹配的数据；未读取的数据不代表游戏中不存在。</p>
          <div class="filters"><button class="btn" :disabled="page === 0" @click="page--">上一页</button><span>{{ page + 1 }} / {{ Math.max(1, Math.ceil(rows.length / 40)) }}</span><button class="btn" :disabled="(page + 1) * 40 >= rows.length" @click="page++">下一页</button></div>
          <details v-if="section === 'cards'"><summary>自有与寄养状态（快照原始字段）</summary><pre>{{ pretty(data.status) }}</pre></details>
        </div>
      </template>
    </template>
    <dialog ref="dialog" class="catalog-detail"><template v-if="selected">
      <div class="detail-head">
        <span v-if="section === 'shikigami' && selected.avatar" class="catalog-avatar catalog-avatar-detail"><img :src="assetUrl(selected.avatar)" :alt="''" /></span>
        <div class="detail-title">
          <h3>{{ selected.name || selected.title || selected.stage }}</h3>
          <p v-if="section === 'shikigami'" class="page-sub">稀有度 {{ selected.rarity || "未知" }} · 图鉴编号 {{ selected.id }}</p>
        </div>
        <button class="btn detail-close" type="button" @click="dialog?.close()">关闭</button>
      </div>
      <template v-if="section === 'shikigami'">
        <h4>资源面板 <span class="detail-hint">（非当前实例装备面板）</span></h4>
        <div v-if="panelStats.length" class="panel-grid">
          <div v-for="stat in panelStats" :key="stat.key" class="panel-stat">
            <span class="panel-label">{{ stat.label }}</span>
            <b>{{ stat.value }}</b>
            <span v-if="stat.grade" class="panel-grade">{{ stat.grade }} 级</span>
          </div>
        </div>
        <p v-else class="empty">当前资源目录没有该式神的面板字段。</p>

        <h4>技能 <span class="detail-hint">（共 {{ selected.skills?.length || 0 }} 个）</span></h4>
        <div v-if="selected.skills?.length" class="skill-list">
          <article v-for="s in selected.skills" :key="skillIdOf(s)" class="skill-card">
            <div class="skill-head">
              <b>{{ s.name }}</b>
              <span class="tag gray">{{ s.type || "技能" }}</span>
              <span class="detail-hint">鬼火消耗 {{ s.energyCost ?? 0 }}</span>
            </div>
            <p class="skill-desc">{{ s.baseEffect || "暂无技能说明" }}</p>
            <div v-if="s.upgrades?.length" class="skill-upgrades">
              <div v-for="(up, idx) in s.upgrades" :key="idx" class="skill-upgrade">
                <span class="tag gray">Lv.{{ idx + 2 }}</span>
                <span>{{ up }}</span>
              </div>
            </div>
          </article>
        </div>
        <p v-else class="empty">当前目录没有该式神的技能数据。</p>

        <h4>持有实例 {{ selected.owned?.count ?? 0 }} <span class="detail-hint">（源快照未提供式神星级）</span></h4>
        <p v-if="!selected.owned?.instances?.length" class="empty">当前快照中未读取到持有实例。</p>
        <table v-else class="tbl">
          <thead><tr><th>实例 ID</th><th>等级</th><th>状态</th><th>技能等级</th></tr></thead>
          <tbody>
            <tr v-for="r in selected.owned.instances" :key="r.instanceId">
              <td>{{ r.instanceId }}</td>
              <td>{{ r.level }} 级</td>
              <td>
                <span class="tag" :class="r.awakened ? 'ok' : 'gray'">{{ r.awakened ? "已觉醒" : "未觉醒" }}</span>
                <span class="tag gray">{{ r.locked ? "已锁定" : "未锁定" }}</span>
              </td>
              <td>{{ instanceSkillText(r) }}</td>
            </tr>
          </tbody>
        </table>

        <h4>传记 <span class="detail-hint">（资源内容，不代表解锁状态）</span></h4>
        <p v-if="!biographyEntries.length" class="empty">当前目录没有该式神的传记资源。</p>
        <div v-else class="bio-list">
          <article v-for="(bio, idx) in biographyEntries" :key="bio.index ?? idx" class="bio-card">
            <div class="bio-head">
              <b>传记 {{ bio.index ?? idx + 1 }}</b>
              <span v-if="bio.condition" class="detail-hint">{{ bio.condition }}</span>
            </div>
            <p v-if="bio.text" class="bio-text">{{ bio.text }}</p>
            <p v-if="bio.rewards?.length" class="bio-reward">解锁奖励：{{ bio.rewards.map(biographyReward).join("、") }}</p>
          </article>
        </div>
      </template>
      <template v-else-if="section === 'presets'"><p>预设成员，不是当前装备</p><table class="tbl"><thead><tr><th>御魂 ID</th><th>套装/号位</th><th>属性</th></tr></thead><tbody><tr v-for="s in selected.souls" :key="s.id"><td>{{ s.id }}</td><td>{{ s.missing ? '快照缺失' : `${s.set} · ${s.slot}号位 +${s.level}` }}</td><td>{{ s.main_attr }} {{ s.main_value }}<p>{{ s.sub_attrs?.map((a: any[]) => `${a[0]} ${a[2] === '%' ? Number(a[1]).toFixed(2) : a[1]}${a[2]}`).join(' / ') }}</p></td></tr></tbody></table></template>
      <template v-else-if="section === 'bounty'"><div v-for="e in selected.encounters" :key="e.position"><h4>{{ e.position }}</h4><p v-for="(enemy, i) in e.enemies" :key="i">{{ enemy.name }} × {{ enemy.count }} {{ enemy.difficulty }}</p></div></template>
      <template v-else-if="section === 'collections'"><span v-if="selected.image" class="catalog-avatar catalog-avatar-detail"><img :src="assetUrl(selected.image)" :alt="''" /></span><h4>{{ selected.name }}</h4><pre>{{ pretty(selected) }}</pre></template>
      <template v-else-if="section === 'lineup'"><p>{{ selected.compositionText }}</p><p>{{ selected.notes }}</p><p>整理：{{ selected.curator }} · 来源：{{ selected.source?.title }}</p><p>方案码（仅展示，不执行导入）</p><pre>{{ selected.schemeCode }}</pre><p>{{ selected.configurationComplete ? '资源标记配置完整' : '配置不完整，无法据此复现完整配装' }}</p><details><summary>资源字段</summary><pre>{{ pretty(selected) }}</pre></details></template>
      <pre v-else>{{ pretty(selected) }}</pre>
    </template></dialog>
  </div>
</template>

<style scoped>
.filters { display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin:12px 0; }
.filters .input { width:auto; min-width:140px; }
.catalog-detail { margin:auto; width:min(900px, 94vw); max-height:85vh; overflow:auto; padding:24px; background:var(--card); color:var(--ink); border:1px solid var(--line); border-radius:12px; }
.catalog-detail::backdrop { background:#0006; }
.catalog-detail h4 { display:flex; align-items:baseline; gap:8px; margin:20px 0 10px; }
.detail-head { position:relative; display:flex; align-items:center; gap:14px; padding-right:76px; padding-bottom:14px; border-bottom:1px solid var(--line); }
.detail-title { min-width:0; }
.detail-title h3 { margin:0 0 4px; font-size:20px; }
.detail-title .page-sub { margin:0; }
.detail-close { position:absolute; right:0; top:0; }
.detail-hint { color:var(--ink-3); font-size:12.5px; font-weight:400; }
.panel-grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(128px, 1fr)); gap:8px; }
.panel-stat { position:relative; display:flex; flex-direction:column; gap:3px; padding:10px 12px; border:1px solid var(--line); border-radius:8px; background:var(--soft); }
.panel-label { color:var(--ink-3); font-size:12px; }
.panel-stat b { font-size:16px; }
.panel-grade { position:absolute; right:8px; top:8px; padding:1px 6px; border-radius:999px; background:var(--card); border:1px solid var(--line); color:var(--ink-2); font-size:11px; }
.skill-list, .bio-list { display:flex; flex-direction:column; gap:10px; }
.skill-card, .bio-card { padding:12px 14px; border:1px solid var(--line); border-radius:9px; background:var(--soft); }
.skill-head, .bio-head { display:flex; align-items:center; flex-wrap:wrap; gap:8px; }
.skill-head b, .bio-head b { font-size:14px; }
.skill-desc, .bio-text { margin:8px 0 0; white-space:pre-wrap; overflow-wrap:anywhere; line-height:1.7; font-size:13px; }
.skill-upgrades { display:flex; flex-direction:column; gap:5px; margin-top:9px; padding-top:9px; border-top:1px dashed var(--line); }
.skill-upgrade { display:flex; align-items:flex-start; gap:7px; font-size:12.5px; line-height:1.55; color:var(--ink-2); }
.bio-reward { margin:8px 0 0; font-size:12.5px; color:var(--ink-2); }
pre { white-space:pre-wrap; overflow-wrap:anywhere; font-size:13px; }
td { overflow-wrap:anywhere; }
.catalog-avatar { display:inline-flex; width:32px; height:32px; vertical-align:middle; margin-right:8px; border-radius:4px; overflow:hidden; background:var(--soft); }
.catalog-avatar img { width:100%; height:100%; object-fit:cover; }
.catalog-avatar-detail { width:64px; height:64px; margin:0; flex:none; border-radius:8px; }
</style>
