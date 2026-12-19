//! Local MuMu export discovery and import task commands.

mod direct;
mod parse;

use std::fs;
use std::io::{self, Write};
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicU8, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, UNIX_EPOCH};

use chrono::{Days, Local, NaiveDate};
use serde::Serialize;
use serde_json::{json, Value};
use tauri::{AppHandle, Emitter, State};
use uuid::Uuid;

use crate::proxy::{base_url, AppState};

const MAX_BYTES: u64 = 128 * 1024 * 1024;
const TIMEOUT: Duration = Duration::from_secs(30);
const DIRECT_TIMEOUT: Duration = Duration::from_secs(90);
const PREPARING: u8 = 0;
const CANCELLED: u8 = 1;
const COMMITTING: u8 = 2;
const OUTPUT_PREFIX: &str = "current-data-yinyangdai-mumu-";
const GROUPS: [&str; 6] = [
    "souls",
    "heroes",
    "items",
    "realmCards",
    "guild",
    "taskRecords",
];

#[derive(Default)]
pub struct ReadTask(Mutex<Option<Arc<Task>>>);

struct Task {
    id: String,
    started: Instant,
    deadline: Instant,
    phase: AtomicU8,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ReadError {
    code: &'static str,
    stage: &'static str,
    message: &'static str,
    detail: Option<String>,
}

impl ReadError {
    fn new(code: &'static str, stage: &'static str, message: &'static str) -> Self {
        Self {
            code,
            stage,
            message,
            detail: None,
        }
    }

    fn invalid() -> Self {
        Self::new("RESULT_INVALID", "parsing", "读取结果无效")
    }

    fn cancelled() -> Self {
        Self::new("CANCELLED", "cleaning", "已取消读取")
    }

    fn timeout(stage: &'static str) -> Self {
        Self::new("RESULT_TIMEOUT", stage, "读取超时，请重试")
    }

    fn import_failed(detail: Option<String>) -> Self {
        Self {
            detail,
            ..Self::new("IMPORT_FAILED", "importing", "数据导入失败")
        }
    }
}

impl Task {
    fn check(&self, stage: &'static str) -> Result<(), ReadError> {
        if self.phase.load(Ordering::Acquire) == CANCELLED {
            return Err(ReadError::cancelled());
        }
        if Instant::now() >= self.deadline {
            return Err(ReadError::timeout(stage));
        }
        Ok(())
    }

