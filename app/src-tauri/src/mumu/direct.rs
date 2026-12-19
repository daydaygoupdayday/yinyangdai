//! Direct emulator capture: adb root, inject the reader into the running game
//! process, pull the raw JSON, and hand it back for normalization.
//!
//! MuMu keeps loading the reader from `/data/local/tmp`. LDPlayer's Android 9
//! linker namespace rejects that path, so its reader is staged inside the
//! game's native library directory instead.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};
use std::time::{Duration, Instant};

use serde_json::Value;
use tauri::AppHandle;
use uuid::Uuid;

use super::{record_stage, ReadError, Task};

const INJECTOR: &[u8] = include_bytes!("../../resources/mumu-snapshot/yys-mumu-injector");
const READER: &[u8] = include_bytes!("../../resources/mumu-snapshot/libyys-mumu-snapshot.so");
const READER_ARM64: &[u8] =
    include_bytes!("../../resources/mumu-snapshot/libyys-mumu-snapshot-arm64.so");

const PACKAGES: [&str; 3] = [
    "com.netease.onmyoji",
    "com.netease.onmyoji.mumumnqmacos_cps",
    "com.netease.onmyoji.wyzymnqsd_cps",
];

const MUMU_ADB: [&str; 4] = [
    r"D:\install\MuMuPlayer\nx_main\adb.exe",
    r"C:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe",
    r"C:\Program Files\Netease\MuMuPlayer-12.0\nx_device\12.0\shell\adb.exe",
    r"C:\Program Files\MuMuPlayer-12.0\shell\adb.exe",
];

const LDPLAYER_ADB: [&str; 7] = [
    r"C:\leidian\LDPlayer9\adb.exe",
    r"D:\leidian\LDPlayer9\adb.exe",
    r"C:\Program Files\LDPlayer\LDPlayer9\adb.exe",
    r"D:\Program Files\LDPlayer\LDPlayer9\adb.exe",
    r"C:\LDPlayer\LDPlayer9\adb.exe",
    r"D:\LDPlayer\LDPlayer9\adb.exe",
    r"C:\leidian\LDPlayer64\adb.exe",
];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum Emulator {
    Auto,
    MuMu,
    LdPlayer,
}

impl Emulator {
    pub(super) fn parse(value: Option<&str>) -> Result<Self, ReadError> {
        match value.unwrap_or("").trim().to_ascii_lowercase().as_str() {
            "" | "auto" => Ok(Self::Auto),
            "mumu" => Ok(Self::MuMu),
            "ldplayer" | "ld" | "leidian" => Ok(Self::LdPlayer),
            _ => Err(ReadError::new(
                "RESULT_INVALID",
                "preparing",
                "不支持的模拟器类型",
            )),
        }
    }

    fn label(self) -> &'static str {
        match self {
            Self::MuMu => "MuMu",
            Self::LdPlayer => "雷电模拟器",
            Self::Auto => "模拟器",
        }
    }

    fn adb_missing(self) -> &'static str {
        match self {
            Self::MuMu => "未找到 MuMu 的 adb.exe，请确认已安装 MuMu 模拟器",
            Self::LdPlayer => "未找到雷电模拟器的 adb.exe，请确认已安装 LDPlayer 9",
            Self::Auto => "未找到可用的 adb.exe，请设置 YINYANGDAI_ADB 或启动 MuMu / 雷电模拟器",
        }
    }

    fn device_missing(self) -> &'static str {
        match self {
            Self::MuMu => "未找到已连接的 MuMu 模拟器，请先启动模拟器并开启 ADB 调试",
            Self::LdPlayer => "未找到已连接的雷电模拟器，请先启动模拟器并开启 ADB 调试",
            Self::Auto => "未找到已连接的模拟器，请先启动 MuMu 或雷电模拟器并开启 ADB 调试",
        }
    }

    fn root_missing(self) -> &'static str {
        match self {
            Self::MuMu => "MuMu 未开启 Root，请在模拟器设置中开启 Root 后重试",
            Self::LdPlayer => "雷电模拟器未开启 Root，请在模拟器设置中开启 Root 后重试",
            Self::Auto => "模拟器未开启 Root，请在模拟器设置中开启 Root 后重试",
        }
    }

    fn game_missing(self) -> &'static str {
        match self {
            Self::MuMu => "未检测到正在运行的阴阳师，请先在 MuMu 中打开游戏并登录",
            Self::LdPlayer => "未检测到正在运行的阴阳师，请先在雷电模拟器中打开游戏并登录",
            Self::Auto => "未检测到正在运行的阴阳师，请先在模拟器中打开游戏并登录",
        }
    }
}

