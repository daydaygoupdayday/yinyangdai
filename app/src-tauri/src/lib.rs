//! 应用入口：装配 Tauri、托管 Python 引擎、注册命令。

mod desktop;
mod engine;
mod mumu;
mod proxy;

use std::sync::Arc;

use tauri::Manager;

use engine::EngineManager;
use proxy::AppState;

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    env_logger::init_from_env(env_logger::Env::default().filter_or("RUST_LOG", "info"));

    let manager = Arc::new(EngineManager::new(5));
    let state = AppState {
        manager: manager.clone(),
    };

    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_clipboard_manager::init())
        .manage(state)
        .manage(mumu::ReadTask::default())
        .setup(move |app| {
            let handle = app.handle().clone();
            let manager = app.state::<AppState>().manager.clone();

            // 托管 Python 引擎（失败不阻塞 UI，前端会显示错误与重试按钮）
            if let Err(e) = manager.start(&handle) {
                log::error!("引擎启动失败: {e}");
                let _ = tauri::Emitter::emit(
                    &handle,
                    "engine://status",
                    serde_json::json!({ "ready": false, "error": e }),
                );
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            proxy::engine_status,
            proxy::engine_restart,
            proxy::engine_request,
            desktop::detect_desktop_clients,
            desktop::launch_desktop_client,
            desktop::arrange_desktop_windows,
            desktop::clone_desktop_client,
            mumu::open_capture_directory,
            mumu::list_mumu_snapshot_sources,
            mumu::start_mumu_read_task,
            mumu::start_mumu_direct_read,
            mumu::cancel_mumu_read_task
        ])
        .build(tauri::generate_context!())
        .expect("构建 Tauri 应用失败")
        .run(move |app, event| {
            if let tauri::RunEvent::Exit = event {
                app.state::<AppState>().manager.stop();
            }
        });
}
