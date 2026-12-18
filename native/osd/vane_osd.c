#define _GNU_SOURCE
#include <cairo/cairo.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <pango/pangocairo.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>

#include "wlr-layer-shell-unstable-v1-client-protocol.h"

#define OSD_W 268
#define OSD_H 64
#define FADE_MS 220

static volatile sig_atomic_t g_quit = 0;

static void handle_sig(int sig) {
    (void)sig;
    g_quit = 1;
}

static uint64_t now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000ULL + (uint64_t)ts.tv_nsec / 1000000ULL;
}

static void parse_hex_rgb(const char *hex, double *r, double *g, double *b) {
    if (!hex) return;
    if (hex[0] == '#') hex++;
    if (strlen(hex) != 6) return;
    unsigned int v = (unsigned int)strtoul(hex, NULL, 16);
    *r = ((v >> 16) & 0xFF) / 255.0;
    *g = ((v >> 8) & 0xFF) / 255.0;
    *b = (v & 0xFF) / 255.0;
}

static void rounded_rect(cairo_t *cr, double x, double y, double w, double h, double r) {
    cairo_new_sub_path(cr);
    cairo_arc(cr, x + w - r, y + r, r, -M_PI / 2.0, 0.0);
    cairo_arc(cr, x + w - r, y + h - r, r, 0.0, M_PI / 2.0);
    cairo_arc(cr, x + r, y + h - r, r, M_PI / 2.0, M_PI);
    cairo_arc(cr, x + r, y + r, r, M_PI, 3.0 * M_PI / 2.0);
    cairo_close_path(cr);
}

static void draw_icon(cairo_t *cr, const char *icon, double cx, double cy, double ar, double ag, double ab, double alpha) {
    cairo_save(cr);
    cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
    cairo_set_line_join(cr, CAIRO_LINE_JOIN_ROUND);
    cairo_set_line_width(cr, 2.1);
    cairo_set_source_rgba(cr, ar, ag, ab, alpha);

    if (strcmp(icon, "quiet") == 0) {
        // Minimal leaf
        cairo_move_to(cr, cx - 7, cy + 6);
        cairo_curve_to(cr, cx - 8, cy - 5, cx + 2, cy - 9, cx + 8, cy - 8);
        cairo_curve_to(cr, cx + 7, cy + 2, cx + 1, cy + 8, cx - 7, cy + 6);
        cairo_stroke(cr);
        cairo_move_to(cr, cx - 6, cy + 5);
        cairo_line_to(cr, cx + 2, cy - 2);
        cairo_stroke(cr);
    } else if (strcmp(icon, "performance") == 0) {
        // Crisp flame / bolt
        cairo_move_to(cr, cx + 1, cy - 9);
        cairo_line_to(cr, cx - 6, cy + 1);
        cairo_line_to(cr, cx + 0, cy + 1);
        cairo_line_to(cr, cx - 1, cy + 9);
        cairo_line_to(cr, cx + 6, cy - 1);
        cairo_line_to(cr, cx + 0, cy - 1);
        cairo_close_path(cr);
        cairo_stroke(cr);
    } else if (strcmp(icon, "aura") == 0) {
        // 4-point sparkle
        cairo_move_to(cr, cx, cy - 9);
        cairo_line_to(cr, cx + 2.5, cy - 2.5);
        cairo_line_to(cr, cx + 9, cy);
        cairo_line_to(cr, cx + 2.5, cy + 2.5);
        cairo_line_to(cr, cx, cy + 9);
        cairo_line_to(cr, cx - 2.5, cy + 2.5);
        cairo_line_to(cr, cx - 9, cy);
        cairo_line_to(cr, cx - 2.5, cy - 2.5);
        cairo_close_path(cr);
        cairo_stroke(cr);
    } else if (strcmp(icon, "kbd") == 0) {
        // Keyboard deck icon
        rounded_rect(cr, cx - 9, cy - 6, 18, 12, 2.5);
        cairo_stroke(cr);
        cairo_move_to(cr, cx - 5, cy - 2);
        cairo_line_to(cr, cx - 3, cy - 2);
        cairo_move_to(cr, cx - 1, cy - 2);
        cairo_line_to(cr, cx + 1, cy - 2);
        cairo_move_to(cr, cx + 3, cy - 2);
        cairo_line_to(cr, cx + 5, cy - 2);
        cairo_move_to(cr, cx - 4, cy + 2.5);
        cairo_line_to(cr, cx + 4, cy + 2.5);
        cairo_stroke(cr);
    } else if (strcmp(icon, "gpu") == 0) {
        // Chip square
        rounded_rect(cr, cx - 7, cy - 7, 14, 14, 2.5);
        cairo_stroke(cr);
        rounded_rect(cr, cx - 3, cy - 3, 6, 6, 1.0);
        cairo_fill(cr);
    } else {
        // Balanced / Manual gauge arc
        cairo_arc(cr, cx, cy + 1, 8.0, M_PI * 0.8, M_PI * 2.2);
        cairo_stroke(cr);
        cairo_move_to(cr, cx, cy + 1);
        cairo_line_to(cr, cx + 4.5, cy - 3.5);
        cairo_stroke(cr);
    }

    cairo_restore(cr);
}

