// 全局共享状态：当前角色、角色列表、引擎状态。
import { reactive, ref } from "vue";
import { engineRequest, engineStatus, setEngineCharacter, type EngineInfo } from "./api";
import type { Character } from "./types";

export const state = reactive({
  characters: [] as Character[],
  currentId: "" as string,
  characterRevision: 0,
  engine: {
    ready: false, port: 0, version: "",
    error: "", pid: 0, restarts: 0, launch: "",
  } as EngineInfo,
  loading: false,
  // 小工具仅保留阵容助手，原默认值 "multi" 已注释。
  // currentTool: "multi" as string,
  currentTool: "lineup" as string,
});

export const current = ref<Character | null>(null);

export function setCurrent(id: string) {
  state.currentId = id;
  setEngineCharacter(id);
  current.value = state.characters.find((c) => c.id === id) ?? null;
}

export async function refreshEngine() {
  state.engine = await engineStatus();
}

/** 轮询直到引擎就绪（窗口可能比引擎握手先挂载）。 */
export async function waitEngineReady(maxTries = 30, intervalMs = 800) {
  for (let i = 0; i < maxTries; i++) {
    try {
      state.engine = await engineStatus();
      if (state.engine.ready) return true;
    } catch {
      /* Rust 尚未返回也继续重试 */
    }
    await new Promise((r) => setTimeout(r, intervalMs));
  }
  return state.engine.ready;
}

export function latestSavedCharacter() {
  const timestamp = (character: Character) => Date.parse(character.source_captured_at ?? "");
  return state.characters.filter((row) => row.enabled && !row.demo)
    .reduce<Character | undefined>((latest, row) => {
      if (!latest) return row;
      const incoming = timestamp(row), current = timestamp(latest);
      if (Number.isFinite(incoming) || Number.isFinite(current)) {
        return Number.isFinite(incoming) && (!Number.isFinite(current) || incoming > current) ? row : latest;
      }
      return (Date.parse(row.last_update) || 0) > (Date.parse(latest.last_update) || 0) ? row : latest;
    }, undefined);
}

export async function loadCharacters({ preferLatest = false } = {}) {
  try {
    const chars = await engineRequest<Character[]>("GET", "/characters");
    state.characters = Array.isArray(chars) ? chars : [];
    const selected = state.characters.find((c) => c.id === state.currentId);
    const first = latestSavedCharacter() ?? state.characters[0];
    setCurrent((preferLatest ? first : selected ?? first)?.id ?? "");
  } catch (e) {
    console.error("loadCharacters", e);
  }
}

export function fmt(n: number | null | undefined): string {
  if (n === null || n === undefined) return "—";
  return n.toLocaleString("zh-CN");
}

export function fmtWan(n: number): string {
  if (n >= 10000) return (n / 10000).toLocaleString("zh-CN", { maximumFractionDigits: 1 }) + "万";
  return n.toLocaleString("zh-CN");
}
