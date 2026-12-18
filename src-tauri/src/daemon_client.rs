use crate::ipc::{DaemonEvent, DaemonRequest, DaemonResponse, SOCKET_PATH};
use std::io::{BufRead, BufReader, Write};
use std::os::unix::net::UnixStream;
use std::path::Path;
use std::time::Duration;

pub fn is_daemon_running() -> bool {
    if !Path::new(SOCKET_PATH).exists() {
        return false;
    }
    matches!(send_request(&DaemonRequest::Ping), Ok(DaemonResponse::Pong))
}

pub fn send_request(req: &DaemonRequest) -> Result<DaemonResponse, String> {
    let mut stream = UnixStream::connect(SOCKET_PATH).map_err(|_| {
        "ERR_DAEMON_OFFLINE".to_string()
    })?;
    let _ = stream.set_read_timeout(Some(Duration::from_secs(10)));
    let _ = stream.set_write_timeout(Some(Duration::from_secs(5)));

    let mut line = serde_json::to_string(req).map_err(|e| format!("IPC serialize error: {e}"))?;
    line.push('\n');
    stream
        .write_all(line.as_bytes())
        .and_then(|_| stream.flush())
        .map_err(|e| format!("IPC write error: {e}"))?;

    let mut reader = BufReader::new(stream);
    let mut resp_line = String::new();
    reader
        .read_line(&mut resp_line)
        .map_err(|e| format!("IPC read error: {e}"))?;

    if resp_line.trim().is_empty() {
        return Err("ERR_DAEMON_OFFLINE".into());
    }

    let resp: DaemonResponse =
        serde_json::from_str(&resp_line).map_err(|e| format!("IPC parse error: {e}"))?;

    if let DaemonResponse::Error(msg) = resp {
        Err(msg)
    } else {
        Ok(resp)
    }
}

/// Spawns a persistent background subscriber to `/run/vaned.sock` for real-time hotkey & AC events.
pub fn spawn_event_subscriber<F>(on_event: F)
where
    F: Fn(DaemonEvent) + Send + 'static,
{
    std::thread::spawn(move || loop {
        if let Ok(mut stream) = UnixStream::connect(SOCKET_PATH) {
            let sub_line = format!(
                "{}\n",
                serde_json::to_string(&DaemonRequest::Subscribe).unwrap_or_default()
            );
            if stream.write_all(sub_line.as_bytes()).is_ok() && stream.flush().is_ok() {
                let reader = BufReader::new(stream);
                for line in reader.lines() {
                    match line {
                        Ok(raw) if !raw.trim().is_empty() => {
                            if let Ok(evt) = serde_json::from_str::<DaemonEvent>(&raw) {
                                on_event(evt);
                            }
                        }
                        Ok(_) => {}
                        Err(_) => break,
                    }
                }
            }
        }
        std::thread::sleep(Duration::from_secs(2));
    });
}