typedef struct {
    struct wl_display *display;
    struct wl_compositor *compositor;
    struct wl_shm *shm;
    struct zwlr_layer_shell_v1 *layer_shell;
    struct wl_surface *surface;
    struct zwlr_layer_surface_v1 *layer_surface;
    struct wl_buffer *buffer;
    void *shm_data;
    int shm_size;
    bool configured;
} OsdApp;

static void registry_global(void *data, struct wl_registry *reg, uint32_t name,
                            const char *iface, uint32_t ver) {
    OsdApp *app = data;
    if (strcmp(iface, wl_compositor_interface.name) == 0) {
        app->compositor = wl_registry_bind(reg, name, &wl_compositor_interface, ver < 4 ? ver : 4);
    } else if (strcmp(iface, wl_shm_interface.name) == 0) {
        app->shm = wl_registry_bind(reg, name, &wl_shm_interface, 1);
    } else if (strcmp(iface, zwlr_layer_shell_v1_interface.name) == 0) {
        app->layer_shell = wl_registry_bind(reg, name, &zwlr_layer_shell_v1_interface, 1);
    }
}

static void registry_remove(void *data, struct wl_registry *reg, uint32_t name) {
    (void)data; (void)reg; (void)name;
}

static const struct wl_registry_listener reg_listener = {
    .global = registry_global,
    .global_remove = registry_remove,
};

static void layer_configure(void *data, struct zwlr_layer_surface_v1 *ls,
                            uint32_t serial, uint32_t w, uint32_t h) {
    (void)w; (void)h;
    OsdApp *app = data;
    zwlr_layer_surface_v1_ack_configure(ls, serial);
    app->configured = true;
}

static void layer_closed(void *data, struct zwlr_layer_surface_v1 *ls) {
    (void)data; (void)ls;
    g_quit = 1;
}

static const struct zwlr_layer_surface_v1_listener ls_listener = {
    .configure = layer_configure,
    .closed = layer_closed,
};

static int create_shm_file(size_t size) {
    char name[] = "/vane-osd-XXXXXX";
    int fd = memfd_create(name, MFD_CLOEXEC);
    if (fd < 0) return -1;
    if (ftruncate(fd, (off_t)size) < 0) {
        close(fd);
        return -1;
    }
    return fd;
}