pub(super) fn capture(
    app: &AppHandle,
    task: &Task,
    _task_id: &str,
    emulator: Emulator,
) -> Result<Value, ReadError> {
    capture_with(emulator, |stage, percent, message| {
        task.emit(app, stage, percent, message)
    })
}

pub(super) fn capture_with(
    emulator: Emulator,
    mut progress: impl FnMut(&str, u8, &str),
) -> Result<Value, ReadError> {
    progress("preparing", 5, &format!("正在查找{}…", emulator.label()));
    let adb = find_adb(emulator)?;
    let devices = pick_devices(&adb, emulator)?;

    let mut last_error = None;
    for serial in devices {
        let actual = infer_emulator(emulator, &serial);
        progress("rooting", 12, &format!("正在通过 {serial} 获取调试权限…"));
        if let Err(error) = root(&adb, &serial, actual) {
            if emulator == Emulator::Auto {
                last_error = Some(error);
                continue;
            }
            return Err(error);
        }

        let (package, pid) = match find_game(&adb, &serial, actual) {
            Ok(game) => game,
            Err(error) => {
                if emulator == Emulator::Auto {
                    last_error = Some(error);
                    continue;
                }
                return Err(error);
            }
        };

        return capture_on(&adb, &serial, actual, &package, &pid, &mut progress);
    }

    Err(last_error.unwrap_or_else(|| {
        ReadError::new("DEVICE_NOT_FOUND", "preparing", emulator.device_missing())
    }))
}

