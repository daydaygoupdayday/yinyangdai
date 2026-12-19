//! 阴阳代复刻 — Python 引擎子进程托管。
//!
//! 与 yys-main 同构：随机端口 + 一次性令牌注入，解析 stdout 握手行，
//! 崩溃自动重启（指数退避），退出优雅停止（POST /shutdown → 超时强杀）。

use std::io::{self, BufRead, BufReader};
#[cfg(windows)]
use std::os::windows::process::CommandExt;
use std::path::PathBuf;
use std::process::{Child, Command as StdCommand, Stdio};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

use rand::Rng;
use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter};

/// 引擎就绪状态。令牌仅供 Rust 代理使用。
#[derive(Clone, Default, Serialize, Deserialize)]
pub struct EngineInfo {
    pub ready: bool,
    pub port: u16,
    #[serde(skip)]
    pub token: String,
    pub version: String,
    pub error: String,
    pub pid: u32,
    pub restarts: u32,
    pub launch: String,
}

pub struct EngineManager {
    info: Arc<Mutex<EngineInfo>>,
    child: Arc<Mutex<Option<Child>>>,
    stopping: Arc<Mutex<bool>>,
    max_restarts: u32,
}

impl Default for EngineManager {
    fn default() -> Self {
        Self::new(5)
    }
}

impl EngineManager {
    pub fn new(max_restarts: u32) -> Self {
        Self {
            info: Arc::new(Mutex::new(EngineInfo::default())),
            child: Arc::new(Mutex::new(None)),
            stopping: Arc::new(Mutex::new(false)),
            max_restarts,
        }
    }

    pub fn snapshot(&self) -> EngineInfo {
        self.info.lock().expect("engine info poisoned").clone()
    }

    /// 启动引擎进程，并在后台线程解析握手与监督退出。
    pub fn start(&self, app: &AppHandle) -> Result<(), String> {
        *self.stopping.lock().expect("stopping poisoned") = false;

        let port = 0;
        let token = random_token();

        let (mut cmd, label) = resolve_engine_cmd(port, &token).ok_or_else(|| {
            "找不到可用的引擎启动方式：设置 YINYANGDAI_ENGINE_CMD（如 `python -m yinyangdai_engine`），或先构建 sidecar".to_string()
        })?;
        #[cfg(windows)]
        cmd.creation_flags(0x08000000); // CREATE_NO_WINDOW

        let mut child = cmd
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit())
            .spawn()
            .map_err(|e| format!("启动引擎失败（{label}）: {e}"))?;
        let pid = child.id();
        let stdout = child.stdout.take();
        log::info!("引擎已启动 pid={pid} port={port} launch={label}");

        *self.child.lock().expect("child poisoned") = Some(child);
        {
            let mut info = self.info.lock().expect("info poisoned");
            *info = EngineInfo {
                port,
                token,
                pid,
                launch: label.clone(),
                ..Default::default()
            };
        }
        let _ = app.emit("engine://status", self.snapshot());

        if let Some(out) = stdout {
            let ctx = WatchCtx {
                app: app.clone(),
                info: self.info.clone(),
                child: self.child.clone(),
                stopping: self.stopping.clone(),
                max_restarts: self.max_restarts,
            };
            thread::spawn(move || supervise(out, ctx));
        }
        Ok(())
    }

    /// 优雅停止：先请求引擎自杀，超时后强杀子进程。
    pub fn stop(&self) {
        *self.stopping.lock().expect("stopping poisoned") = true;
        let info = self.snapshot();
        if info.ready && info.port > 0 {
            if let Ok(client) = reqwest::blocking::Client::builder()
                .timeout(Duration::from_secs(3))
                .build()
            {
                let url = format!("http://127.0.0.1:{}/shutdown", info.port);
                let _ = client
                    .post(url)
                    .header("X-Engine-Token", &info.token)
                    .send();
                thread::sleep(Duration::from_millis(900));
            }
        }
        if let Some(mut child) = self.child.lock().expect("child poisoned").take() {
            let _ = child.kill();
            let _ = child.wait();
            log::info!("引擎子进程已回收");
        }
    }
}

struct WatchCtx {
    app: AppHandle,
    info: Arc<Mutex<EngineInfo>>,
    child: Arc<Mutex<Option<Child>>>,
    stopping: Arc<Mutex<bool>>,
    max_restarts: u32,
}

