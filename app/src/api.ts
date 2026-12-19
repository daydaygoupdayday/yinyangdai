// 桌面版走 Tauri 代理，浏览器开发环境走 Vite 的本地引擎代理。
import { invoke } from "@tauri-apps/api/core";

export interface EngineInfo {
  ready: boolean;
  port: number;
  version: string;
  error: string;
  pid: number;
  restarts: number;
  launch: string;
}

const inTauri =
  "__TAURI_INTERNALS__" in window;

let activeCharacter = "";
let enginePort = 0;

export function setEngineCharacter(id: string) {
  activeCharacter = id;
}

/**
 * Turn an engine-relative resource path (`/catalog/assets/x.webp`) into a URL the
 * WebView can load.  Browser dev builds go through the Vite `/api` proxy; the
 * desktop build talks to the loopback engine directly, so the port is required.
 */
export function assetUrl(path: string): string {
  if (!path) return "";
  if (/^https?:\/\//i.test(path) || path.startsWith("data:")) return path;
  const normalised = path.startsWith("/") ? path : `/${path}`;
  if (inTauri) return enginePort ? `http://127.0.0.1:${enginePort}${normalised}` : normalised;
  return `/api${normalised}`;
}

export async function engineRequest<T = any>(
  method: string,
  path: string,
  body?: unknown,
): Promise<T> {
  if (activeCharacter && /^\/(souls|assets|analysis|tasks|guild|profile|catalog)(\/|\?|$)/.test(path)) {
    const url = new URL(path, "http://localhost");
    if (!url.searchParams.has("char_id")) url.searchParams.set("char_id", activeCharacter);
    path = url.pathname + url.search;
  }
  if (inTauri) {
    return invoke<T>("engine_request", { method, path, body: body ?? null });
  }
  const response = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(path === "/health" ? 2500 : 60000),
  });
  const value = await response.json().catch(() => undefined);
  if (!response.ok || value === undefined) {
    throw new Error(typeof value?.detail === "string" ? value.detail : `引擎请求失败（${response.status}）`);
  }
  return value as T;
}

export async function engineStatus(): Promise<EngineInfo> {
  if (inTauri) {
    const info = await invoke<EngineInfo>("engine_status");
    enginePort = info.ready ? info.port : 0;
    return info;
  }
  try {
    const health = await engineRequest<{ ok: boolean; version: string }>("GET", "/health");
    return { ready: health.ok, port: 0, version: health.version, error: "", pid: 0, restarts: 0, launch: "浏览器" };
  } catch {
    return { ready: false, port: 0, version: "", error: "无法连接本地引擎", pid: 0, restarts: 0, launch: "浏览器" };
  }
}

export async function engineRestart(): Promise<EngineInfo> {
  if (inTauri) return invoke("engine_restart");
  return engineStatus();
}

export { inTauri };