fn capture_on(
    adb: &str,
    serial: &str,
    emulator: Emulator,
    package: &str,
    pid: &str,
    progress: &mut impl FnMut(&str, u8, &str),
) -> Result<Value, ReadError> {
    let abi = device_abi(adb, serial);
    let (reader, abi_tag) = if abi.contains("arm64") {
        (READER_ARM64, "arm64")
    } else if abi.contains("x86_64") {
        (READER, "x86_64")
    } else {
        return Err(ReadError::new(
            "UNSUPPORTED",
            "preparing",
            "当前模拟器不是 64 位架构，暂不支持直接读取",
        ));
    };

    let cache = format!("/data/user/0/{package}/cache");
    let cache_result = format!("{cache}/yys-mumu-snapshot-result.json");
    let cache_debug = format!("{cache}/yys-mumu-snapshot-debug.json");

    let token = Uuid::new_v4().simple().to_string();
    let token = &token[..12];
    let remote_injector = format!("/data/local/tmp/yys-analysis-mumu-injector-{token}");
    let remote_reader = format!("/data/local/tmp/libyys-mumu-snapshot-{token}.so");
    let remote_native = format!("libyys-snapshot-{token}.so");

    let directory = std::env::temp_dir().join(format!("yys-mumu-direct-{token}"));
    fs::create_dir_all(&directory)
        .map_err(|_| ReadError::new("ADB_FAILED", "injecting", "无法创建临时目录"))?;
    let local_injector = directory.join("injector");
    let local_reader = directory.join("libyys-mumu-snapshot.so");
    let local_result = directory.join("result.json");
    for (path, bytes) in [(&local_injector, INJECTOR), (&local_reader, reader)] {
        fs::write(path, bytes)
            .map_err(|_| ReadError::new("ADB_FAILED", "injecting", "无法写入临时文件"))?;
    }

    let mut guard = Guard {
        adb: adb.to_string(),
        serial: serial.to_string(),
        remote: vec![
            remote_injector.clone(),
            remote_reader.clone(),
            cache_result.clone(),
            cache_debug.clone(),
        ],
        directory,
    };

    let result = (|| -> Result<Value, ReadError> {
        progress("injecting", 25, "正在向游戏进程注入读取插件…");
        push(adb, serial, &local_injector, &remote_injector)?;
        push(adb, serial, &local_reader, &remote_reader)?;
        let _ = run(
            adb,
            &[
                "-s",
                serial,
                "shell",
                "chmod",
                "755",
                &remote_injector,
                &remote_reader,
            ],
        )?;
        let _ = run(
            adb,
            &[
                "-s",
                serial,
                "shell",
                "rm",
                "-f",
                &cache_result,
                &cache_debug,
            ],
        )?;

        // LDPlayer's linker only allows native libraries from the app's
        // nativeLibraryDir, so stage the reader there before injecting.
        let mut reader_path = if emulator == Emulator::LdPlayer {
            let native =
                stage_native_reader(adb, serial, package, abi_tag, &remote_native, &local_reader)?;
            guard.remote.push(native.clone());
            native
        } else {
            remote_reader.clone()
        };

        progress("waiting", 45, "正在读取游戏数据，游戏可能短暂停顿…");
        let mut output = inject(
            adb,
            serial,
            pid,
            &remote_injector,
            &reader_path,
            &cache_result,
        )?;
        record_stage(&format!(
            "stage=direct_injector emulator={} abi={abi_tag} status={} output={}",
            emulator.label(),
            output.status,
            clip(&output)
        ));

        if injection_rejected_by_linker(&output) && reader_path == remote_reader {
            // Some MuMu builds use the same linker namespace rule. Retry once
            // with the reader inside the game's native library directory.
            let native =
                stage_native_reader(adb, serial, package, abi_tag, &remote_native, &local_reader)?;
            guard.remote.push(native.clone());
            reader_path = native;
            output = inject(
                adb,
                serial,
                pid,
                &remote_injector,
                &reader_path,
                &cache_result,
            )?;
            record_stage(&format!(
                "stage=direct_injector_retry status={} output={}",
                output.status,
                clip(&output)
            ));
        }
        if injection_rejected_by_linker(&output) {
            return Err(ReadError {
                detail: Some(clip(&output)),
                ..ReadError::new(
                    "INJECT_FAILED",
                    "injecting",
                    "读取插件被模拟器系统拒绝，请确认已开启 Root 并关闭安全加固",
                )
            });
        }

        progress("pulling", 65, "正在拉取读取结果…");
        wait_for_result(adb, serial, &cache_result)?;
        let output = run(
            adb,
            &[
                "-s",
                serial,
                "pull",
                &cache_result,
                local_result.to_str().unwrap_or("result.json"),
            ],
        )?;
        if !output.status.success() || !local_result.is_file() {
            return Err(adb_error("pulling", "拉取读取结果失败", &output));
        }
        let bytes = fs::read(&local_result)
            .map_err(|_| ReadError::new("RESULT_INVALID", "pulling", "读取结果文件失败"))?;
        let raw: Value = serde_json::from_slice(&bytes)
            .map_err(|_| ReadError::new("RESULT_INVALID", "pulling", "读取结果不是有效的 JSON"))?;
        if raw.get("error").and_then(Value::as_str).is_some() {
            return Err(ReadError {
                detail: Some(raw.to_string()),
                ..ReadError::new(
                    "GAME_NOT_LOGGED_IN",
                    "pulling",
                    "游戏尚未登录或角色数据未就绪，请在模拟器中登录后重试",
                )
            });
        }
        if !raw.is_array() {
            return Err(ReadError {
                detail: Some(raw.to_string()),
                ..ReadError::new("RESULT_INVALID", "pulling", "读取结果格式不是原始数组")
            });
        }
        Ok(raw)
    })();

    drop(guard);
    result
}

fn find_adb(emulator: Emulator) -> Result<String, ReadError> {
    if let Some(path) = std::env::var_os("YINYANGDAI_ADB") {
        let path = PathBuf::from(path);
        if path.is_file() {
            return Ok(path.to_string_lossy().into_owned());
        }
    }

    let mut candidates: Vec<&str> = Vec::new();
    if matches!(emulator, Emulator::Auto | Emulator::MuMu) {
        candidates.extend(MUMU_ADB);
    }
    if matches!(emulator, Emulator::Auto | Emulator::LdPlayer) {
        candidates.extend(LDPLAYER_ADB);
    }
    let existing = candidates
        .into_iter()
        .filter(|candidate| Path::new(candidate).is_file())
        .collect::<Vec<_>>();

    if emulator == Emulator::Auto {
        for candidate in &existing {
            if let Ok(output) = run(candidate, &["devices"]) {
                if has_device(&output) {
                    return Ok((*candidate).to_string());
                }
            }
        }
    }
    if let Some(candidate) = existing.first() {
        return Ok((*candidate).to_string());
    }

    if Command::new("adb").arg("version").output().is_ok() {
        return Ok("adb".to_string());
    }
    Err(ReadError::new(
        "ADB_NOT_FOUND",
        "preparing",
        emulator.adb_missing(),
    ))
}

