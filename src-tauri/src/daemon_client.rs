use crate::ipc::{DaemonEvent, DaemonRequest, DaemonResponse, SOCKET_PATH};
use std::io::{BufRead, BufReader, ErrorKind, Write};
use std::os::unix::net::UnixStream;
use std::path::Path;
use std::time::{Duration, Instant};

pub fn is_daemon_running() -> bool {
    if !Path::new(SOCKET_PATH).exists() {
        return false;
    }
    matches!(send_request(&DaemonRequest::Ping), Ok(DaemonResponse::Pong))
}

/// Sends a single strictly-typed RPC request over an isolated short-lived Unix socket connection
/// (connect -> write -> read -> close) with 15s timeout and WouldBlock/Interrupted retry protection.
pub fn send_request(req: &DaemonRequest) -> Result<DaemonResponse, String> {
    let mut stream = UnixStream::connect(SOCKET_PATH).map_err(|_| "ERR_DAEMON_OFFLINE".to_string())?;
    let _ = stream.set_read_timeout(Some(Duration::from_secs(15)));
    let _ = stream.set_write_timeout(Some(Duration::from_secs(8)));

    let mut line = serde_json::to_string(req).map_err(|e| format!("IPC serialize error: {e}"))?;
    line.push('\n');

    let write_deadline = Instant::now() + Duration::from_secs(8);
    let bytes = line.as_bytes();
    let mut written = 0usize;
    while written < bytes.len() {
        match stream.write(&bytes[written..]) {
            Ok(0) => return Err("ERR_DAEMON_OFFLINE".into()),
            Ok(n) => written += n,
            Err(e) if matches!(e.kind(), ErrorKind::Interrupted | ErrorKind::WouldBlock) => {
                if Instant::now() >= write_deadline {
                    return Err("IPC write timeout waiting for vaned".into());
                }
                std::thread::sleep(Duration::from_millis(25));
            }
            Err(e) => return Err(format!("IPC write error: {e}")),
        }
    }
    let _ = stream.flush();

    let mut reader = BufReader::new(stream);
    let mut resp_line = String::new();
    let read_deadline = Instant::now() + Duration::from_secs(15);

    loop {
        match reader.read_line(&mut resp_line) {
            Ok(0) => {
                if resp_line.trim().is_empty() {
                    return Err("ERR_DAEMON_OFFLINE".into());
                }
                break;
            }
            Ok(_) => break,
            Err(e) if matches!(e.kind(), ErrorKind::Interrupted | ErrorKind::WouldBlock) => {
                if Instant::now() >= read_deadline {
                    return Err("IPC read timeout waiting for vaned".into());
                }
                std::thread::sleep(Duration::from_millis(30));
            }
            Err(e) => return Err(format!("IPC read error: {e}")),
        }
    }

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

/// Spawns a separate persistent background subscriber to `/run/vaned.sock` for real-time hotkey & AC events.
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
