/*
 * vane-osd — Native Wayland Layer-Shell HUD overlay for COSMIC / Wayland.
 *
 * Renders a click-through, focusless obsidian glass pill at bottom-center using
 * zwlr_layer_shell_v1 + wl_shm + Cairo + PangoCairo.
 *
 * Stdin line protocol:
 *   SHOW|<icon>|<hex_color>|<title>|<subtitle>|<level_0_100_or_neg1>\n
 *   QUIT\n
 */

#define _GNU_SOURCE
#include <cairo/cairo.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <pango/pangocairo.h>
#include <poll.h>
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
#include "xdg-shell-client-protocol.h"

#define OSD_WIDTH 372
#define OSD_HEIGHT 88

#define FADE_IN_MS 110.0
#define HOLD_MS 1750.0
#define FADE_OUT_MS 240.0
#define TOTAL_MS (FADE_IN_MS + HOLD_MS + FADE_OUT_MS)

typedef struct {
    struct wl_display *display;
    struct wl_registry *registry;
    struct wl_compositor *compositor;
    struct wl_shm *shm;
    struct zwlr_layer_shell_v1 *layer_shell;

    struct wl_surface *surface;
    struct zwlr_layer_surface_v1 *layer_surface;
    bool configured;
    bool mapped;

    struct wl_buffer *buffer;
    void *shm_data;
    size_t shm_size;

    char icon[32];
    double accent_r, accent_g, accent_b;
    char title[128];
    char subtitle[128];
    int level; /* -1 = no bar, 0..100 = segmented bar */

    double trigger_time_ms;
    bool active;
} OsdApp;

static double now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1000.0 + (double)ts.tv_nsec / 1000000.0;
}

static void parse_hex_color(const char *hex, double *r, double *g, double *b) {
    unsigned int rv = 235, gv = 240, bv = 255;
    if (hex && hex[0] == '#' && strlen(hex) >= 7) {
        sscanf(hex + 1, "%02x%02x%02x", &rv, &gv, &bv);
    }
    *r = rv / 255.0;
    *g = gv / 255.0;
    *b = bv / 255.0;
}

static void rounded_rect(cairo_t *cr, double x, double y, double w, double h, double radius) {
    double deg = M_PI / 180.0;
    cairo_new_sub_path(cr);
    cairo_arc(cr, x + w - radius, y + radius, radius, -90 * deg, 0 * deg);
    cairo_arc(cr, x + w - radius, y + h - radius, radius, 0 * deg, 90 * deg);
    cairo_arc(cr, x + radius, y + h - radius, radius, 90 * deg, 180 * deg);
    cairo_arc(cr, x + radius, y + radius, radius, 180 * deg, 270 * deg);
    cairo_close_path(cr);
}

static void draw_vector_icon(cairo_t *cr, const char *icon, double cx, double cy,
                             double r, double g, double b, double alpha) {
    cairo_save(cr);
    cairo_set_source_rgba(cr, r, g, b, alpha);
    cairo_set_line_width(cr, 2.0);
    cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
    cairo_set_line_join(cr, CAIRO_LINE_JOIN_ROUND);

    if (strncmp(icon, "fan", 3) == 0) {
        /* Crisp 4-blade turbine + center hub */
        cairo_arc(cr, cx, cy, 3.0, 0, 2 * M_PI);
        cairo_fill(cr);
        for (int i = 0; i < 4; i++) {
            cairo_save(cr);
            cairo_translate(cr, cx, cy);
            cairo_rotate(cr, i * (M_PI / 2.0) + 0.25);
            cairo_move_to(cr, 3.2, 0.0);
            cairo_curve_to(cr, 7.0, -5.2, 11.5, -3.0, 10.5, 2.2);
            cairo_curve_to(cr, 8.2, 4.0, 5.0, 2.5, 3.2, 0.0);
            cairo_fill(cr);
            cairo_restore(cr);
        }
    } else if (strcmp(icon, "aura") == 0 || strcmp(icon, "brightness") == 0) {
        /* Keyboard cap outline + upward light rays */
        rounded_rect(cr, cx - 10, cy + 1, 20, 8, 2.5);
        cairo_stroke(cr);
        cairo_move_to(cr, cx - 6, cy - 3);
        cairo_line_to(cr, cx - 8, cy - 8);
        cairo_move_to(cr, cx, cy - 4);
        cairo_line_to(cr, cx, cy - 10);
        cairo_move_to(cr, cx + 6, cy - 3);
        cairo_line_to(cr, cx + 8, cy - 8);
        cairo_stroke(cr);
    } else if (strcmp(icon, "gpu") == 0) {
        /* Minimal GPU die / chip schematic */
        rounded_rect(cr, cx - 8, cy - 8, 16, 16, 3.0);
        cairo_stroke(cr);
        rounded_rect(cr, cx - 3.5, cy - 3.5, 7, 7, 1.5);
        cairo_fill(cr);
        for (int offset = -4; offset <= 4; offset += 4) {
            cairo_move_to(cr, cx + offset, cy - 8);
            cairo_line_to(cr, cx + offset, cy - 11);
            cairo_move_to(cr, cx + offset, cy + 8);
            cairo_line_to(cr, cx + offset, cy + 11);
            cairo_move_to(cr, cx - 8, cy + offset);
            cairo_line_to(cr, cx - 11, cy + offset);
            cairo_move_to(cr, cx + 8, cy + offset);
            cairo_line_to(cr, cx + 11, cy + offset);
        }
        cairo_stroke(cr);
    } else {
        /* Clean status ring */
        cairo_arc(cr, cx, cy, 8.5, 0, 2 * M_PI);
        cairo_stroke(cr);
        cairo_arc(cr, cx, cy, 3.5, 0, 2 * M_PI);
        cairo_fill(cr);
    }

    cairo_restore(cr);
}

