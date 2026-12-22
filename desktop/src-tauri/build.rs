fn main() {
    // scripts/build_server.py fills this folder; it must exist for a build without it (cargo test)
    std::fs::create_dir_all("server").expect("server folder");
    tauri_build::build();
}
