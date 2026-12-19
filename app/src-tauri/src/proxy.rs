//! Rust ⇄ Python 通信桥。
//!
//! * 控制面：前端 `invoke("engine_request", { method, path, body })` → Rust 带令牌转发到引擎 REST
//! * 令牌只存在于 Rust 进程内，不下发到 WebView

use std::sync::Arc;
use std::time::Duration;

use serde_json::Value;
use tauri::{AppHandle, State};
use tokio::time::sleep;

use crate::engine::{EngineInfo, EngineManager};

pub struct AppState {
    pub manager: Arc<EngineManager>,
}

impl AppState {
    pub fn engine(&self) -> EngineInfo {
        self.manager.snapshot()
    }
}

#[derive(Debug, thiserror::Error)]
enum BridgeError {
    #[error("引擎尚未就绪：{0}")]
    NotReady(String),
    #[error("请求失败：{0}")]
    Request(String),
}

impl From<BridgeError> for String {
    fn from(e: BridgeError) -> String {
        e.to_string()
    }
}

pub(crate) fn base_url(info: &EngineInfo) -> String {
    format!("http://127.0.0.1:{}", info.port)
}

fn client() -> reqwest::Client {
    reqwest::Client::builder()
        .timeout(Duration::from_secs(60))
        .build()
        .expect("reqwest client")
}

/// 引擎状态（前端启动时轮询/订阅）。
#[tauri::command]
pub fn engine_status(state: State<AppState>) -> EngineInfo {
    state.engine()
}

/// 手动重启引擎。
#[tauri::command]
pub async fn engine_restart(
    app: AppHandle,
    state: State<'_, AppState>,
) -> Result<EngineInfo, String> {
    let manager = state.manager.clone();
    tauri::async_runtime::spawn_blocking(move || manager.stop())
        .await
        .map_err(|error| error.to_string())?;
    sleep(Duration::from_millis(300)).await;
    state.manager.start(&app).map_err(|e| e.to_string())?;
    for _ in 0..40 {
        sleep(Duration::from_millis(250)).await;
        let info = state.engine();
        if info.ready {
            return Ok(info);
        }
    }
    Ok(state.engine())
}

/// 通用 REST 代理。`path` 例如 `/characters`、`/souls/inventory?slot=2`。
#[tauri::command]
pub async fn engine_request(
    state: State<'_, AppState>,
    method: String,
    path: String,
    body: Option<Value>,
) -> Result<Value, String> {
    let info = state.engine();
    if !info.ready {
        return Err(BridgeError::NotReady(info.error.clone()).into());
    }
    if !path.starts_with('/') {
        return Err("path 必须以 / 开头".into());
    }

    let method = reqwest::Method::from_bytes(method.to_uppercase().as_bytes())
        .map_err(|e| format!("非法 HTTP 方法: {e}"))?;
    let url = format!("{}{}", base_url(&info), path);
    let mut req = client()
        .request(method, &url)
        .header("X-Engine-Token", &info.token);

    if let Some(b) = body {
        req = req.json(&b);
    }

    let resp = req
        .send()
        .await
        .map_err(|e| BridgeError::Request(e.to_string()))?;
    let status = resp.status();
    let value = resp
        .json::<Value>()
        .await
        .map_err(|e| BridgeError::Request(format!("{status} {e}")))?;

    if !status.is_success() {
        return Err(BridgeError::Request(format!("{status}: {value}")).into());
    }
    Ok(value)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn base_url_uses_port() {
        let info = EngineInfo {
            port: 55488,
            ..Default::default()
        };
        assert_eq!(base_url(&info), "http://127.0.0.1:55488");
    }

    #[test]
    fn error_messages_are_actionable() {
        let e = BridgeError::NotReady("令牌失效".into());
        assert!(e.to_string().contains("引擎尚未就绪"));
        assert!(e.to_string().contains("令牌失效"));
    }
}