static void render_frame(OsdApp *app, const char *title, const char *value,
                         const char *icon, int steps,
                         double bgr, double bgg, double bgb,
                         double fgr, double fgg, double fgb,
                         double ar, double ag, double ab,
                         double alpha) {
    cairo_surface_t *surf = cairo_image_surface_create_for_data(
        (unsigned char *)app->shm_data, CAIRO_FORMAT_ARGB32, OSD_W, OSD_H, OSD_W * 4);
    cairo_t *cr = cairo_create(surf);

    // Clear transparent
    cairo_set_operator(cr, CAIRO_OPERATOR_CLEAR);
    cairo_paint(cr);
    cairo_set_operator(cr, CAIRO_OPERATOR_OVER);

    // Sleek 1px bordered matte-translucent pill
    rounded_rect(cr, 1.5, 1.5, OSD_W - 3.0, OSD_H - 3.0, 15.0);
    cairo_set_source_rgba(cr, bgr, bgg, bgb, 0.92 * alpha);
    cairo_fill_preserve(cr);
    cairo_set_source_rgba(cr, ar, ag, ab, 0.42 * alpha);
    cairo_set_line_width(cr, 1.2);
    cairo_stroke(cr);

    // Left icon badge
    rounded_rect(cr, 12.0, 12.0, 40.0, 40.0, 11.0);
    cairo_set_source_rgba(cr, ar, ag, ab, 0.16 * alpha);
    cairo_fill(cr);
    draw_icon(cr, icon, 32.0, 32.0, ar, ag, ab, alpha);

    // Text via PangoCairo (full UTF-8 Turkish support: ş, ğ, ü, ö, ç, İ, ı)
    PangoLayout *layout = pango_cairo_create_layout(cr);
    PangoFontDescription *fd_title = pango_font_description_from_string("Sans 8.5");
    pango_layout_set_font_description(layout, fd_title);
    pango_layout_set_text(layout, title, -1);
    cairo_set_source_rgba(cr, fgr, fgg, fgb, 0.58 * alpha);
    cairo_move_to(cr, 64.0, steps >= 0 ? 11.0 : 14.0);
    pango_cairo_show_layout(cr, layout);
    pango_font_description_free(fd_title);

    PangoFontDescription *fd_val = pango_font_description_from_string("Sans Bold 11.5");
    pango_layout_set_font_description(layout, fd_val);
    pango_layout_set_text(layout, value, -1);
    cairo_set_source_rgba(cr, fgr, fgg, fgb, 0.96 * alpha);
    cairo_move_to(cr, 64.0, steps >= 0 ? 25.0 : 30.0);
    pango_cairo_show_layout(cr, layout);
    pango_font_description_free(fd_val);
    g_object_unref(layout);

    // Optional 3-segment brightness bar (steps = 0..3)
    if (steps >= 0) {
        double bx = 64.0;
        double by = 48.0;
        double seg_w = 56.0;
        double gap = 6.0;
        for (int i = 0; i < 3; i++) {
            rounded_rect(cr, bx + i * (seg_w + gap), by, seg_w, 5.0, 2.5);
            if (i < steps) {
                cairo_set_source_rgba(cr, ar, ag, ab, 0.95 * alpha);
            } else {
                cairo_set_source_rgba(cr, fgr, fgg, fgb, 0.14 * alpha);
            }
            cairo_fill(cr);
        }
    }

    cairo_destroy(cr);
    cairo_surface_destroy(surf);

    wl_surface_attach(app->surface, app->buffer, 0, 0);
    wl_surface_damage_buffer(app->surface, 0, 0, OSD_W, OSD_H);
    wl_surface_commit(app->surface);
    wl_display_flush(app->display);
}

static void replace_previous_instance(void) {
    char pid_path[128];
    snprintf(pid_path, sizeof(pid_path), "/tmp/vane-osd-%u.pid", (unsigned)getuid());

    FILE *f = fopen(pid_path, "r");
    if (f) {
        long old_pid = 0;
        if (fscanf(f, "%ld", &old_pid) == 1 && old_pid > 1 && old_pid != (long)getpid()) {
            kill((pid_t)old_pid, SIGTERM);
        }
        fclose(f);
    }

    f = fopen(pid_path, "w");
    if (f) {
        fprintf(f, "%ld\n", (long)getpid());
        fclose(f);
    }
}

