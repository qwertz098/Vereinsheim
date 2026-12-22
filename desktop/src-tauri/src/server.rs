//! Vereinsheim's own server as a child process: the bundled Python runs `app.desktop` (backend/app/desktop.py says how
//! the two talk). Its standard input stays open as long as the window lives; closing it ends the server, and the
//! system closes it too when this program crashes. So there is no process to hunt for, on any system.

use serde::Deserialize;
use std::fs::{self, File, OpenOptions};
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::thread;
use std::time::{Duration, Instant};

/// Longer than the server needs: the current recipient of a mailing, then a running backup or restore, then the last
/// state for the other computers, then the backup of what changed today (backend/app/backup.py, CLOSING_SECONDS).
const STOP_LIMIT: Duration = Duration::from_secs(1200);

#[derive(Deserialize, Debug, PartialEq)]
#[serde(tag = "state", rename_all = "snake_case")]
pub enum Said {
    Ready { url: String },
    Error { code: String, text: String },
    /// On closing: the last changes could not be written into the shared folder.
    NotShared,
}

#[derive(Debug, PartialEq)]
pub enum Event {
    Said(Said),
    /// The process has ended (after `Error`, on `stop`, or unexpectedly).
    Ended,
}

pub struct Spec {
    /// resources/server of the installed app
    pub root: PathBuf,
    pub data: PathBuf,
    pub cache: PathBuf,
    pub backups: Option<PathBuf>,
    /// the folder shared with other computers
    pub shared: Option<PathBuf>,
}

pub fn python(root: &Path) -> PathBuf {
    if cfg!(windows) { root.join("python").join("python.exe") } else { root.join("python").join("bin").join("python3") }
}

pub fn command(spec: &Spec) -> Command {
    let mut c = Command::new(python(&spec.root));
    c.current_dir(&spec.root).args(["-m", "app.desktop", "--data"]).arg(&spec.data);
    c.arg("--web").arg(spec.root.join("web"));
    if let Some(folder) = &spec.backups {
        c.arg("--backups").arg(folder);
    }
    if let Some(folder) = &spec.shared {
        c.arg("--shared").arg(folder);
    }
    for (name, _) in std::env::vars_os() {
        if name.to_string_lossy().starts_with("PYTHON") {
            c.env_remove(name);
        }
    }
    c.envs([("PYTHONNOUSERSITE", "1"), ("PYTHONUTF8", "1"), ("PYTHONUNBUFFERED", "1")]);
    c.env("PYTHONPYCACHEPREFIX", spec.cache.join("python")); // the program folder stays as installed
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        c.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    c
}

/// What Python says before Vereinsheim's own log starts (a damaged installation, for example).
fn start_log(data: &Path) -> std::io::Result<File> {
    let folder = data.join("logs");
    fs::create_dir_all(&folder)?;
    OpenOptions::new().create(true).write(true).truncate(true).open(folder.join("start.log"))
}

pub struct Server {
    child: Child,
    kept_back: Arc<AtomicBool>,
}

impl Server {
    /// Starts the server; `tell` is called from a thread of its own for everything it says and once when it ended.
    pub fn start(spec: &Spec, tell: impl Fn(Event) + Send + 'static) -> std::io::Result<Server> {
        let log = start_log(&spec.data)?;
        let mut child = command(spec).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(log).spawn()?;
        let out = child.stdout.take().expect("piped");
        let kept_back = Arc::new(AtomicBool::new(false));
        let noted = kept_back.clone();
        thread::spawn(move || {
            for line in BufReader::new(out).lines().map_while(Result::ok) {
                if let Ok(said) = serde_json::from_str(&line) {
                    if said == Said::NotShared {
                        noted.store(true, Ordering::SeqCst);
                    }
                    tell(Event::Said(said));
                }
            }
            tell(Event::Ended);
        });
        Ok(Server { child, kept_back })
    }

    /// Asks the server to end and waits for it; one that does not is ended. Returns whether the last changes are only on
    /// this computer although it shares a folder with others.
    pub fn stop(mut self) -> bool {
        drop(self.child.stdin.take());
        let until = Instant::now() + STOP_LIMIT;
        while Instant::now() < until {
            if !matches!(self.child.try_wait(), Ok(None)) {
                thread::sleep(Duration::from_millis(100)); // what it said last is still being read
                return self.kept_back.load(Ordering::SeqCst);
            }
            thread::sleep(Duration::from_millis(50));
        }
        let _ = self.child.kill();
        let _ = self.child.wait();
        self.kept_back.load(Ordering::SeqCst)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_what_the_server_says() {
        let ready = serde_json::from_str::<Said>(r#"{"state": "ready", "url": "http://127.0.0.1:8766/x"}"#).unwrap();
        assert_eq!(ready, Said::Ready { url: "http://127.0.0.1:8766/x".into() });
        let error = serde_json::from_str::<Said>(r#"{"state": "error", "code": "in_use", "text": "/d"}"#).unwrap();
        assert_eq!(error, Said::Error { code: "in_use".into(), text: "/d".into() });
    }

    #[cfg(unix)]
    #[test]
    fn the_server_ends_when_its_input_closes() {
        use std::os::unix::fs::PermissionsExt;
        use std::sync::mpsc;
        let root = std::env::temp_dir().join(format!("vereinsheim-test-{}", std::process::id()));
        let bin = root.join("python").join("bin");
        fs::create_dir_all(&bin).unwrap();
        // stands in for Python: says something else first, then that it is ready, and waits for its input to close
        let script = "#!/bin/sh\necho noise\necho '{\"state\": \"ready\", \"url\": \"u\"}'\ncat > /dev/null\necho '{\"state\": \"not_shared\"}'\n";
        fs::write(bin.join("python3"), script).unwrap();
        fs::set_permissions(bin.join("python3"), fs::Permissions::from_mode(0o755)).unwrap();
        let spec = Spec { root: root.clone(), data: root.join("data"), cache: root.join("cache"), backups: None, shared: None };
        let (tx, rx) = mpsc::channel();
        let server = Server::start(&spec, move |e| tx.send(e).unwrap()).unwrap();
        let wait = Duration::from_secs(10);
        assert_eq!(rx.recv_timeout(wait).unwrap(), Event::Said(Said::Ready { url: "u".into() }));
        let started = Instant::now();
        assert!(server.stop());
        assert_eq!(rx.recv_timeout(wait).unwrap(), Event::Said(Said::NotShared));
        assert_eq!(rx.recv_timeout(wait).unwrap(), Event::Ended);
        assert!(started.elapsed() < Duration::from_secs(5));
        fs::remove_dir_all(root).unwrap();
    }
}