static void render_osd_frame(OsdApp *app, double opacity) {
    if (!app->configured || !app->shm_data) {
        return;
    }

    memset(app->shm_data, 0, app->shm_size);
    cairo_surface_t *surf = cairo_image_surface_create_for_data(
        (unsigned char *)app->shm_data,
        CAIRO_FORMAT_ARGB32,
        OSD_WIDTH,
        OSD_HEIGHT,
        OSD_WIDTH * 4
    );
    cairo_t *cr = cairo_create(surf);

    /* Subtle slide-up offset during fade-in */
    double y_off = (1.0 - opacity) * 5.0;
    double card_x = 10.0;
    double card_y = 8.0 + y_off;
    double card_w = OSD_WIDTH - 20.0;
    double card_h = OSD_HEIGHT - 18.0;

    /* Outer soft ambient shadow */
    rounded_rect(cr, card_x - 2, card_y - 1, card_w + 4, card_h + 4, 20.0);
    cairo_set_source_rgba(cr, 0.0, 0.0, 0.0, 0.34 * opacity);
    cairo_fill(cr);

    /* Deep obsidian glass body */
    rounded_rect(cr, card_x, card_y, card_w, card_h, 18.0);
    cairo_set_source_rgba(cr, 0.055, 0.063, 0.086, 0.94 * opacity);
    cairo_fill_preserve(cr);

    /* Subtle top-left accent radial glow inside card */
    cairo_pattern_t *glow = cairo_pattern_create_radial(
        card_x + 36.0, card_y + card_h / 2.0, 4.0,
        card_x + 36.0, card_y + card_h / 2.0, 110.0
    );
    cairo_pattern_add_color_stop_rgba(glow, 0.0, app->accent_r, app->accent_g, app->accent_b, 0.16 * opacity);
    cairo_pattern_add_color_stop_rgba(glow, 1.0, app->accent_r, app->accent_g, app->accent_b, 0.0);
    cairo_set_source(cr, glow);
    cairo_fill_preserve(cr);
    cairo_pattern_destroy(glow);

    /* Hairline glass border */
    cairo_set_line_width(cr, 1.1);
    cairo_set_source_rgba(cr, 1.0, 1.0, 1.0, 0.12 * opacity);
    cairo_stroke(cr);

    /* Left icon squircle badge */
    double badge_x = card_x + 14.0;
    double badge_y = card_y + (card_h - 44.0) / 2.0;
    rounded_rect(cr, badge_x, badge_y, 44.0, 44.0, 13.0);
    cairo_set_source_rgba(cr, app->accent_r, app->accent_g, app->accent_b, 0.15 * opacity);
    cairo_fill_preserve(cr);
    cairo_set_line_width(cr, 1.0);
    cairo_set_source_rgba(cr, app->accent_r, app->accent_g, app->accent_b, 0.36 * opacity);
    cairo_stroke(cr);

    draw_vector_icon(
        cr, app->icon,
        badge_x + 22.0, badge_y + 22.0,
        app->accent_r, app->accent_g, app->accent_b, opacity
    );

    /* Typography */
    PangoLayout *layout = pango_cairo_create_layout(cr);
    double text_x = badge_x + 58.0;

    /* Category eyebrow */
    PangoFontDescription *sub_font = pango_font_description_from_string("Sans SemiBold 8.5");
    pango_layout_set_font_description(layout, sub_font);
    pango_layout_set_text(layout, app->title, -1);
    cairo_set_source_rgba(cr, 0.62, 0.66, 0.74, 0.90 * opacity);
    cairo_move_to(cr, text_x, card_y + 15.0);
    pango_cairo_show_layout(cr, layout);
    pango_font_description_free(sub_font);

    /* Main state label */
    PangoFontDescription *main_font = pango_font_description_from_string("Sans Bold 13");
    pango_layout_set_font_description(layout, main_font);
    pango_layout_set_text(layout, app->subtitle, -1);
    cairo_set_source_rgba(cr, 0.96, 0.97, 0.99, 0.98 * opacity);
    cairo_move_to(cr, text_x, card_y + 32.0);
    pango_cairo_show_layout(cr, layout);
    pango_font_description_free(main_font);
    g_object_unref(layout);

    /* Right indicator: either 3-segment brightness bar or sleek accent pill */
    if (app->level >= 0) {
        int active_segs = (app->level <= 0) ? 0 : (app->level <= 35 ? 1 : (app->level <= 70 ? 2 : 3));
        double seg_w = 14.0;
        double seg_h = 6.0;
        double gap = 4.0;
        double start_x = card_x + card_w - 18.0 - (3 * seg_w + 2 * gap);
        double seg_y = card_y + (card_h - seg_h) / 2.0;
        for (int i = 0; i < 3; i++) {
            rounded_rect(cr, start_x + i * (seg_w + gap), seg_y, seg_w, seg_h, 3.0);
            if (i < active_segs) {
                cairo_set_source_rgba(cr, app->accent_r, app->accent_g, app->accent_b, 0.95 * opacity);
            } else {
                cairo_set_source_rgba(cr, 1.0, 1.0, 1.0, 0.14 * opacity);
            }
            cairo_fill(cr);
        }
    } else {
        double dot_x = card_x + card_w - 22.0;
        double dot_y = card_y + card_h / 2.0;
        cairo_arc(cr, dot_x, dot_y, 4.5, 0, 2 * M_PI);
        cairo_set_source_rgba(cr, app->accent_r, app->accent_g, app->accent_b, 0.92 * opacity);
        cairo_fill(cr);
    }

    cairo_destroy(cr);
    cairo_surface_destroy(surf);

    wl_surface_attach(app->surface, app->buffer, 0, 0);
    wl_surface_damage_buffer(app->surface, 0, 0, OSD_WIDTH, OSD_HEIGHT);
    wl_surface_commit(app->surface);
    app->mapped = true;
}