fn has_device(output: &Output) -> bool {
    String::from_utf8_lossy(&output.stdout).lines().any(|line| {
        let mut parts = line.split_whitespace();
        matches!((parts.next(), parts.next()), (Some(serial), Some("device")) if serial != "List")
    })
}

fn pick_devices(adb: &str, emulator: Emulator) -> Result<Vec<String>, ReadError> {
    let output = run(adb, &["devices"])?;
    let mut all = Vec::new();
    for line in String::from_utf8_lossy(&output.stdout).lines() {
        let mut parts = line.split_whitespace();
        let (Some(serial), Some(state)) = (parts.next(), parts.next()) else {
            continue;
        };
        if state == "device" && serial != "List" {
            all.push(serial.to_string());
        }
    }
    if all.is_empty() {
        return Err(ReadError::new(
            "DEVICE_NOT_FOUND",
            "preparing",
            emulator.device_missing(),
        ));
    }

    let matches_emulator = |serial: &str| match emulator {
        Emulator::LdPlayer => serial.starts_with("emulator-") || serial.contains(":555"),
        Emulator::MuMu => serial.starts_with("127.0.0.1:") || serial.starts_with("emulator-"),
        Emulator::Auto => true,
    };
    let mut selected = all
        .iter()
        .filter(|serial| matches_emulator(serial))
        .cloned()
        .collect::<Vec<_>>();
    if selected.is_empty() {
        selected = all;
    }
    selected.sort_by_key(|serial| {
        if serial.starts_with("emulator-") || serial.starts_with("127.0.0.1:") {
            0
        } else {
            1
        }
    });
    Ok(selected)
}

fn infer_emulator(selected: Emulator, serial: &str) -> Emulator {
    if selected != Emulator::Auto {
        return selected;
    }
    if serial.starts_with("127.0.0.1:") {
        Emulator::MuMu
    } else {
        Emulator::LdPlayer
    }
}

fn root(adb: &str, serial: &str, emulator: Emulator) -> Result<(), ReadError> {
    let output = run(adb, &["-s", serial, "root"])?;
    let text = clip(&output);
    if text.contains("cannot run as root") || text.contains("production builds") {
        return Err(ReadError::new(
            "ROOT_REQUIRED",
            "rooting",
            emulator.root_missing(),
        ));
    }
    std::thread::sleep(Duration::from_millis(1500));
    let _ = run(adb, &["-s", serial, "wait-for-device"])?;
    let output = run(adb, &["-s", serial, "shell", "id"])?;
    if !String::from_utf8_lossy(&output.stdout).contains("uid=0") {
        return Err(ReadError {
            detail: Some(clip(&output)),
            ..ReadError::new(
                "ROOT_REQUIRED",
                "rooting",
                "获取模拟器调试权限失败，请确认已开启 Root 并允许 ADB",
            )
        });
    }
    Ok(())
}

fn game_packages(adb: &str, serial: &str) -> Vec<String> {
    let Ok(output) = run(adb, &["-s", serial, "shell", "pm", "list", "packages"]) else {
        return Vec::new();
    };
    let mut packages = String::from_utf8_lossy(&output.stdout)
        .lines()
        .filter_map(|line| line.trim().strip_prefix("package:"))
        .filter(|package| package.contains("onmyoji"))
        .map(str::to_string)
        .collect::<Vec<_>>();
    for package in PACKAGES {
        if !packages.iter().any(|item| item == package) {
            packages.push(package.to_string());
        }
    }
    packages
}

fn find_game(adb: &str, serial: &str, emulator: Emulator) -> Result<(String, String), ReadError> {
    for package in game_packages(adb, serial) {
        let output = run(adb, &["-s", serial, "shell", "pidof", &package])?;
        if let Some(pid) = String::from_utf8_lossy(&output.stdout)
            .split_whitespace()
            .next()
        {
            return Ok((package, pid.to_string()));
        }
    }
    let output = run(adb, &["-s", serial, "shell", "ps", "-A"])?;
    for line in String::from_utf8_lossy(&output.stdout).lines() {
        if !line.contains("onmyoji") {
            continue;
        }
        let fields = line.split_whitespace().collect::<Vec<_>>();
        let Some(pid) = fields.get(1) else {
            continue;
        };
        let Some(package) = fields.last() else {
            continue;
        };
        if package.contains("onmyoji") {
            return Ok(((*package).to_string(), (*pid).to_string()));
        }
    }
    Err(ReadError::new(
        "GAME_NOT_RUNNING",
        "preparing",
        emulator.game_missing(),
    ))
}

