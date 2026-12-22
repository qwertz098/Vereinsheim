//! Vereinsheim on one computer: a window with its own server (Kristian, 2026-12-22: „Eigenes Fenster mit Tauri“).
//! The window shows the same web app as a server does; everything that is particular to one computer is in the
//! backend (app/desktop.py, app/local.py). Here are only the window, its menu, downloads and links.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod server;

use serde::{Deserialize, Serialize};
use server::{Event, Said, Server, Spec};
use std::fs;
use std::path::{Path, PathBuf};
use std::collections::HashMap;
use std::sync::Mutex;
use std::thread;
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem, Submenu};
use tauri::webview::{DownloadEvent, NewWindowResponse};
use tauri::{AppHandle, Manager, RunEvent, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons};
use tauri_plugin_opener::OpenerExt;

const MAIN: &str = "main";
const HELP: &str = "help";
/// any other page of the app opened beside the main window (the privacy notice, a member while importing)
const PAGE: &str = "page";

/// What the person set in the menu. It is about this computer, so it is not in the club's database.
#[derive(Serialize, Deserialize, Default)]
struct Config {
    backup_folder: Option<PathBuf>,
    /// for several computers with one club (backend/app/shared)
    shared_folder: Option<PathBuf>,
}

#[derive(Default)]
struct State {
    server: Option<Server>,
    /// counts starts, so the end of a server that was stopped on purpose is no news
    run: u64,
    /// http://127.0.0.1:<port> of the running server
    origin: Option<Url>,
    /// the main window was asked to close: the server is ending and may still make a backup
    closing: bool,
    /// where running downloads go; on a Mac the end of one does not say it
    downloads: HashMap<Url, PathBuf>,
}

type Shared = Mutex<State>;

fn german() -> bool {
    sys_locale::get_locale().is_some_and(|l| l.to_lowercase().starts_with("de"))
}

fn say(en: &'static str, de: &'static str) -> &'static str {
    if german() { de } else { en }
}

/// Outside the folders that belong to the app itself: its uninstaller offers to delete those.
fn data_folder(app: &AppHandle) -> tauri::Result<PathBuf> {
    Ok(app.path().local_data_dir()?.join("Vereinsheim-Daten"))
}

fn config_file(app: &AppHandle) -> tauri::Result<PathBuf> {
    Ok(app.path().app_config_dir()?.join("desktop.json"))
}

fn read_config(app: &AppHandle) -> Config {
    config_file(app).ok().and_then(|p| fs::read(p).ok()).and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default()
}

fn write_config(app: &AppHandle, config: &Config) -> tauri::Result<()> {
    let path = config_file(app)?;
    fs::create_dir_all(path.parent().expect("a folder"))?;
    fs::write(path, serde_json::to_vec_pretty(config)?)?;
    Ok(())
}

/// The page of the app itself (ui/index.html) with what it should say.
fn own_page(state: &str, detail: &str) -> String {
    let mut fragment = Url::parse("x://x").expect("fixed");
    fragment.query_pairs_mut().append_pair("lang", if german() { "de" } else { "en" }).append_pair("state", state);
    if !detail.is_empty() {
        fragment.query_pairs_mut().append_pair("detail", detail);
    }
    format!("index.html#{}", fragment.query().unwrap_or_default())
}

fn show_own_page(app: &AppHandle, state: &str, detail: &str) {
    let Some(window) = app.get_webview_window(MAIN) else { return };
    let base = if cfg!(windows) { "http://tauri.localhost/" } else { "tauri://localhost/" };
    if let Ok(url) = Url::parse(&format!("{base}{}", own_page(state, detail))) {
        let _ = window.navigate(url);
    }
}

fn same_origin(url: &Url, origin: Option<&Url>) -> bool {
    origin.is_some_and(|o| (o.scheme(), o.host_str(), o.port()) == (url.scheme(), url.host_str(), url.port()))
}