static bool init_shm_buffer(OsdApp *app) {
    int stride = OSD_WIDTH * 4;
    app->shm_size = (size_t)(stride * OSD_HEIGHT);
    int fd = memfd_create("vane-osd-shm", MFD_CLOEXEC);
    if (fd < 0) {
        return false;
    }
    if (ftruncate(fd, (off_t)app->shm_size) < 0) {
        close(fd);
        return false;
    }
    app->shm_data = mmap(NULL, app->shm_size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (app->shm_data == MAP_FAILED) {
        app->shm_data = NULL;
        close(fd);
        return false;
    }
    struct wl_shm_pool *pool = wl_shm_create_pool(app->shm, fd, (int32_t)app->shm_size);
    app->buffer = wl_shm_pool_create_buffer(
        pool, 0, OSD_WIDTH, OSD_HEIGHT, stride, WL_SHM_FORMAT_ARGB8888
    );
    wl_shm_pool_destroy(pool);
    close(fd);
    return app->buffer != NULL;
}

static void destroy_surface(OsdApp *app) {
    if (app->layer_surface) {
        zwlr_layer_surface_v1_destroy(app->layer_surface);
        app->layer_surface = NULL;
    }
    if (app->surface) {
        wl_surface_destroy(app->surface);
        app->surface = NULL;
    }
    app->configured = false;
    app->mapped = false;
}

static void layer_surface_configure(void *data, struct zwlr_layer_surface_v1 *surface,
                                    uint32_t serial, uint32_t width, uint32_t height) {
    (void)width;
    (void)height;
    OsdApp *app = (OsdApp *)data;
    zwlr_layer_surface_v1_ack_configure(surface, serial);
    app->configured = true;
    if (app->active) {
        render_osd_frame(app, 1.0);
    }
}

static void layer_surface_closed(void *data, struct zwlr_layer_surface_v1 *surface) {
    (void)surface;
    OsdApp *app = (OsdApp *)data;
    destroy_surface(app);
}

static const struct zwlr_layer_surface_v1_listener layer_surface_listener = {
    .configure = layer_surface_configure,
    .closed = layer_surface_closed,
};

static void ensure_layer_surface(OsdApp *app) {
    if (app->surface && app->layer_surface) {
        return;
    }
    app->surface = wl_compositor_create_surface(app->compositor);

    /* Empty input region so mouse clicks pass right through the OSD */
    struct wl_region *empty_region = wl_compositor_create_region(app->compositor);
    wl_surface_set_input_region(app->surface, empty_region);
    wl_region_destroy(empty_region);

    app->layer_surface = zwlr_layer_shell_v1_get_layer_surface(
        app->layer_shell,
        app->surface,
        NULL,
        ZWLR_LAYER_SHELL_V1_LAYER_OVERLAY,
        "vane-osd"
    );
    zwlr_layer_surface_v1_set_size(app->layer_surface, OSD_WIDTH, OSD_HEIGHT);
    zwlr_layer_surface_v1_set_anchor(app->layer_surface, ZWLR_LAYER_SURFACE_V1_ANCHOR_BOTTOM);
    zwlr_layer_surface_v1_set_margin(app->layer_surface, 0, 0, 64, 0);
    zwlr_layer_surface_v1_set_exclusive_zone(app->layer_surface, -1);
    zwlr_layer_surface_v1_set_keyboard_interactivity(
        app->layer_surface, ZWLR_LAYER_SURFACE_V1_KEYBOARD_INTERACTIVITY_NONE
    );
    zwlr_layer_surface_v1_add_listener(app->layer_surface, &layer_surface_listener, app);
    wl_surface_commit(app->surface);
    wl_display_roundtrip(app->display);
}

static void handle_command_line(OsdApp *app, char *line) {
    size_t len = strlen(line);
    while (len > 0 && (line[len - 1] == '\n' || line[len - 1] == '\r')) {
        line[--len] = '\0';
    }
    if (strcmp(line, "QUIT") == 0) {
        exit(0);
    }
    if (strncmp(line, "SHOW|", 5) != 0) {
        return;
    }

    char *saveptr = NULL;
    (void)strtok_r(line, "|", &saveptr); /* SHOW */
    char *icon = strtok_r(NULL, "|", &saveptr);
    char *hex = strtok_r(NULL, "|", &saveptr);
    char *title = strtok_r(NULL, "|", &saveptr);
    char *subtitle = strtok_r(NULL, "|", &saveptr);
    char *lvl_str = strtok_r(NULL, "|", &saveptr);

    if (!icon || !hex || !title || !subtitle) {
        return;
    }

    snprintf(app->icon, sizeof(app->icon), "%s", icon);
    parse_hex_color(hex, &app->accent_r, &app->accent_g, &app->accent_b);
    snprintf(app->title, sizeof(app->title), "%s", title);
    snprintf(app->subtitle, sizeof(app->subtitle), "%s", subtitle);
    app->level = lvl_str ? atoi(lvl_str) : -1;

    /* If already visible, skip fade-in so rapid hotkey presses feel crisp */
    double cur = now_ms();
    if (app->active) {
        app->trigger_time_ms = cur - FADE_IN_MS;
    } else {
        app->trigger_time_ms = cur;
        app->active = true;
    }

    ensure_layer_surface(app);
    if (app->configured) {
        double elapsed = cur - app->trigger_time_ms;
        double alpha = (elapsed < FADE_IN_MS) ? (elapsed / FADE_IN_MS) : 1.0;
        if (alpha < 0.15) alpha = 0.15;
        render_osd_frame(app, alpha);
        wl_display_flush(app->display);
    }
}

static void registry_global(void *data, struct wl_registry *registry,
                            uint32_t name, const char *interface, uint32_t version) {
    OsdApp *app = (OsdApp *)data;
    if (strcmp(interface, wl_compositor_interface.name) == 0) {
        uint32_t v = version < 4 ? version : 4;
        app->compositor = wl_registry_bind(registry, name, &wl_compositor_interface, v);
    } else if (strcmp(interface, wl_shm_interface.name) == 0) {
        app->shm = wl_registry_bind(registry, name, &wl_shm_interface, 1);
    } else if (strcmp(interface, zwlr_layer_shell_v1_interface.name) == 0) {
        uint32_t v = version < 4 ? version : 4;
        app->layer_shell = wl_registry_bind(registry, name, &zwlr_layer_shell_v1_interface, v);
    }
}

static void registry_global_remove(void *data, struct wl_registry *registry, uint32_t name) {
    (void)data;
    (void)registry;
    (void)name;
}

static const struct wl_registry_listener registry_listener = {
    .global = registry_global,
    .global_remove = registry_global_remove,
};

int main(void) {
    OsdApp app;
    memset(&app, 0, sizeof(app));
    app.level = -1;

    app.display = wl_display_connect(NULL);
    if (!app.display) {
        fprintf(stderr, "vane-osd: unable to connect to Wayland display\n");
        return 1;
    }

    app.registry = wl_display_get_registry(app.display);
    wl_registry_add_listener(app.registry, &registry_listener, &app);
    wl_display_roundtrip(app.display);

    if (!app.compositor || !app.shm || !app.layer_shell) {
        fprintf(stderr, "vane-osd: compositor lacks zwlr_layer_shell_v1\n");
        return 1;
    }

    if (!init_shm_buffer(&app)) {
        fprintf(stderr, "vane-osd: failed to allocate wl_shm buffer\n");
        return 1;
    }

    int flags = fcntl(STDIN_FILENO, F_GETFL, 0);
    fcntl(STDIN_FILENO, F_SETFL, flags | O_NONBLOCK);

    char inbuf[2048];
    size_t inlen = 0;
    int wl_fd = wl_display_get_fd(app.display);

    while (true) {
        while (wl_display_prepare_read(app.display) != 0) {
            wl_display_dispatch_pending(app.display);
        }
        wl_display_flush(app.display);

        int timeout_ms = -1;
        if (app.active) {
            double elapsed = now_ms() - app.trigger_time_ms;
            if (elapsed < FADE_IN_MS) {
                timeout_ms = 16;
            } else if (elapsed < FADE_IN_MS + HOLD_MS) {
                timeout_ms = (int)((FADE_IN_MS + HOLD_MS - elapsed) + 1.0);
            } else if (elapsed < TOTAL_MS) {
                timeout_ms = 16;
            } else {
                timeout_ms = 0;
            }
        }

        struct pollfd fds[2] = {
            { .fd = wl_fd, .events = POLLIN },
            { .fd = STDIN_FILENO, .events = POLLIN },
        };

        int ret = poll(fds, 2, timeout_ms);
        if (ret > 0 && (fds[0].revents & POLLIN)) {
            wl_display_read_events(app.display);
            wl_display_dispatch_pending(app.display);
        } else {
            wl_display_cancel_read(app.display);
        }

        if (ret > 0 && (fds[1].revents & (POLLIN | POLLHUP))) {
            ssize_t n = read(STDIN_FILENO, inbuf + inlen, sizeof(inbuf) - 1 - inlen);
            if (n <= 0) {
                break; /* Parent process closed stdin */
            }
            inlen += (size_t)n;
            inbuf[inlen] = '\0';
            char *newline;
            while ((newline = strchr(inbuf, '\n')) != NULL) {
                *newline = '\0';
                handle_command_line(&app, inbuf);
                size_t consumed = (size_t)(newline - inbuf) + 1;
                memmove(inbuf, newline + 1, inlen - consumed + 1);
                inlen -= consumed;
            }
        }

        if (app.active) {
            double elapsed = now_ms() - app.trigger_time_ms;
            if (elapsed >= TOTAL_MS) {
                app.active = false;
                destroy_surface(&app);
                wl_display_flush(app.display);
            } else if (elapsed < FADE_IN_MS) {
                double alpha = elapsed / FADE_IN_MS;
                render_osd_frame(&app, alpha);
                wl_display_flush(app.display);
            } else if (elapsed >= FADE_IN_MS + HOLD_MS) {
                double t = (elapsed - (FADE_IN_MS + HOLD_MS)) / FADE_OUT_MS;
                double alpha = 1.0 - (t * t);
                if (alpha < 0.0) alpha = 0.0;
                render_osd_frame(&app, alpha);
                wl_display_flush(app.display);
            }
        }
    }

    destroy_surface(&app);
    if (app.buffer) wl_buffer_destroy(app.buffer);
    if (app.shm_data) munmap(app.shm_data, app.shm_size);
    wl_display_disconnect(app.display);
    return 0;
}
