#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    // Prevent blank/corrupted WebKitGTK canvas on Wayland + hybrid NVIDIA (e.g., CachyOS COSMIC)
    if std::env::var_os("WEBKIT_DISABLE_DMABUF_RENDERER").is_none() {
        std::env::set_var("WEBKIT_DISABLE_DMABUF_RENDERER", "1");
    }

    vane_lib::run();
}