fn device_abi(adb: &str, serial: &str) -> String {
    let output = run(
        adb,
        &["-s", serial, "shell", "getprop", "ro.product.cpu.abi"],
    )
    .ok();
    output
        .as_ref()
        .map(|output| String::from_utf8_lossy(&output.stdout).trim().to_string())
        .filter(|abi| !abi.is_empty())
        .unwrap_or_else(|| "x86_64".to_string())
}

fn native_library_directory(apk: &str, abi: &str) -> Option<String> {
    let path = Path::new(apk.trim());
    let parent = path.parent()?.to_string_lossy().replace('\\', "/");
    if !parent.starts_with("/data/app/") {
        return None;
    }
    Some(format!("{parent}/lib/{abi}"))
}

fn stage_native_reader(
    adb: &str,
    serial: &str,
    package: &str,
    abi: &str,
    name: &str,
    local: &Path,
) -> Result<String, ReadError> {
    let output = run(adb, &["-s", serial, "shell", "pm", "path", package])?;
    let apk = String::from_utf8_lossy(&output.stdout)
        .lines()
        .find_map(|line| line.trim().strip_prefix("package:").map(str::to_string))
        .ok_or_else(|| ReadError::new("ADB_FAILED", "injecting", "无法定位游戏安装目录"))?;
    let directory = native_library_directory(&apk, abi)
        .ok_or_else(|| ReadError::new("ADB_FAILED", "injecting", "无法定位游戏原生库目录"))?;
    let check = run(adb, &["-s", serial, "shell", "ls", "-d", &directory])?;
    if !check.status.success() {
        return Err(ReadError {
            detail: Some(clip(&check)),
            ..ReadError::new("ADB_FAILED", "injecting", "游戏原生库目录不可用")
        });
    }
    let remote = format!("{directory}/{name}");
    push(adb, serial, local, &remote)?;
    let chmod = run(adb, &["-s", serial, "shell", "chmod", "755", &remote])?;
    if !chmod.status.success() {
        return Err(adb_error("injecting", "设置读取插件权限失败", &chmod));
    }
    Ok(remote)
}

fn inject(
    adb: &str,
    serial: &str,
    pid: &str,
    injector: &str,
    reader: &str,
    result: &str,
) -> Result<Output, ReadError> {
    let command = format!("{injector} --pid {pid} --library {reader} --result {result}");
    run(adb, &["-s", serial, "shell", &command])
}

fn injection_rejected_by_linker(output: &Output) -> bool {
    let text = clip(output);
    text.contains("dlopen 失败")
        || (text.contains("\"ok\":false") && text.contains("\"stage\":\"dlopen\""))
}

fn push(adb: &str, serial: &str, local: &Path, remote: &str) -> Result<(), ReadError> {
    let output = run(
        adb,
        &["-s", serial, "push", local.to_str().unwrap_or(""), remote],
    )?;
    if !output.status.success() {
        return Err(adb_error("injecting", "推送读取插件失败", &output));
    }
    Ok(())
}

fn wait_for_result(adb: &str, serial: &str, path: &str) -> Result<(), ReadError> {
    let deadline = Instant::now() + Duration::from_secs(40);
    loop {
        let output = run(adb, &["-s", serial, "shell", "ls", "-l", path])?;
        if output.status.success() && !String::from_utf8_lossy(&output.stdout).trim().is_empty() {
            return Ok(());
        }
        if Instant::now() >= deadline {
            return Err(ReadError::new(
                "RESULT_TIMEOUT",
                "waiting",
                "游戏读取超时，请确认游戏已登录后重试",
            ));
        }
        std::thread::sleep(Duration::from_millis(500));
    }
}

fn run(adb: &str, args: &[&str]) -> Result<Output, ReadError> {
    Command::new(adb)
        .args(args)
        .output()
        .map_err(|_| ReadError::new("ADB_FAILED", "preparing", "无法启动 adb"))
}

fn adb_error(stage: &'static str, message: &'static str, output: &Output) -> ReadError {
    ReadError {
        detail: Some(clip(output)),
        ..ReadError::new("ADB_FAILED", stage, message)
    }
}