/// 读引擎 stdout：握手行更新状态，其余行转发为日志；流关闭即视为进程退出。
fn supervise(out: std::process::ChildStdout, ctx: WatchCtx) {
    let mut reader = BufReader::new(out);
    let mut buffer = Vec::new();
    loop {
        let text = match read_engine_line(&mut reader, &mut buffer) {
            Ok(Some(text)) => text,
            Ok(None) => break,
            Err(e) => {
                log::warn!("读取引擎 stdout 结束: {e}");
                break;
            }
        };
        if let Some(payload) = parse_handshake(&text) {
            {
                let mut i = ctx.info.lock().expect("info poisoned");
                i.ready = payload.ready;
                if let Some(p) = payload.port {
                    i.port = p;
                }
                i.version = payload.version.unwrap_or_default();
                i.error = payload.error.unwrap_or_default();
            }
            let _ = ctx.app.emit("engine://status", snapshot_of(&ctx.info));
            continue;
        }
        let _ = ctx
            .app
            .emit("engine://log", serde_json::json!({ "line": text }));
    }

    let exit_code = ctx
        .child
        .lock()
        .expect("child poisoned")
        .as_mut()
        .and_then(|c| c.wait().ok())
        .and_then(|s| s.code());
    let _ = ctx
        .app
        .emit("engine://exited", serde_json::json!({ "code": exit_code }));
    log::warn!("引擎进程退出 code={exit_code:?}");

    if *ctx.stopping.lock().expect("stopping poisoned") {
        return;
    }
    restart_with_backoff(ctx);
}

fn read_engine_line(reader: &mut impl BufRead, buffer: &mut Vec<u8>) -> io::Result<Option<String>> {
    buffer.clear();
    if reader.read_until(b'\n', buffer)? == 0 {
        return Ok(None);
    }
    if buffer.last() == Some(&b'\n') {
        buffer.pop();
        if buffer.last() == Some(&b'\r') {
            buffer.pop();
        }
    }
    Ok(Some(String::from_utf8_lossy(buffer).into_owned()))
}

fn restart_with_backoff(ctx: WatchCtx) {
    for attempt in 1..=ctx.max_restarts {
        thread::sleep(Duration::from_millis(600 * attempt as u64 * 2));
        {
            let mut i = ctx.info.lock().expect("info poisoned");
            i.ready = false;
            i.restarts = attempt;
            i.error = format!("引擎异常退出，正在第 {attempt} 次重启…");
        }
        let _ = ctx.app.emit("engine://status", snapshot_of(&ctx.info));

        let mgr = EngineManager {
            info: ctx.info.clone(),
            child: ctx.child.clone(),
            stopping: ctx.stopping.clone(),
            max_restarts: 0,
        };
        match mgr.start(&ctx.app) {
            Ok(()) => {
                log::info!("引擎重启成功 attempt={attempt}");
                return;
            }
            Err(e) => log::warn!("引擎重启失败 attempt={attempt}: {e}"),
        }
    }
    {
        let mut i = ctx.info.lock().expect("info poisoned");
        i.error = "引擎反复崩溃，已停止自动重启。请查看日志。".into();
    }
    let _ = ctx.app.emit("engine://status", snapshot_of(&ctx.info));
}

fn snapshot_of(info: &Arc<Mutex<EngineInfo>>) -> EngineInfo {
    info.lock().expect("info poisoned").clone()
}

#[derive(Deserialize)]
struct Handshake {
    ready: bool,
    port: Option<u16>,
    version: Option<String>,
    error: Option<String>,
}

fn parse_handshake(line: &str) -> Option<Handshake> {
    let trimmed = line.trim();
    if !trimmed.starts_with('{') || !trimmed.contains("\"ready\"") {
        return None;
    }
    serde_json::from_str::<Handshake>(trimmed).ok()
}

fn random_token() -> String {
    const ALPHABET: &[u8] = b"abcdefghijklmnopqrstuvwxyz0123456789";
    let mut rng = rand::thread_rng();
    (0..40)
        .map(|_| ALPHABET[rng.gen_range(0..ALPHABET.len())] as char)
        .collect()
}

pub(crate) fn data_dir() -> PathBuf {
    if let Some(path) = std::env::var_os("YINYANGDAI_DATA_DIR") {
        if !path.is_empty() {
            return PathBuf::from(path);
        }
    }
    dirs::data_local_dir()
        .unwrap_or_else(|| PathBuf::from("."))
        .join("com.yinyangdai.clone")
}