int main(int argc, char **argv) {
    const char *title = "Vane";
    const char *value = "Balanced";
    const char *icon = "balanced";
    const char *bg_hex = "#181715";
    const char *fg_hex = "#f4efe9";
    const char *accent_hex = "#e58e26";
    int steps = -1;
    int duration_ms = 1600;

    for (int i = 1; i + 1 < argc; i++) {
        if (strcmp(argv[i], "--title") == 0) title = argv[++i];
        else if (strcmp(argv[i], "--value") == 0) value = argv[++i];
        else if (strcmp(argv[i], "--icon") == 0) icon = argv[++i];
        else if (strcmp(argv[i], "--bg") == 0) bg_hex = argv[++i];
        else if (strcmp(argv[i], "--fg") == 0) fg_hex = argv[++i];
        else if (strcmp(argv[i], "--accent") == 0) accent_hex = argv[++i];
        else if (strcmp(argv[i], "--steps") == 0) steps = atoi(argv[++i]);
        else if (strcmp(argv[i], "--duration") == 0) duration_ms = atoi(argv[++i]);
    }

    signal(SIGTERM, handle_sig);
    signal(SIGINT, handle_sig);
    replace_previous_instance();

    double bgr = 0.094, bgg = 0.090, bgb = 0.082;
    double fgr = 0.957, fgg = 0.937, fgb = 0.914;
    double ar = 0.898, ag = 0.557, ab = 0.149;
    parse_hex_rgb(bg_hex, &bgr, &bgg, &bgb);
    parse_hex_rgb(fg_hex, &fgr, &fgg, &fgb);
    parse_hex_rgb(accent_hex, &ar, &ag, &ab);

    OsdApp app = {0};
    app.display = wl_display_connect(NULL);
    if (!app.display) return 1;

    struct wl_registry *reg = wl_display_get_registry(app.display);
    wl_registry_add_listener(reg, &reg_listener, &app);
    wl_display_roundtrip(app.display);

    if (!app.compositor || !app.shm || !app.layer_shell) {
        wl_display_disconnect(app.display);
        return 1;
    }

    app.surface = wl_compositor_create_surface(app.compositor);
    // Empty input region -> 100% click-through
    struct wl_region *empty_region = wl_compositor_create_region(app.compositor);
    wl_surface_set_input_region(app.surface, empty_region);
    wl_region_destroy(empty_region);

    app.layer_surface = zwlr_layer_shell_v1_get_layer_surface(
        app.layer_shell, app.surface, NULL,
        ZWLR_LAYER_SHELL_V1_LAYER_OVERLAY, "vane-osd");

    zwlr_layer_surface_v1_set_size(app.layer_surface, OSD_W, OSD_H);
    zwlr_layer_surface_v1_set_anchor(app.layer_surface, ZWLR_LAYER_SURFACE_V1_ANCHOR_BOTTOM);
    zwlr_layer_surface_v1_set_margin(app.layer_surface, 0, 0, 76, 0);
    // Zero focus steal from fullscreen games / IDE / browser
    zwlr_layer_surface_v1_set_keyboard_interactivity(
        app.layer_surface, ZWLR_LAYER_SURFACE_V1_KEYBOARD_INTERACTIVITY_NONE);
    zwlr_layer_surface_v1_add_listener(app.layer_surface, &ls_listener, &app);

    wl_surface_commit(app.surface);
    while (!app.configured && !g_quit) {
        if (wl_display_dispatch(app.display) < 0) break;
    }

    app.shm_size = OSD_W * OSD_H * 4;
    int fd = create_shm_file((size_t)app.shm_size);
    if (fd < 0) return 1;
    app.shm_data = mmap(NULL, (size_t)app.shm_size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    struct wl_shm_pool *pool = wl_shm_create_pool(app.shm, fd, app.shm_size);
    app.buffer = wl_shm_pool_create_buffer(pool, 0, OSD_W, OSD_H, OSD_W * 4, WL_SHM_FORMAT_ARGB8888);
    wl_shm_pool_destroy(pool);
    close(fd);

    uint64_t start = now_ms();
    uint64_t fade_start = start + (uint64_t)(duration_ms > FADE_MS ? duration_ms - FADE_MS : 200);
    uint64_t end = start + (uint64_t)duration_ms;

    render_frame(&app, title, value, icon, steps, bgr, bgg, bgb, fgr, fgg, fgb, ar, ag, ab, 1.0);

    int wl_fd = wl_display_get_fd(app.display);
    while (!g_quit) {
        uint64_t t = now_ms();
        if (t >= end) break;

        if (t >= fade_start) {
            double rem = (double)(end - t) / (double)FADE_MS;
            if (rem < 0.0) rem = 0.0;
            render_frame(&app, title, value, icon, steps, bgr, bgg, bgb, fgr, fgg, fgb, ar, ag, ab, rem);
        }

        struct pollfd pfd = { .fd = wl_fd, .events = POLLIN };
        int timeout = (t >= fade_start) ? 16 : 50;
        if (poll(&pfd, 1, timeout) > 0 && (pfd.revents & POLLIN)) {
            if (wl_display_dispatch(app.display) < 0) break;
        }
    }

    wl_buffer_destroy(app.buffer);
    munmap(app.shm_data, (size_t)app.shm_size);
    zwlr_layer_surface_v1_destroy(app.layer_surface);
    wl_surface_destroy(app.surface);
    wl_display_disconnect(app.display);
    return 0;
}