    fn emit(&self, app: &AppHandle, stage: &str, percent: u8, message: &str) {
        record_stage(&format!(
            "task_id={} stage={stage} elapsed_ms={}",
            self.id,
            self.started.elapsed().as_millis()
        ));
        let _ = app.emit(
            "mumu-read-progress",
            json!({
                "taskId": self.id, "stage": stage, "percent": percent, "message": message,
            }),
        );
    }
}

fn record_stage(line: &str) {
    log::info!("{line}");
    let now = Local::now();
    let directory = crate::engine::data_dir().join("mumu-logs");
    let date = now.date_naive();
    let result = (|| -> io::Result<()> {
        fs::create_dir_all(&directory)?;
        let mut log = fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(directory.join(format!("{date}.log")))?;
        writeln!(log, "{} {line}", now.to_rfc3339())
    })();
    if let Err(error) = result {
        log::warn!("stage=logging error_kind={:?}", error.kind());
        return;
    }
    if line.starts_with("stage=listing_sources") {
        let cutoff = date - Days::new(6);
        if let Ok(entries) = fs::read_dir(&directory) {
            for entry in entries.flatten() {
                let name = entry.file_name();
                let day = name
                    .to_str()
                    .and_then(|name| name.strip_suffix(".log"))
                    .and_then(|name| NaiveDate::parse_from_str(name, "%Y-%m-%d").ok());
                if day.is_some_and(|day| day < cutoff) {
                    let _ = fs::remove_file(entry.path());
                }
            }
        }
    }
}

fn source_directory() -> PathBuf {
    std::env::var_os("YINYANGDAI_LOCAL_SOURCE_DIR")
        .filter(|path| !path.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| crate::engine::data_dir().join("captures"))
}

#[tauri::command]
pub fn open_capture_directory() -> Result<(), String> {
    let path = std::path::absolute(source_directory()).map_err(|_| "无法打开快照目录")?;
    fs::create_dir_all(&path).map_err(|_| "无法创建快照目录")?;
    std::process::Command::new("explorer.exe")
        .arg(path)
        .spawn()
        .map_err(|_| "无法打开快照目录")?;
    Ok(())
}

fn source_name(name: &str) -> bool {
    name.ends_with(".json")
        && !name.ends_with(".projection.json")
        && !name.contains("-snapshot-")
        && !name.starts_with(OUTPUT_PREFIX)
        && name.starts_with("current-data-")
        && matches!(Path::new(name).components().collect::<Vec<_>>().as_slice(), [Component::Normal(part)] if *part == name)
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct SnapshotSources {
    directory: PathBuf,
    items: Vec<SnapshotSource>,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct SnapshotSource {
    name: String,
    modified_ms: u64,
    size: u64,
}

#[tauri::command]
pub async fn list_mumu_snapshot_sources() -> Result<SnapshotSources, ReadError> {
    tauri::async_runtime::spawn_blocking(|| {
        let directory = source_directory();
        let entries = match fs::read_dir(&directory) {
            Ok(entries) => entries,
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => {
                record_stage("stage=listing_sources count=0");
                return Ok(SnapshotSources {
                    directory,
                    items: Vec::new(),
                });
            }
            Err(_) => {
                record_stage("stage=listing_sources code=RESULT_INVALID");
                return Err(ReadError::new(
                    "RESULT_INVALID",
                    "listing_sources",
                    "无法读取本机快照目录",
                ));
            }
        };
        let mut items = Vec::new();
        for entry in entries.flatten() {
            let Ok(name) = entry.file_name().into_string() else {
                continue;
            };
            if !source_name(&name) {
                continue;
            }
            let Ok(metadata) = fs::symlink_metadata(entry.path()) else {
                continue;
            };
            if metadata.is_file() && metadata.len() > 0 && metadata.len() <= MAX_BYTES {
                let modified_ms = metadata
                    .modified()
                    .ok()
                    .and_then(|time| time.duration_since(UNIX_EPOCH).ok())
                    .map_or(0, |duration| duration.as_millis() as u64);
                items.push(SnapshotSource {
                    name,
                    modified_ms,
                    size: metadata.len(),
                });
            }
        }
        items.sort_unstable_by(|a, b| b.modified_ms.cmp(&a.modified_ms).then(a.name.cmp(&b.name)));
        record_stage(&format!("stage=listing_sources count={}", items.len()));
        Ok(SnapshotSources { directory, items })
    })
    .await
    .map_err(|_| ReadError::invalid())?
}

#[tauri::command]
pub async fn start_mumu_read_task(
    app: AppHandle,
    engine: State<'_, AppState>,
    active: State<'_, ReadTask>,
    task_id: String,
    source: String,
    groups: Option<Vec<String>>,
) -> Result<Value, ReadError> {
    if !source_name(&source) || Uuid::parse_str(&task_id).is_err() {
        return Err(ReadError::invalid());
    }
    let groups = groups.unwrap_or_else(|| vec!["souls".into()]);
    if groups.is_empty()
        || groups.len() > GROUPS.len()
        || groups.iter().enumerate().any(|(index, group)| {
            !GROUPS.contains(&group.as_str()) || groups[..index].contains(group)
        })
    {
        return Err(ReadError::new(
            "RESULT_INVALID",
            "parsing",
            "请至少选择一项有效的数据范围",
        ));
    }
    let started = Instant::now();
    let task = Arc::new(Task {
        id: task_id,
        started,
        deadline: started + TIMEOUT,
        phase: AtomicU8::new(PREPARING),
    });
    {
        let mut slot = active.0.lock().expect("MuMu task lock");
        if slot.is_some() {
            return Err(ReadError::new(
                "READ_BUSY",
                "parsing",
                "已有读取任务正在运行",
            ));
        }
        *slot = Some(task.clone());
    }

    let result = run_task(&app, &task, engine.inner(), source, groups).await;
    task.emit(&app, "cleaning", 97, "正在清理临时文件…");
    if let Err(error) = &result {
        record_stage(&format!(
            "task_id={} stage={} code={} elapsed_ms={}",
            task.id,
            error.stage,
            error.code,
            task.started.elapsed().as_millis()
        ));
    } else {
        task.emit(&app, "done", 100, "读取完成");
    }
    *active.0.lock().expect("MuMu task lock") = None;
    result
}

async fn run_task(
    app: &AppHandle,
    task: &Arc<Task>,
    engine: &AppState,
    source: String,
    groups: Vec<String>,
) -> Result<Value, ReadError> {
    let info = engine.engine();
    if !info.ready {
        return Err(ReadError::import_failed(Some("本地引擎尚未就绪".into())));
    }
    task.emit(app, "parsing", 15, "正在校验并解析快照…");
    let worker_task = task.clone();
    let app_handle = app.clone();
    let selected = groups.clone();
    let staged = tauri::async_runtime::spawn_blocking(move || {
        let directory = source_directory();
        let document = parse::normalize(&directory.join(source), &selected, &worker_task)?;
        worker_task.emit(&app_handle, "writing", 65, "正在校验并保存快照…");
        parse::stage(&directory, &document, &worker_task)
    })
    .await
    .map_err(|_| ReadError::invalid())??;
    import_staged(app, task, engine, staged, groups).await
}

async fn import_staged(
    app: &AppHandle,
    task: &Arc<Task>,
    engine: &AppState,
    staged: parse::Staged,
    groups: Vec<String>,
) -> Result<Value, ReadError> {
    let info = engine.engine();
    task.check("importing")?;
    task.phase
        .compare_exchange(PREPARING, COMMITTING, Ordering::AcqRel, Ordering::Acquire)
        .map_err(|_| ReadError::cancelled())?;
    task.emit(app, "importing", 80, "正在写入角色档案…");

    let remaining = task.deadline.saturating_duration_since(Instant::now());
    if remaining.is_zero() {
        return Err(ReadError::timeout("importing"));
    }
    // Once the engine starts committing, let it report the transaction outcome.
    let client = reqwest::Client::builder()
        .timeout(remaining + Duration::from_secs(5))
        .build()
        .map_err(|_| ReadError::import_failed(None))?;
    let response = client
        .post(format!(
            "{}/characters/local-captures/mumu/read",
            base_url(&info)
        ))
        .header("X-Engine-Token", &info.token)
        .json(
            &json!({"snapshot_id": staged.id.to_string(), "file_sha256": staged.sha256,
                      "budget_ms": remaining.min(Duration::from_secs(30)).as_millis().max(1) as u64,
                      "task_id": task.id, "groups": groups}),
        )
        .send()
        .await
        .map_err(|error| {
            if error.is_timeout() {
                ReadError::timeout("importing")
            } else {
                ReadError::import_failed(None)
            }
        })?;
    let status = response.status();
    let value: Value = response
        .json()
        .await
        .map_err(|_| ReadError::import_failed(None))?;
    if !status.is_success() {
        if status.as_u16() == 408 {
            return Err(ReadError::timeout("importing"));
        }
        let detail = value.get("detail").map(|detail| {
            detail
                .as_str()
                .map(str::to_owned)
                .unwrap_or_else(|| detail.to_string())
        });
        return Err(ReadError::import_failed(detail));
    }
    Ok(value)
}

async fn run_direct(
    app: &AppHandle,
    task: &Arc<Task>,
    engine: &AppState,
    task_id: &str,
    groups: Vec<String>,
    emulator: direct::Emulator,
) -> Result<Value, ReadError> {
    let info = engine.engine();
    if !info.ready {
        return Err(ReadError::import_failed(Some("本地引擎尚未就绪".into())));
    }
    let app_handle = app.clone();
    let worker = task.clone();
    let id = task_id.to_string();
    let raw = tauri::async_runtime::spawn_blocking(move || {
        direct::capture(&app_handle, &worker, &id, emulator)
    })
    .await
    .map_err(|_| ReadError::invalid())??;

    task.check("parsing")?;
    task.emit(app, "parsing", 75, "正在解析读取结果…");
    let worker = task.clone();
    let selected = groups.clone();
    let document =
        tauri::async_runtime::spawn_blocking(move || parse::from_raw(&raw, &selected, &worker))
            .await
            .map_err(|_| ReadError::invalid())??;

    task.check("writing")?;
    let directory = source_directory();
    let worker = task.clone();
    let staged =
        tauri::async_runtime::spawn_blocking(move || parse::stage(&directory, &document, &worker))
            .await
            .map_err(|_| ReadError::invalid())??;

    import_staged(app, task, engine, staged, groups).await
}

#[tauri::command]
pub async fn start_mumu_direct_read(
    app: AppHandle,
    engine: State<'_, AppState>,
    active: State<'_, ReadTask>,
    task_id: String,
    groups: Option<Vec<String>>,
    emulator: Option<String>,
) -> Result<Value, ReadError> {
    if Uuid::parse_str(&task_id).is_err() {
        return Err(ReadError::invalid());
    }
    let emulator = direct::Emulator::parse(emulator.as_deref())?;
    let groups = groups.unwrap_or_else(|| vec!["souls".into()]);
    if groups.is_empty()
        || groups.len() > GROUPS.len()
        || groups.iter().enumerate().any(|(index, group)| {
            !GROUPS.contains(&group.as_str()) || groups[..index].contains(group)
        })
    {
        return Err(ReadError::new(
            "RESULT_INVALID",
            "parsing",
            "请至少选择一项有效的数据范围",
        ));
    }
    if groups.len() == 1 && groups[0] == "guild" {
        return Err(ReadError::new(
            "UNSUPPORTED",
            "parsing",
            "当前读取插件不支持直接读取寮信息，请取消寮信息后重试",
        ));
    }
    let started = Instant::now();
    let task = Arc::new(Task {
        id: task_id.clone(),
        started,
        deadline: started + DIRECT_TIMEOUT,
        phase: AtomicU8::new(PREPARING),
    });
    {
        let mut slot = active.0.lock().expect("MuMu task lock");
        if slot.is_some() {
            return Err(ReadError::new(
                "READ_BUSY",
                "parsing",
                "已有读取任务正在运行",
            ));
        }
        *slot = Some(task.clone());
    }

    let result = run_direct(&app, &task, engine.inner(), &task_id, groups, emulator).await;
    task.emit(&app, "cleaning", 97, "正在清理临时文件…");
    if let Err(error) = &result {
        record_stage(&format!(
            "task_id={} stage={} code={} elapsed_ms={}",
            task.id,
            error.stage,
            error.code,
            task.started.elapsed().as_millis()
        ));
    } else {
        task.emit(&app, "done", 100, "读取完成");
    }
    *active.0.lock().expect("MuMu task lock") = None;
    result
}

#[tauri::command]
pub fn cancel_mumu_read_task(active: State<'_, ReadTask>, task_id: String) -> bool {
    active
        .0
        .lock()
        .expect("MuMu task lock")
        .as_ref()
        .is_some_and(|task| {
            task.id == task_id
                && task
                    .phase
                    .compare_exchange(PREPARING, CANCELLED, Ordering::AcqRel, Ordering::Acquire)
                    .is_ok()
        })
}

#[cfg(test)]
mod tests {
    #[test]
    fn direct_capture_when_enabled() {
        if std::env::var("YINYANGDAI_DIRECT_SMOKE").as_deref() != Ok("1") {
            return;
        }
        let raw = super::direct::capture_with(super::direct::Emulator::Auto, |_, _, _| {})
            .expect("direct capture");
        assert!(raw.as_array().is_some_and(|sections| sections.len() >= 17));
        if let Ok(path) = std::env::var("YINYANGDAI_DIRECT_RAW_OUTPUT") {
            std::fs::write(path, serde_json::to_vec(&raw).unwrap()).unwrap();
        }
    }
}
