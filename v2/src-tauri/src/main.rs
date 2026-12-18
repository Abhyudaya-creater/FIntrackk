#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use rand::RngCore;
use serde::Serialize;
use std::{net::TcpListener, path::PathBuf, process::{Child, Command}, sync::Mutex};
use tauri::{Manager, State};

struct Worker {
    child: Mutex<Option<Child>>,
    connection: Connection,
}

#[derive(Clone, Serialize)]
struct Connection { url: String, token: String }

#[tauri::command]
fn worker_connection(state: State<'_, Worker>) -> Connection {
    state.connection.clone()
}

fn main() {
    let app = tauri::Builder::default()
        .setup(|app| {
            let data = app.path().app_data_dir()?;
            std::fs::create_dir_all(&data)?;
            let listener = TcpListener::bind("127.0.0.1:0")?;
            let port = listener.local_addr()?.port();
            drop(listener);
            let mut bytes = [0u8; 32];
            rand::thread_rng().fill_bytes(&mut bytes);
            let token: String = bytes.iter().map(|b| format!("{b:02x}")).collect();
            let mut cmd;
            if cfg!(debug_assertions) {
                let backend = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../backend");
                let preferred = backend.join(if cfg!(windows) { ".venv311/Scripts/python.exe" } else { ".venv311/bin/python" });
                let local = if preferred.exists() { preferred } else {
                    backend.join(if cfg!(windows) { ".venv/Scripts/python.exe" } else { ".venv/bin/python" })
                };
                let python = std::env::var_os("FINTRACK_PYTHON").map(PathBuf::from)
                    .unwrap_or_else(|| if local.exists() { local } else { PathBuf::from("python") });
                cmd = Command::new(python);
                let script = backend.join("server.py");
                cmd.arg(script);
            } else {
                let exe = std::env::current_exe()?.with_file_name(if cfg!(windows) { "fintrack-worker.exe" } else { "fintrack-worker" });
                cmd = Command::new(exe);
            }
            cmd.args(["--port", &port.to_string(), "--data"]).arg(data)
                .env("FINTRACK_TOKEN", &token);
            #[cfg(windows)]
            { use std::os::windows::process::CommandExt; cmd.creation_flags(0x08000000); }
            let child = cmd.spawn()?;
            app.manage(Worker { child: Mutex::new(Some(child)), connection: Connection { url: format!("http://127.0.0.1:{port}"), token } });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![worker_connection])
        .build(tauri::generate_context!())
        .expect("Could not start Fintrack");
    app.run(|handle, event| {
        if let tauri::RunEvent::Exit = event {
            if let Some(worker) = handle.try_state::<Worker>() {
                if let Ok(mut child) = worker.child.lock() {
                    if let Some(mut process) = child.take() { let _ = process.kill(); let _ = process.wait(); }
                }
            }
        }
    });
}
