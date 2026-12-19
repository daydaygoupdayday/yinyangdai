import { ref } from "vue";
import { invoke } from "@tauri-apps/api/core";
import { engineRequest, inTauri } from "./api";
import { loadCharacters, setCurrent, state } from "./store";

export const captureGroups = ["御魂", "式神与契灵", "道具与外观", "结界卡", "寮信息", "任务记录"];
export const mumuGroups = ["souls", "heroes", "items", "realmCards", "guild", "taskRecords"] as const;
export type MumuGroup = typeof mumuGroups[number];
export const mumuEmulators = [
  { value: "auto", label: "自动检测" },
  { value: "mumu", label: "MuMu" },
  { value: "ldplayer", label: "雷电模拟器" },
] as const;
export type MumuEmulator = typeof mumuEmulators[number]["value"];

export type LocalCapture = {
  id: string; revision: string; name: string; server: string; origin: string;
  captured_at: string; completeness: string; soul_count: number | null; last_read_capture: string | null;
  file: string; raw_mumu: boolean;
};
export type LocalReadResult = {
  imported: { id: string; name: string; domains: string[] }[];
  captured_at?: string; missing_groups?: string[]; unchanged?: boolean;
};

export type MumuSnapshotSources = {
  directory: string;
  items: { name: string; modifiedMs: number; size: number }[];
};
export type MumuReadProgress = { taskId: string; stage: string; percent: number; message: string };
export type MumuReadError = { code: string; stage: string; message: string; detail?: string };
type MumuReadResult = LocalReadResult & { soul_count: number; counts: Record<string, number> };
export type MumuFileResult = { source: string; result: MumuReadResult } | { source: string; error: unknown };

export function listMumuSnapshotSources() {
  return invoke<MumuSnapshotSources>("list_mumu_snapshot_sources");
}

export function openCaptureDirectory() {
  return invoke<void>("open_capture_directory");
}

export function cancelMumuRead(taskId: string) {
  return invoke<boolean>("cancel_mumu_read_task", { taskId });
}

type Sources = { items: LocalCapture[]; available: boolean; directory: string };
export const localSources = ref<Sources | null>(null);
export const followLocalCaptures = ref(true);
export const automaticReadMessage = ref("");
export const localReadBusy = ref(false);
export const waitingForLocalCapture = ref(false);
let scanRequest: Promise<LocalCapture[]> | undefined;

export function scanLocalCaptures() {
  if (!scanRequest) {
    scanRequest = engineRequest<Sources>("GET", "/characters/local-captures")
      .then((result) => {
        localSources.value = result;
        return result.items;
      })
      .finally(() => { scanRequest = undefined; });
  }
  return scanRequest;
}

export async function applyCharacterRead(result: LocalReadResult) {
  if (!result.unchanged) {
    await loadCharacters();
    state.characterRevision++;
  }
  setCurrent(result.imported[0].id);
}

export async function importLocalCapture(capture: LocalCapture, groups: string[]) {
  if (localReadBusy.value) return;
  if (capture.raw_mumu && !inTauri) throw new Error("原始 MuMu 快照请在桌面版读取");
  localReadBusy.value = true;
  try {
    const result = capture.raw_mumu
      ? await invoke<LocalReadResult>("start_mumu_read_task", {
          taskId: crypto.randomUUID(), source: capture.file,
          groups: mumuGroups.filter((_key, index) => groups.includes(captureGroups[index])),
        })
      : await engineRequest<LocalReadResult>("POST", "/characters/local-captures/read", {
          revision: capture.revision, groups,
        });
    await applyCharacterRead(result);
    if (localSources.value && result.captured_at) {
      const displayed = localSources.value.items.find((item) => item.id === capture.id);
      if (displayed) displayed.last_read_capture = result.captured_at;
    }
    return result;
  } finally {
    localReadBusy.value = false;
  }
}

export async function readMumuSnapshots(
  sources: string[],
  groups: MumuGroup[],
  isCancelled: () => boolean,
  onFile: (taskId: string, index: number) => void,
) {
  if (localReadBusy.value) return;
  localReadBusy.value = true;
  const reports: MumuFileResult[] = [];
  try {
    for (const [index, source] of sources.entries()) {
      if (isCancelled()) break;
      const taskId = crypto.randomUUID();
      onFile(taskId, index);
      try {
        const result = await invoke<MumuReadResult>("start_mumu_read_task", { taskId, source, groups });
        reports.push({ source, result });
      } catch (error) {
        reports.push({ source, error });
      }
    }
    const completed = reports.flatMap((report) => "result" in report ? [report.result] : []);
    const latest = completed[completed.length - 1];
    if (latest) {
      await applyCharacterRead({ ...latest, unchanged: completed.every((item) => item.unchanged) });
    }
    void scanLocalCaptures().catch(() => {});
    return reports;
  } finally {
    localReadBusy.value = false;
  }
}

export function readMumuDirect(taskId: string, groups: MumuGroup[], emulator: MumuEmulator = "auto") {
  return invoke<MumuReadResult>("start_mumu_direct_read", { taskId, groups, emulator });
}

export function followNewLocalCaptures() {
  const attempted = new Map<string, string>();
  let running = false;
  let stopped = false;

  async function check() {
    if (running || !state.engine.ready || stopped) return;
    running = true;
    try {
      const rows = await scanLocalCaptures();
      if (stopped || waitingForLocalCapture.value || localReadBusy.value || !followLocalCaptures.value) return;
      if (!rows.length) {
        automaticReadMessage.value = "等待新账号的本机快照。游戏登录后需有新的导出文件。";
        return;
      }
      const lastImported = Math.max(-Infinity, ...state.characters.flatMap((character) => {
        const captured = Date.parse(character.source_captured_at ?? "");
        return !character.demo && Number.isFinite(captured) ? [captured] : [];
      }));
      for (const row of rows) {
        if (stopped || waitingForLocalCapture.value || localReadBusy.value || !followLocalCaptures.value) break;
        const captured = Date.parse(row.captured_at);
        const stored = Date.parse(row.last_read_capture ?? "");
        if ((row.raw_mumu && !inTauri) || captured <= lastImported || captured <= stored ||
            attempted.get(row.id) === row.revision) continue;
        attempted.set(row.id, row.revision);
        automaticReadMessage.value = `发现 ${row.name} 的新快照，正在读取…`;
        try {
          const result = await importLocalCapture(row, captureGroups);
          if (result) {
            automaticReadMessage.value = `已显示 ${row.name} 的快照`;
            break;
          }
        } catch (reason) {
          const message = typeof reason === "object" && reason && "message" in reason ? reason.message : reason;
          automaticReadMessage.value = `自动读取失败 · ${String(message)}`;
        }
      }
      if (!automaticReadMessage.value) automaticReadMessage.value = "当前显示本机快照，收到新账号的导出后会自动切换。";
    } catch {
      // 页面上的“刷新来源”会报告连接错误。后台检查在下个周期继续。
    } finally {
      running = false;
    }
  }

  void check();
  const interval = setInterval(check, 3000);
  return () => { stopped = true; clearInterval(interval); };
}