/// 引擎启动方式解析（按优先级）：
/// 1. `YINYANGDAI_ENGINE_CMD` 环境变量（开发覆盖，形如 `python -m yinyangdai_engine`）
/// 2. 与主程序同目录的打包 sidecar `yinyangdai-engine[.exe]`
/// 3. 工作区开发布局 `../.venv` 或 `engine/.venv` 的 python -m yinyangdai_engine
fn resolve_engine_cmd(port: u16, token: &str) -> Option<(StdCommand, String)> {
    let extra = vec![
        "--port".to_string(),
        port.to_string(),
        "--token".to_string(),
        token.to_string(),
        "--data-dir".to_string(),
        data_dir().display().to_string(),
    ];

    if let Ok(spec) = std::env::var("YINYANGDAI_ENGINE_CMD") {
        let mut parts = spec.split_whitespace();
        let bin = parts.next()?;
        let mut cmd = StdCommand::new(bin);
        if let Some(src) = engine_src_dir() {
            cmd.env("PYTHONPATH", src);
        }
        cmd.args(parts).args(&extra);
        return Some((cmd, format!("env:{bin}")));
    }

    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            let python = dir.join("engine").join("python.exe");
            if python.is_file() {
                let mut cmd = StdCommand::new(&python);
                cmd.args(["-B", "-m", "yinyangdai_engine"]).args(&extra);
                return Some((cmd, "bundled:python".to_string()));
            }
            for name in ["yinyangdai-engine", "yinyangdai-engine.exe"] {
                let p = dir.join(name);
                if p.exists() {
                    let mut cmd = StdCommand::new(&p);
                    cmd.args(&extra);
                    return Some((cmd, format!("sidecar:{}", p.display())));
                }
            }
        }
    }

    let src = engine_src_dir()?;
    for py in dev_python_candidates() {
        let mut cmd = StdCommand::new(&py);
        cmd.env("PYTHONPATH", &src)
            .arg("-m")
            .arg("yinyangdai_engine")
            .args(&extra);
        return Some((cmd, format!("dev:{}", py.display())));
    }
    let mut cmd = StdCommand::new("python");
    cmd.env("PYTHONPATH", src)
        .args(["-m", "yinyangdai_engine"])
        .args(&extra);
    Some((cmd, "dev:python".to_string()))
}

/// 引擎源码目录（开发模式 PYTHONPATH）。
fn engine_src_dir() -> Option<PathBuf> {
    let mut roots: Vec<PathBuf> = Vec::new();
    if let Ok(cwd) = std::env::current_dir() {
        roots.push(cwd.clone());
        if let Some(p) = cwd.parent() {
            roots.push(p.to_path_buf());
        }
    }
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    roots.push(manifest.join("../.."));
    for root in roots {
        let cand = root.join("engine").join("src");
        if cand.join("yinyangdai_engine").exists() {
            return Some(cand);
        }
    }
    None
}

/// 开发期 Python 解释器候选。
fn dev_python_candidates() -> Vec<PathBuf> {
    let mut roots: Vec<PathBuf> = Vec::new();
    if let Ok(cwd) = std::env::current_dir() {
        roots.push(cwd.clone());
        if let Some(p) = cwd.parent() {
            roots.push(p.to_path_buf());
        }
    }
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    roots.push(manifest.join("../.."));
    roots.push(manifest.join("../../.."));
    let mut out = Vec::new();
    for root in roots {
        for rel in [
            ".venv/Scripts/python.exe",
            ".venv/bin/python",
            "engine/.venv/Scripts/python.exe",
            "engine/.venv/bin/python",
        ] {
            let py = root.join(rel);
            if py.exists() {
                out.push(py);
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn hs(line: &str) -> Option<Handshake> {
        parse_handshake(line)
    }

    #[test]
    fn handshake_parses_ready_line() {
        let h = hs(r#"{"ready": true, "port": 55488, "token": "x", "version": "0.2.1-yinyangdai"}"#)
            .expect("应解析");
        assert!(h.ready);
        assert_eq!(h.port, Some(55488));
        assert_eq!(h.version.as_deref(), Some("0.2.1-yinyangdai"));
    }

    #[test]
    fn handshake_rejects_plain_log() {
        assert!(hs("INFO: something").is_none());
        assert!(hs("{\"a\":1}").is_none());
    }

    #[test]
    fn token_is_40_chars() {
        assert_eq!(random_token().len(), 40);
    }
}