/// Whether a page may open inside the app: the running server's and the app's own.
fn belongs_here(url: &Url, origin: Option<&Url>) -> bool {
    match url.scheme() {
        "tauri" | "blob" | "about" => true,
        _ => same_origin(url, origin) || (cfg!(windows) && url.host_str() == Some("tauri.localhost")),
    }
}

fn origin(app: &AppHandle) -> Option<Url> {
    app.state::<Shared>().lock().unwrap().origin.clone()
}

/// Links to the internet, e-mail and phone go to the program the computer has for them; nothing else does.
fn open_outside(app: &AppHandle, url: &Url) {
    if matches!(url.scheme(), "http" | "https" | "mailto" | "tel") {
        let _ = app.opener().open_url(url.as_str(), None::<&str>);
    }
}

/// A name that is still free: "list.pdf", "list (2).pdf", …
fn free_name(folder: &Path, name: &Path) -> PathBuf {
    let stem = name.file_stem().unwrap_or_default().to_string_lossy().into_owned();
    let extension = name.extension().map(|e| format!(".{}", e.to_string_lossy())).unwrap_or_default();
    (1..)
        .map(|n| folder.join(if n == 1 { format!("{stem}{extension}") } else { format!("{stem} ({n}){extension}") }))
        .find(|p| !p.exists())
        .expect("a free name")
}

/// A window with the rules every page of the app follows: downloads go to the download folder and are shown there,
/// other pages open outside.
fn window(app: &AppHandle, label: &str, url: WebviewUrl) -> tauri::Result<WebviewWindow> {
    let (navigating, opening) = (app.clone(), app.clone());
    let mut builder = WebviewWindowBuilder::new(app, label, url);
    // on a Mac the menu belongs to the app, not to a window (main)
    if label == MAIN && !cfg!(target_os = "macos") {
        builder = builder.menu(menu(app)?);
    }
    builder
        .title("Vereinsheim")
        .inner_size(1280.0, 860.0)
        .min_inner_size(400.0, 500.0)
        .on_navigation(move |url| {
            let here = belongs_here(url, origin(&navigating).as_ref());
            if !here {
                open_outside(&navigating, url);
            }
            here
        })
        .on_new_window(move |url, _| {
            if same_origin(&url, origin(&opening).as_ref()) {
                // the help; not from inside this callback, where Windows would wait for itself
                let app = opening.clone();
                thread::spawn(move || open_beside(&app, url));
            } else {
                open_outside(&opening, &url);
            }
            NewWindowResponse::Deny
        })
        // the page's title is the club's name (frontend/src/theme.ts), so the window and the taskbar show it too
        .on_document_title_changed(|window, title| {
            let _ = window.set_title(if title.is_empty() { "Vereinsheim" } else { &title });
        })
        .on_download(|webview, event| {
            match event {
                DownloadEvent::Requested { url, destination } => {
                    if let (Ok(folder), Some(name)) = (webview.path().download_dir(), destination.file_name()) {
                        *destination = free_name(&folder, Path::new(name));
                    }
                    webview.state::<Shared>().lock().unwrap().downloads.insert(url, destination.clone());
                }
                DownloadEvent::Finished { url, path, success } => {
                    let chosen = webview.state::<Shared>().lock().unwrap().downloads.remove(&url);
                    if let (true, Some(path)) = (success, path.or(chosen)) {
                        let _ = webview.opener().reveal_item_in_dir(path);
                    }
                }
                _ => {}
            }
            true
        })
        .build()
}

fn open_beside(app: &AppHandle, url: Url) {
    let label = if url.path().starts_with("/help") { HELP } else { PAGE };
    match app.get_webview_window(label) {
        Some(open) => {
            let _ = open.navigate(url);
            let _ = open.set_focus();
        }
        None => {
            let _ = window(app, label, WebviewUrl::External(url));
        }
    }
}

