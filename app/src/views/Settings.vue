<script setup lang="ts">
import { onMounted, ref } from "vue";
import Icon from "../components/Icon.vue";
import { engineRequest, engineRestart, inTauri } from "../api";
import { state, refreshEngine } from "../store";

const dataDir = ref("…");
const restarting = ref(false);

onMounted(async () => {
  try {
    const h = await engineRequest<any>("GET", "/health");
    dataDir.value = h.data_dir ?? "未知";
  } catch {
    dataDir.value = "引擎未就绪";
  }
});

async function restart() {
  if (!inTauri) return;
  restarting.value = true;
  try {
    await engineRestart();
    await refreshEngine();
  } finally {
    restarting.value = false;
  }
}

const faqs: [string, string][] = [
  // 常见问题已按需求注释禁用
  // ["数据存在哪里？", "角色快照保存在本地。数据目录可在运行状态中查看。"],
  // ["如何导入和备份？", "打开「数据读取」，上传兼容格式的 JSON 文件或下载示例。导出的全部角色备份可在另一台电脑上导入。"],
  // ["重复导入会发生什么？", "相同角色 ID 下，文件中已选的数据组会更新。其余数据保留。"],
];
const openFaq = ref(-1);
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <div class="page-title">帮助 / 设置</div>
        <div class="page-sub">本地引擎和文件说明</div>
      </div>
    </div>

    <div class="grid-2" style="align-items: start">
      <div class="card">
        <h3>运行状态</h3>
        <div style="margin-top: 12px">
          <div class="kv"><span class="k">引擎版本</span><span class="v">v{{ state.engine.version || "—" }}</span></div>
          <div class="kv"><span class="k">监听端口</span><span class="v">{{ state.engine.port || "—" }}</span></div>
          <div class="kv"><span class="k">启动方式</span><span class="v">{{ state.engine.launch || "—" }}</span></div>
          <div class="kv"><span class="k">自动重启</span><span class="v">{{ state.engine.restarts }} 次</span></div>
          <div class="kv"><span class="k">数据目录</span><span class="v" style="font-size: 12px">{{ dataDir }}</span></div>
        </div>
        <button class="btn primary" style="margin-top: 16px" :disabled="!inTauri || restarting" @click="restart">
          <Icon name="refresh" :size="15" /> {{ restarting ? "重启中…" : "重启引擎" }}
        </button>
        <div v-if="!inTauri" style="color: var(--ink-3); font-size: 12.5px; margin-top: 8px">
          浏览器开发模式下不可用（引擎重启由桌面端 Rust 管理）。
        </div>
      </div>

      <div class="card">
        <h3>常见问题</h3>
        <div
          v-for="(f, i) in faqs"
          :key="i"
          style="border-bottom: 1px solid var(--line); padding: 12px 0; cursor: pointer"
          @click="openFaq = openFaq === i ? -1 : i"
        >
          <div style="font-weight: 700; display: flex; justify-content: space-between">
            {{ f[0] }}
            <span style="color: var(--ink-3)">{{ openFaq === i ? "−" : "+" }}</span>
          </div>
          <div v-if="openFaq === i" style="color: var(--ink-2); font-size: 13.5px; margin-top: 8px; line-height: 1.8">
            {{ f[1] }}
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