fn clip(output: &Output) -> String {
    let mut text = String::from_utf8_lossy(&output.stdout).trim().to_string();
    let error = String::from_utf8_lossy(&output.stderr);
    if !error.trim().is_empty() {
        if !text.is_empty() {
            text.push('\n');
        }
        text.push_str(error.trim());
    }
    text.chars().take(2000).collect()
}

struct Guard {
    adb: String,
    serial: String,
    remote: Vec<String>,
    directory: PathBuf,
}

impl Drop for Guard {
    fn drop(&mut self) {
        let mut args = vec!["-s", self.serial.as_str(), "shell", "rm", "-f"];
        args.extend(self.remote.iter().map(String::as_str));
        let _ = Command::new(&self.adb).args(args).output();
        let _ = fs::remove_dir_all(&self.directory);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_emulator_selection() {
        assert_eq!(Emulator::parse(None).unwrap(), Emulator::Auto);
        assert_eq!(Emulator::parse(Some("auto")).unwrap(), Emulator::Auto);
        assert_eq!(Emulator::parse(Some("mumu")).unwrap(), Emulator::MuMu);
        assert_eq!(
            Emulator::parse(Some("ldplayer")).unwrap(),
            Emulator::LdPlayer
        );
        assert!(Emulator::parse(Some("unknown")).is_err());
    }

    #[test]
    fn detects_emulator_from_serial() {
        assert_eq!(
            infer_emulator(Emulator::Auto, "emulator-5554"),
            Emulator::LdPlayer
        );
        assert_eq!(
            infer_emulator(Emulator::Auto, "127.0.0.1:16384"),
            Emulator::MuMu
        );
        assert_eq!(
            infer_emulator(Emulator::MuMu, "emulator-5554"),
            Emulator::MuMu
        );
    }

    #[test]
    fn derives_native_library_directory() {
        assert_eq!(
            native_library_directory(
                "/data/app/com.netease.onmyoji.wyzymnqsd_cps-abc==/base.apk",
                "x86_64"
            )
            .as_deref(),
            Some("/data/app/com.netease.onmyoji.wyzymnqsd_cps-abc==/lib/x86_64")
        );
        assert!(native_library_directory("/sdcard/base.apk", "x86_64").is_none());
    }

    #[test]
    fn ldplayer_capture_when_enabled() {
        if std::env::var("YINYANGDAI_LDPLAYER_SMOKE").as_deref() != Ok("1") {
            return;
        }
        let result = capture_with(Emulator::LdPlayer, |stage, percent, message| {
            eprintln!("[{percent}%] {stage}: {message}");
        });
        match result {
            Ok(raw) => {
                assert!(raw.as_array().is_some_and(|sections| sections.len() >= 17));
                if let Ok(path) = std::env::var("YINYANGDAI_DIRECT_RAW_OUTPUT") {
                    std::fs::write(path, serde_json::to_vec(&raw).unwrap()).unwrap();
                }
            }
            Err(error) if error.code == "GAME_NOT_LOGGED_IN" => {
                eprintln!("LDPlayer injection verified; game not logged in: {error:?}");
            }
            Err(error) => panic!("LDPlayer capture failed: {error:?}"),
        }
    }

    #[test]
    fn mumu_capture_when_enabled() {
        if std::env::var("YINYANGDAI_MUMU_SMOKE").as_deref() != Ok("1") {
            return;
        }
        match capture_with(Emulator::MuMu, |stage, percent, message| {
            eprintln!("[{percent}%] {stage}: {message}");
        }) {
            Ok(raw) => assert!(raw.as_array().is_some_and(|sections| sections.len() >= 17)),
            Err(error) => {
                eprintln!("MuMu unavailable: {error:?}");
                assert!(!error.message.is_empty());
            }
        }
    }

    #[test]
    fn direct_capture_when_enabled() {
        if std::env::var("YINYANGDAI_DIRECT_SMOKE").as_deref() != Ok("1") {
            return;
        }
        let raw = capture_with(Emulator::Auto, |_, _, _| {}).expect("direct capture");
        assert!(raw.as_array().is_some_and(|sections| sections.len() >= 17));
        if let Ok(path) = std::env::var("YINYANGDAI_DIRECT_RAW_OUTPUT") {
            std::fs::write(path, serde_json::to_vec(&raw).unwrap()).unwrap();
        }
    }
}
