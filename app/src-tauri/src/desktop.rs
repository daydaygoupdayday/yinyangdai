//! 桌面版客户端发现、多开启动、窗口排列与硬链接副本。

use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::Duration;

use serde::{Deserialize, Serialize};

const CLIENT_FILES: [&str; 2] = ["Launch.exe", "Onmyoji.exe"];

#[derive(Debug, Clone, Serialize)]
pub struct DesktopClient {
    pub path: String,
    pub name: String,
}

#[derive(Debug, Clone, Deserialize)]
pub struct WindowSlot {
    pub x: i32,
    pub y: i32,
    pub width: i32,
    pub height: i32,
}

fn client_exe(dir: &Path) -> Option<PathBuf> {
    CLIENT_FILES
        .iter()
        .map(|name| dir.join(name))
        .find(|path| path.is_file())
}

fn scan_dir(dir: &Path, depth: u8, found: &mut Vec<PathBuf>) {
    if depth > 3 || found.len() >= 16 {
        return;
    }
    let Ok(entries) = fs::read_dir(dir) else {
        return;
    };
    for entry in entries.flatten() {
        let path = entry.path();
        if path.is_file() {
            let name = path
                .file_name()
                .and_then(|value| value.to_str())
                .unwrap_or_default();
            if CLIENT_FILES
                .iter()
                .any(|item| item.eq_ignore_ascii_case(name))
            {
                if let Some(parent) = path.parent() {
                    found.push(parent.to_path_buf());
                }
            }
        } else if path.is_dir() {
            let name = path
                .file_name()
                .and_then(|value| value.to_str())
                .unwrap_or_default()
                .to_ascii_lowercase();
            if name == "windows"
                || name == "winsxs"
                || name == "$recycle.bin"
                || name.starts_with('.')
            {
                continue;
            }
            scan_dir(&path, depth + 1, found);
        }
    }
}

/// 扫描常见安装目录，返回包含 Launch.exe / Onmyoji.exe 的客户端目录。
#[tauri::command]
pub fn detect_desktop_clients() -> Vec<DesktopClient> {
    let mut roots: Vec<PathBuf> = vec![
        PathBuf::from(r"C:\Program Files"),
        PathBuf::from(r"C:\Program Files (x86)"),
        PathBuf::from(r"D:\Program Files"),
        PathBuf::from(r"D:\Program Files (x86)"),
        PathBuf::from(r"D:\Games"),
        PathBuf::from(r"E:\Program Files"),
        PathBuf::from(r"E:\Games"),
    ];
    if let Some(local) = dirs::data_local_dir() {
        roots.push(local.join("Programs"));
        roots.push(local.join("Onmyoji"));
        roots.push(local);
    }
    if let Some(home) = dirs::home_dir() {
        roots.push(home.join("Desktop"));
    }

    let mut dirs = Vec::new();
    for root in roots {
        if root.is_dir() {
            scan_dir(&root, 0, &mut dirs);
        }
    }
    dirs.sort();
    dirs.dedup();

    dirs.into_iter()
        .filter_map(|dir| {
            let exe = client_exe(&dir)?;
            let name = dir
                .file_name()
                .and_then(|value| value.to_str())
                .unwrap_or("阴阳师桌面版")
                .to_string();
            Some(DesktopClient {
                path: exe.to_string_lossy().to_string(),
                name,
            })
        })
        .collect()
}

fn ps_quote(value: &str) -> String {
    value.replace('\'', "''")
}

fn run_powershell(script: &str) -> Result<String, String> {
    let output = Command::new("powershell")
        .args([
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            script,
        ])
        .output()
        .map_err(|error| format!("无法启动 PowerShell：{error}"))?;
    if output.status.success() {
        Ok(String::from_utf8_lossy(&output.stdout).trim().to_string())
    } else {
        let detail = String::from_utf8_lossy(&output.stderr).trim().to_string();
        Err(if detail.is_empty() {
            "启动桌面版失败".to_string()
        } else {
            detail
        })
    }
}