fn start(app: &AppHandle) {
    let run = {
        let state = app.state::<Shared>();
        let mut state = state.lock().unwrap();
        state.run += 1;
        state.origin = None;
        state.run
    };
    let started = (|| -> Result<Server, Box<dyn std::error::Error>> {
        let config = read_config(app);
        let spec = Spec {
            root: plain(app.path().resource_dir()?.join("server")),
            data: data_folder(app)?,
            cache: app.path().app_cache_dir()?,
            backups: config.backup_folder,
            shared: config.shared_folder,
        };
        let handle = app.clone();
        Ok(Server::start(&spec, move |event| heard(&handle, run, event))?)
    })();
    match started {
        Ok(server) => app.state::<Shared>().lock().unwrap().server = Some(server),
        Err(e) => show_own_page(app, "failed", &e.to_string()),
    }
}

/// Windows gives the resource folder as \\?\C:\…, which Python does not take as its working folder.
fn plain(path: PathBuf) -> PathBuf {
    match path.to_str().and_then(|p| p.strip_prefix(r"\\?\")) {
        Some(rest) => match rest.strip_prefix(r"UNC\") {
            Some(share) => PathBuf::from(format!(r"\\{share}")),
            None => PathBuf::from(rest),
        },
        None => path,
    }
}

fn heard(app: &AppHandle, run: u64, event: Event) {
    let state = app.state::<Shared>();
    let mut state = state.lock().unwrap();
    if state.run != run {
        return;
    }
    let (page, detail) = match event {
        Event::Said(Said::Ready { url }) => {
            let Ok(url) = Url::parse(&url) else { return };
            state.origin = Some(url.clone());
            drop(state);
            if let Some(window) = app.get_webview_window(MAIN) {
                let _ = window.navigate(url);
            }
            return;
        }
        Event::Said(Said::NotShared) => return, // `close` asks for it
        Event::Said(Said::Error { code, text }) => (if code == "in_use" { "in_use" } else { "failed" }, text),
        Event::Ended => {
            let logs = data_folder(app).map(|d| d.join("logs").display().to_string()).unwrap_or_default();
            (if state.origin.is_some() { "stopped" } else { "failed" }, logs)
        }
    };
    state.run += 1; // the end that follows an error adds nothing
    state.origin = None;
    drop(state);
    show_own_page(app, page, &detail);
}

/// Returns whether the last changes could not be written into the shared folder.
fn stop(app: &AppHandle) -> bool {
    let server = {
        let state = app.state::<Shared>();
        let mut state = state.lock().unwrap();
        state.run += 1;
        state.server.take()
    };
    server.is_some_and(Server::stop)
}

/// Ends the program: the page says so while the server finishes (it may back up what was entered today). Asked a
/// second time it ends at once; the server then finishes on its own.
fn close(app: &AppHandle) {
    let again = std::mem::replace(&mut app.state::<Shared>().lock().unwrap().closing, true);
    if again {
        app.exit(0);
        return;
    }
    show_own_page(app, "closing", "");
    let app = app.clone();
    thread::spawn(move || {
        if stop(&app) {
            let text = say(
                "The shared folder could not be reached. Your last changes are only on this computer for now. They reach \
                 the others when Vereinsheim is opened here again while the folder is there.",
                "Der gemeinsame Ordner war nicht erreichbar. Deine letzten Änderungen sind vorerst nur auf diesem Rechner. \
                 Die anderen bekommen sie, wenn du Vereinsheim hier wieder öffnest und der Ordner da ist.",
            );
            app.dialog().message(text).title("Vereinsheim").blocking_show();
        }
        app.exit(0);
    });
}

#[derive(Clone, Copy)]
enum Folder {
    Backups,
    Shared,
}

fn choose_folder(app: &AppHandle, which: Folder) {
    let handle = app.clone();
    let config = read_config(app);
    let (title, current, consequence) = match which {
        Folder::Backups => (
            say("Folder for the backups", "Ordner für die Sicherungen"),
            config.backup_folder,
            say("Backups go to this folder from now on.", "Sicherungen kommen ab jetzt in diesen Ordner."),
        ),
        Folder::Shared => (
            say("Folder shared with other computers", "Gemeinsamer Ordner mit anderen Rechnern"),
            config.shared_folder,
            say(
                "This folder is for several computers with the same club. You set it up in the program afterwards.",
                "Dieser Ordner ist für mehrere Rechner mit demselben Verein. Du richtest ihn danach im Programm ein.",
            ),
        ),
    };
    let mut dialog = app.dialog().file().set_title(title);
    if let Some(folder) = current {
        dialog = dialog.set_directory(folder);
    }
    dialog.pick_folder(move |picked| {
        let Some(folder) = picked.and_then(|p| p.into_path().ok()) else { return };
        let app = handle.clone();
        // the server reads the folder when it starts; what is typed and not saved would be lost, so ask
        handle
            .dialog()
            .message(format!(
                "{}\n\n{} {}",
                folder.display(),
                consequence,
                say(
                    "Vereinsheim restarts for it: input that is not saved is lost.",
                    "Vereinsheim startet dafür neu: Nicht gespeicherte Eingaben gehen verloren."
                )
            ))
            .title("Vereinsheim")
            .buttons(MessageDialogButtons::OkCancelCustom(
                say("Use this folder", "Ordner verwenden").into(),
                say("Cancel", "Abbrechen").into(),
            ))
            .show(move |yes| {
                if !yes {
                    return;
                }
                let mut config = read_config(&app);
                match which {
                    Folder::Backups => {
                        // the folder in the data folder is what counts without a choice
                        let default = data_folder(&app).is_ok_and(|d| d.join("backups") == folder);
                        config.backup_folder = (!default).then_some(folder);
                    }
                    Folder::Shared => config.shared_folder = Some(folder),
                }
                if let Err(e) = write_config(&app, &config) {
                    app.dialog().message(e.to_string()).title("Vereinsheim").show(|_| {});
                    return;
                }
                thread::spawn(move || {
                    show_own_page(&app, "starting", "");
                    for label in [HELP, PAGE] {
                        if let Some(beside) = app.get_webview_window(label) {
                            let _ = beside.close(); // the new server may have another address
                        }
                    }
                    stop(&app);
                    start(&app);
                });
            });
    });
}

fn menu(app: &AppHandle) -> tauri::Result<Menu<tauri::Wry>> {
    let item = |id: &str, text: &str| MenuItem::with_id(app, id, text, true, None::<&str>);
    let main = Submenu::with_items(
        app,
        "Vereinsheim",
        true,
        &[
            &item("backups", say("Backup folder …", "Sicherungsordner …"))?,
            &item("shared", say("Shared folder …", "Gemeinsamer Ordner …"))?,
            &item("data", say("Show the data folder", "Datenordner zeigen"))?,
            &PredefinedMenuItem::separator(app)?,
            &MenuItem::with_id(app, "quit", say("Quit", "Beenden"), true, Some("CmdOrCtrl+Q"))?,
        ],
    )?;
    if !cfg!(target_os = "macos") {
        return Menu::with_items(app, &[&main]);
    }
    // a Mac takes the shortcuts for copying and pasting from this menu; without it they do nothing
    let edit = Submenu::with_items(
        app,
        say("Edit", "Bearbeiten"),
        true,
        &[
            &PredefinedMenuItem::undo(app, Some(say("Undo", "Widerrufen")))?,
            &PredefinedMenuItem::redo(app, Some(say("Redo", "Wiederholen")))?,
            &PredefinedMenuItem::separator(app)?,
            &PredefinedMenuItem::cut(app, Some(say("Cut", "Ausschneiden")))?,
            &PredefinedMenuItem::copy(app, Some(say("Copy", "Kopieren")))?,
            &PredefinedMenuItem::paste(app, Some(say("Paste", "Einsetzen")))?,
            &PredefinedMenuItem::select_all(app, Some(say("Select all", "Alles auswählen")))?,
        ],
    )?;
    Menu::with_items(app, &[&main, &edit])
}

fn main() {
    let app = tauri::Builder::default()
        // a second start shows the window of the first
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(window) = app.get_webview_window(MAIN) {
                let _ = window.unminimize();
                let _ = window.set_focus();
            }
        }))
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .manage(Shared::default())
        .on_menu_event(|app, event| match event.id().as_ref() {
            "backups" => choose_folder(app, Folder::Backups),
            "shared" => choose_folder(app, Folder::Shared),
            "data" => {
                if let Ok(folder) = data_folder(app) {
                    let _ = app.opener().open_path(folder.to_string_lossy(), None::<&str>);
                }
            }
            "quit" => close(app),
            _ => {}
        })
        .setup(|app| {
            let handle = app.handle().clone();
            if cfg!(target_os = "macos") {
                app.set_menu(menu(&handle)?)?;
            }
            window(&handle, MAIN, WebviewUrl::App(own_page("starting", "").into()))?;
            thread::spawn(move || start(&handle));
            Ok(())
        })
        .on_window_event(|window, event| {
            // closing the main window is quitting, also while the help is open
            if window.label() == MAIN && let tauri::WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                close(window.app_handle());
            }
        })
        .build(tauri::generate_context!())
        .expect("Vereinsheim could not open its window");
    app.run(|app, event| {
        if let RunEvent::Exit = event {
            stop(app);
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    fn url(text: &str) -> Url {
        Url::parse(text).unwrap()
    }

    #[test]
    fn only_the_own_server_opens_inside() {
        let origin = url("http://127.0.0.1:8766/local/open?ticket=x");
        assert!(belongs_here(&url("http://127.0.0.1:8766/admin/members"), Some(&origin)));
        assert!(belongs_here(&url("blob:http://127.0.0.1:8766/1"), Some(&origin)));
        assert!(!belongs_here(&url("http://127.0.0.1:9000/"), Some(&origin)));
        assert!(!belongs_here(&url("https://example.org/"), Some(&origin)));
        assert!(!belongs_here(&url("http://127.0.0.1:8766/"), None));
    }

    #[test]
    fn a_download_never_replaces_a_file() {
        let folder = std::env::temp_dir().join(format!("vereinsheim-names-{}", std::process::id()));
        fs::create_dir_all(&folder).unwrap();
        let name = Path::new("Mitglieder.xlsx");
        assert_eq!(free_name(&folder, name), folder.join("Mitglieder.xlsx"));
        fs::write(folder.join("Mitglieder.xlsx"), "x").unwrap();
        assert_eq!(free_name(&folder, name), folder.join("Mitglieder (2).xlsx"));
        fs::remove_dir_all(folder).unwrap();
    }

    #[test]
    fn the_own_page_gets_its_text_whole() {
        let page = own_page("failed", "C:\\Daten & mehr #1");
        assert!(page.starts_with("index.html#lang="));
        assert!(page.contains("state=failed") && page.contains("%26") && page.contains("%231"));
    }

    #[test]
    fn a_configuration_of_before_is_read() {
        let config: Config = serde_json::from_str(r#"{"backup_folder": "/usb"}"#).unwrap();
        assert_eq!((config.backup_folder, config.shared_folder), (Some(PathBuf::from("/usb")), None));
    }

    #[test]
    fn python_gets_a_path_it_understands() {
        assert_eq!(plain(PathBuf::from(r"\\?\C:\Program\server")), PathBuf::from(r"C:\Program\server"));
        assert_eq!(plain(PathBuf::from(r"\\?\UNC\nas\apps")), PathBuf::from(r"\\nas\apps"));
        assert_eq!(plain(PathBuf::from("/usr/lib")), PathBuf::from("/usr/lib"));
    }
}