/// 启动一个桌面版客户端；需要管理员权限时通过 Start-Process -Verb RunAs。
#[tauri::command]
pub fn launch_desktop_client(path: String, admin: bool) -> Result<(), String> {
    let exe = PathBuf::from(&path);
    if !exe.is_file() {
        return Err(format!("找不到客户端：{path}"));
    }
    let dir = exe.parent().ok_or_else(|| "客户端路径无效".to_string())?;
    if admin {
        let script = format!(
            "Start-Process -FilePath '{}' -WorkingDirectory '{}' -Verb RunAs",
            ps_quote(&exe.to_string_lossy()),
            ps_quote(&dir.to_string_lossy()),
        );
        run_powershell(&script)?;
    } else {
        Command::new(&exe)
            .current_dir(dir)
            .spawn()
            .map_err(|error| format!("启动客户端失败：{error}"))?;
    }
    Ok(())
}

/// 将当前可见的阴阳师窗口按保存的位置和尺寸排列。
#[tauri::command]
pub fn arrange_desktop_windows(layout: Vec<WindowSlot>) -> Result<usize, String> {
    if layout.is_empty() {
        return Ok(0);
    }
    let slots = layout
        .iter()
        .take(12)
        .map(|slot| {
            let width = slot.width.clamp(320, 7680);
            let height = slot.height.clamp(240, 4320);
            format!("@{{x={};y={};w={};h={}}}", slot.x, slot.y, width, height)
        })
        .collect::<Vec<_>>()
        .join(",");
    let script = format!(
        "$sig='[DllImport(\"user32.dll\")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr after, int X, int Y, int cx, int cy, uint flags);'; \
         Add-Type -MemberDefinition $sig -Name Win32 -Namespace YinYangDai | Out-Null; \
         $layout=@({slots}); \
         $procs=Get-Process | Where-Object {{ $_.MainWindowHandle -ne 0 -and $_.ProcessName -match 'Onmyoji|Launch|Yys|Netease' }} | Sort-Object StartTime; \
         $count=0; for($i=0; $i -lt $procs.Count -and $i -lt $layout.Count; $i++) {{ \
           $slot=$layout[$i]; \
           [YinYangDai.Win32]::SetWindowPos($procs[$i].MainWindowHandle,[IntPtr]::Zero,$slot.x,$slot.y,$slot.w,$slot.h,0x0040) | Out-Null; \
           $count++ }}; Write-Output $count"
    );
    let count = run_powershell(&script)?;
    Ok(count.trim().parse::<usize>().unwrap_or(0))
}

/// 在同一磁盘上创建多开副本：大文件用硬链接，小文件复制，避免重复占用空间。
#[tauri::command]
pub async fn clone_desktop_client(source: String, target: String) -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(move || clone_impl(&source, &target))
        .await
        .map_err(|error| format!("创建副本任务失败：{error}"))?
}

fn clone_impl(source: &str, target: &str) -> Result<String, String> {
    let source_dir = PathBuf::from(source);
    let target_dir = PathBuf::from(target);
    if !source_dir.is_dir() {
        return Err("源客户端目录不存在".to_string());
    }
    if target_dir.exists() {
        return Err("目标目录已存在，请换一个目录".to_string());
    }
    let parent = target_dir
        .parent()
        .ok_or_else(|| "目标目录无效".to_string())?;
    fs::create_dir_all(parent).map_err(|error| format!("无法创建目标目录：{error}"))?;
    let script = format!(
        "$src='{}'; $dst='{}'; \
         New-Item -ItemType Directory -Force -Path $dst | Out-Null; \
         Get-ChildItem -LiteralPath $src -Recurse -File -Force | ForEach-Object {{ \
           $rel=$_.FullName.Substring($src.Length).TrimStart('\\'); \
           $out=Join-Path $dst $rel; $parent=Split-Path -Parent $out; \
           if($parent){{ New-Item -ItemType Directory -Force -Path $parent | Out-Null }}; \
           if($_.Length -ge 67108864) {{ \
             try {{ New-Item -ItemType HardLink -Path $out -Target $_.FullName -Force | Out-Null }} \
             catch {{ Copy-Item -LiteralPath $_.FullName -Destination $out -Force }} \
           }} else {{ Copy-Item -LiteralPath $_.FullName -Destination $out -Force }} }}; \
         Write-Output $dst",
        ps_quote(&source_dir.to_string_lossy()),
        ps_quote(&target_dir.to_string_lossy()),
    );
    let output = run_powershell(&script)?;
    std::thread::sleep(Duration::from_millis(50));
    Ok(output)
}
