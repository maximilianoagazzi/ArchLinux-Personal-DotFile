/*
 * waybar-user-panel
 *
 * One-shot GTK3 layer-shell panel for the Arch button in Waybar.
 *
 * The process is started by the Waybar image module and lives only while the
 * panel is open.  It reads Dunst's history once on open, displays it, and exits
 * after the close animation.  There is no daemon, polling, or idle timer.
 *
 * Build:
 *   cc -O2 -Wall -Wextra -o ~/.local/bin/waybar-user-panel \
 *      ~/.config/waybar/user-panel/user-panel.c \
 *      $(pkg-config --cflags --libs gtk+-3.0 gtk-layer-shell-0 json-glib-1.0)
 *
 * Test build (does not launch Settings/Task Manager):
 *   cc -O2 -Wall -Wextra -DUSER_PANEL_TEST \
 *      -o /tmp/waybar-user-panel-test \
 *      ~/.config/waybar/user-panel/user-panel.c \
 *      $(pkg-config --cflags --libs gtk+-3.0 gtk-layer-shell-0 json-glib-1.0)
 *   WAYBAR_USER_PANEL_TEST_LOG=/tmp/user-panel-actions.log \
 *      /tmp/waybar-user-panel-test --self-test
 */

#define _GNU_SOURCE

#include <gtk/gtk.h>
#include <gtk-layer-shell.h>
#include <json-glib/json-glib.h>

#include <cairo.h>
#include <errno.h>
#include <fcntl.h>
#include <glib-unix.h>
#include <math.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <unistd.h>

#define PANEL_NAMESPACE "waybar-user-panel"
#define PANEL_POSITION_CONFIG "/home/maxi/.config/waybar/popup-position.conf"
#define PANEL_WIDTH 336
#define AVATAR_SIZE 64
#define NOTIFICATION_LIST_MAX_HEIGHT 250
#define OPEN_ANIM_MS 180
#define CLOSE_ANIM_MS 150
#define CLOSE_FINISH_SLACK_MS 40
#define AUTO_CLOSE_DELAY_MS 1500
#define CURSOR_POLL_MS 125
#define ARCH_GEOMETRY_REFRESH_MS 500

#define COLOR_SURFACE0 "#313244"
#define COLOR_SURFACE1 "#45475a"
#define COLOR_TEXT "#cdd6f4"
#define COLOR_SUBTEXT "#a6adc8"
#define COLOR_LAVENDER "#b4befe"
#define COLOR_SAPPHIRE "#74c7ec"
#define COLOR_BLUE "#89b4fa"
#define COLOR_GREEN "#a6e3a1"
#define COLOR_PEACH "#fab387"

typedef struct {
    gint id;
    gchar *appname;
    gchar *summary;
    gchar *body;
} Notification;

typedef struct {
    gint id;
    GtkWidget *card;
} NotificationWidget;

static GtkWidget *window;
static GtkWidget *revealer;
static GtkWidget *panel_border;
static GtkWidget *panel_surface;
static GtkWidget *notifications_page;
static GtkWidget *calendar_page;
static GtkWidget *notifications_stack;
static GtkWidget *notifications_scroller;
static GtkWidget *notifications_list;
static GtkWidget *notifications_empty;
static GtkWidget *notifications_title;
static GtkWidget *clear_all_button;
static GtkWidget *action_buttons[3];
static GtkWidget *calendar_month_label;
static GtkWidget *calendar_day_labels[42];
static GtkWidget *profile_area;
static GdkPixbuf *avatar_pixbuf;

static GDateTime *calendar_view;
static gboolean calendar_active;
static gboolean closing;
static gboolean outside_gesture_consumed;
static int screen_width = 1280;
static int screen_height = 720;
static int monitor_origin_x;
static int monitor_origin_y;
static GdkMonitor *panel_monitor;
static int popup_left;
static int popup_top;
static int popup_yoffset;
static int waybar_height;
static gboolean popup_at_bottom;
static int panel_x;
static int panel_y;
static int panel_w = PANEL_WIDTH;
static int panel_h;
static int lock_fd = -1;
static gboolean debug_enabled;
static guint cursor_poll_source;
static gint64 cursor_outside_since_us;
static gint64 last_arch_geometry_us;
static GdkRectangle arch_button_geometry;
static gboolean arch_button_geometry_valid;
static gboolean arch_geometry_refresh_in_flight;

#ifdef USER_PANEL_TEST
static const char *test_log_path;
#endif

#define DEBUG_LOG(...) do { \
    if (debug_enabled) { \
        fprintf(stderr, "user-panel: " __VA_ARGS__); \
        fputc('\n', stderr); \
        fflush(stderr); \
    } \
} while (0)

static const char *month_names[] = {
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December"
};

static const char *weekday_names[] = {
    "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"
};

static void update_notifications_visibility(void);
static gboolean in_panel(double x, double y);

#ifdef USER_PANEL_TEST
static void log_test_command(const char *label, char *const argv[]) {
    FILE *file = fopen(test_log_path, "a");
    if (!file) {
        return;
    }
    fprintf(file, "%s:", label);
    for (int i = 0; argv[i]; i++) {
        fprintf(file, " %s", argv[i]);
    }
    fputc('\n', file);
    fclose(file);
}
#endif

static gboolean spawn_argv(const char *label, char *const argv[]) {
#ifdef USER_PANEL_TEST
    if (test_log_path && *test_log_path) {
        log_test_command(label, argv);
        return TRUE;
    }
#endif
    GError *error = NULL;
    gboolean ok = g_spawn_async(NULL, (gchar **)argv, NULL,
                                G_SPAWN_SEARCH_PATH, NULL, NULL, NULL, &error);
    if (!ok) {
        g_warning("could not run %s: %s", label, error->message);
        g_error_free(error);
    }
    return ok;
}

static gboolean run_sync(char *const argv[], gchar **stdout_text) {
    GError *error = NULL;
    gint status = 0;
    gchar *stderr_text = NULL;
    gboolean ok = g_spawn_sync(NULL, (gchar **)argv, NULL,
                               G_SPAWN_SEARCH_PATH,
                               NULL, NULL, stdout_text, &stderr_text,
                               &status, &error);
    if (!ok) {
        DEBUG_LOG("command failed (%s): %s", argv[0], error->message);
        g_error_free(error);
    } else if (!g_spawn_check_wait_status(status, NULL)) {
        DEBUG_LOG("command returned status %d: %s", status, argv[0]);
        ok = FALSE;
    }
    g_free(stderr_text);
    return ok;
}

static gboolean finish_close_callback(gpointer data) {
    (void)data;
    gtk_main_quit();
    return G_SOURCE_REMOVE;
}

static void close_panel(void) {
    DEBUG_LOG("close_panel called (closing=%d)", closing);
    if (closing) {
        return;
    }
    closing = TRUE;
    if (cursor_poll_source) {
        g_source_remove(cursor_poll_source);
        cursor_poll_source = 0;
    }
    gtk_revealer_set_transition_duration(GTK_REVEALER(revealer), CLOSE_ANIM_MS);
    gtk_revealer_set_reveal_child(GTK_REVEALER(revealer), FALSE);
    g_timeout_add(CLOSE_ANIM_MS + CLOSE_FINISH_SLACK_MS,
                  finish_close_callback, NULL);
}

static gchar *classify_click(double x, double y) {
    char x_text[32];
    char y_text[32];
    char *argv[] = {
        "/home/maxi/.local/bin/waybar-button-hit",
        "--at", x_text, y_text, NULL
    };
    gchar *output = NULL;

    g_snprintf(x_text, sizeof(x_text), "%.0f", x);
    g_snprintf(y_text, sizeof(y_text), "%.0f", y);
    if (!run_sync(argv, &output)) {
        g_free(output);
        return NULL;
    }
    g_strstrip(output);
    return output;
}

static void spawn_wofi_after_close(void);

typedef struct {
    double x;
    double y;
} OutsideClick;

static gboolean finish_outside_click_classification(gpointer data) {
    gchar *target = data;
    if (g_strcmp0(target, "apps") == 0) {
        spawn_wofi_after_close();
    }
    g_free(target);
    return G_SOURCE_REMOVE;
}

static gpointer classify_outside_click_thread(gpointer data) {
    OutsideClick *click = data;
    gchar *target = classify_click(click->x, click->y);
    g_free(click);
    g_main_context_invoke(NULL, finish_outside_click_classification, target);
    return NULL;
}

static void classify_outside_click_async(double x, double y) {
    OutsideClick *click = g_new(OutsideClick, 1);
    click->x = x;
    click->y = y;
    GThread *thread = g_thread_new("outside-click-hit-test",
                                   classify_outside_click_thread, click);
    g_thread_unref(thread);
}

static void spawn_wofi_after_close(void) {
    char *argv[] = {
        "/bin/sh", "-c",
        "sleep 0.22; exec /home/maxi/.local/bin/wofi-apps-toggle",
        NULL
    };
    spawn_argv("apps-after-panel", argv);
}

static void refresh_panel_geometry(void) {
    int minimum_width = 0;
    int natural_width = 0;
    int minimum_height = 0;
    int natural_height = 0;

    gtk_widget_get_preferred_width(panel_border, &minimum_width, &natural_width);
    gtk_widget_get_preferred_height(panel_border, &minimum_height, &natural_height);
    panel_w = MIN(MAX(PANEL_WIDTH, natural_width), MAX(1, screen_width));
    panel_h = MIN(MAX(1, natural_height), MAX(1, screen_height));

    panel_x = popup_left;
    panel_y = popup_at_bottom
        ? screen_height - waybar_height - popup_yoffset - panel_h
        : popup_top + popup_yoffset;
    if (panel_x + panel_w > screen_width) {
        panel_x = MAX(0, screen_width - panel_w);
    }
    panel_y = CLAMP(panel_y, 0, MAX(0, screen_height - panel_h));

    gtk_widget_set_margin_start(revealer, panel_x);
    gtk_widget_set_margin_end(revealer, 0);
    gtk_widget_set_valign(revealer, popup_at_bottom ? GTK_ALIGN_END : GTK_ALIGN_START);
    gtk_widget_set_margin_top(revealer, popup_at_bottom ? 0 : panel_y);
    gtk_widget_set_margin_bottom(revealer,
        popup_at_bottom ? waybar_height + popup_yoffset : 0);
    gtk_widget_set_size_request(revealer, panel_w, -1);
    GtkAllocation border_allocation;
    GtkAllocation surface_allocation;
    gtk_widget_get_allocation(panel_border, &border_allocation);
    gtk_widget_get_allocation(panel_surface, &surface_allocation);
    DEBUG_LOG("panel geometry x=%d y=%d w=%d h=%d (preferred %dx%d)",
              panel_x, panel_y, panel_w, panel_h, natural_width, natural_height);
    DEBUG_LOG("border alloc x=%d y=%d w=%d h=%d; surface alloc x=%d y=%d w=%d h=%d",
              border_allocation.x, border_allocation.y,
              border_allocation.width, border_allocation.height,
              surface_allocation.x, surface_allocation.y,
              surface_allocation.width, surface_allocation.height);
}

static gboolean load_popup_position(void) {
    gchar *contents = NULL;
    char waybar_position[16] = "";
    char popup_location[16] = "";
    gboolean have_left = FALSE, have_top = FALSE, have_height = FALSE;
    gboolean have_yoffset = FALSE;
    if (!g_file_get_contents(PANEL_POSITION_CONFIG, &contents, NULL, NULL)) {
        return FALSE;
    }
    gchar **lines = g_strsplit(contents, "\n", -1);
    for (guint i = 0; lines[i]; i++) {
        int value;
        if (sscanf(lines[i], "POPUP_LEFT=%d", &value) == 1 && value >= 0) {
            popup_left = value;
            have_left = TRUE;
        } else if (sscanf(lines[i], "POPUP_TOP=%d", &value) == 1 && value >= 0) {
            popup_top = value;
            have_top = TRUE;
        } else if (sscanf(lines[i], "POPUP_YOFFSET=%d", &value) == 1) {
            popup_yoffset = value;
            have_yoffset = TRUE;
        } else if (sscanf(lines[i], "WAYBAR_HEIGHT=%d", &value) == 1 && value > 0) {
            waybar_height = value;
            have_height = TRUE;
        } else if (sscanf(lines[i], "WAYBAR_POSITION=%15s", waybar_position) == 1) {
            continue;
        } else if (sscanf(lines[i], "POPUP_LOCATION=%15s", popup_location) == 1) {
            continue;
        }
    }
    gboolean top = g_strcmp0(waybar_position, "top") == 0
        && g_strcmp0(popup_location, "top_left") == 0;
    popup_at_bottom = g_strcmp0(waybar_position, "bottom") == 0
        && g_strcmp0(popup_location, "bottom_left") == 0;
    g_strfreev(lines);
    g_free(contents);
    return have_left && have_top && have_height && have_yoffset
        && (top || popup_at_bottom);
}

static gboolean read_cursor_position(int *x, int *y) {
    char *argv[] = { "/usr/bin/hyprctl", "cursorpos", NULL };
    gchar *output = NULL;
    if (!run_sync(argv, &output) || !output) {
        g_free(output);
        return FALSE;
    }
    gboolean ok = sscanf(output, "%d, %d", x, y) == 2;
    g_free(output);
    return ok;
}

typedef struct {
    GdkRectangle geometry;
    gboolean valid;
} ArchGeometryResult;

static gboolean apply_arch_button_geometry(gpointer data) {
    ArchGeometryResult *result = data;
    if (result->valid) {
        arch_button_geometry = result->geometry;
        arch_button_geometry_valid = TRUE;
    }
    arch_geometry_refresh_in_flight = FALSE;
    g_free(result);
    return G_SOURCE_REMOVE;
}

static gpointer query_arch_button_geometry(gpointer data) {
    (void)data;
    ArchGeometryResult *result = g_new0(ArchGeometryResult, 1);
    char *argv[] = {
        "/home/maxi/.local/bin/waybar-button-hit", "--json", NULL
    };
    gchar *output = NULL;
    if (!run_sync(argv, &output) || !output) {
        g_free(output);
        g_main_context_invoke(NULL, apply_arch_button_geometry, result);
        return NULL;
    }
    JsonParser *parser = json_parser_new();
    GError *error = NULL;
    if (!json_parser_load_from_data(parser, output, -1, &error)) {
        g_clear_error(&error);
    } else {
        JsonObject *root = json_node_get_object(json_parser_get_root(parser));
        JsonNode *node = json_object_get_member(root, "arch");
        if (node && JSON_NODE_HOLDS_ARRAY(node)) {
            JsonArray *array = json_node_get_array(node);
            if (json_array_get_length(array) == 4) {
                result->geometry.x = json_array_get_int_element(array, 0);
                result->geometry.y = json_array_get_int_element(array, 1);
                result->geometry.width = json_array_get_int_element(array, 2);
                result->geometry.height = json_array_get_int_element(array, 3);
                result->valid = result->geometry.width > 0
                    && result->geometry.height > 0;
            }
        }
    }
    g_object_unref(parser);
    g_free(output);
    g_main_context_invoke(NULL, apply_arch_button_geometry, result);
    return NULL;
}

static void refresh_arch_button_geometry(gint64 now_us) {
    if (arch_geometry_refresh_in_flight
        || (last_arch_geometry_us
            && now_us - last_arch_geometry_us
                   < (gint64)ARCH_GEOMETRY_REFRESH_MS * 1000)) {
        return;
    }
    last_arch_geometry_us = now_us;
    arch_geometry_refresh_in_flight = TRUE;
    GThread *thread = g_thread_new("arch-button-geometry",
                                   query_arch_button_geometry, NULL);
    g_thread_unref(thread);
}

static gboolean point_in_arch_button(int x, int y) {
    return arch_button_geometry_valid
        && x >= arch_button_geometry.x
        && x < arch_button_geometry.x + arch_button_geometry.width
        && y >= arch_button_geometry.y
        && y < arch_button_geometry.y + arch_button_geometry.height;
}

static gboolean auto_close_delay_elapsed(gboolean over_panel,
                                         gboolean over_arch,
                                         gint64 now_us) {
    if (over_panel || over_arch) {
        cursor_outside_since_us = 0;
        return FALSE;
    }
    if (!cursor_outside_since_us) {
        cursor_outside_since_us = now_us;
    }
    return now_us - cursor_outside_since_us
        >= (gint64)AUTO_CLOSE_DELAY_MS * 1000;
}

static gboolean poll_cursor_for_auto_close(gpointer data) {
    (void)data;
    if (closing || !gtk_widget_get_visible(window)) {
        cursor_poll_source = 0;
        return G_SOURCE_REMOVE;
    }

    refresh_panel_geometry();
    int x, y;
    if (!read_cursor_position(&x, &y)) {
        cursor_outside_since_us = 0;
        return G_SOURCE_CONTINUE;
    }

    gboolean over_panel = in_panel(x - monitor_origin_x, y - monitor_origin_y);
    if (over_panel) {
        cursor_outside_since_us = 0;
        cursor_poll_source = 0;
        return G_SOURCE_REMOVE;
    }

    gint64 now_us = g_get_monotonic_time();
    refresh_arch_button_geometry(now_us);
    gboolean over_arch = point_in_arch_button(x, y);
    if (over_arch) {
        auto_close_delay_elapsed(FALSE, TRUE, now_us);
        cursor_poll_source = 0;
        return G_SOURCE_REMOVE;
    }
    if (auto_close_delay_elapsed(FALSE, FALSE, now_us)) {
        DEBUG_LOG("auto-close after cursor stayed outside for %d ms",
                  AUTO_CLOSE_DELAY_MS);
        close_panel();
        cursor_poll_source = 0;
        return G_SOURCE_REMOVE;
    }
    return G_SOURCE_CONTINUE;
}

static gboolean on_window_motion(GtkWidget *widget, GdkEventMotion *event,
                                 gpointer data) {
    (void)widget;
    (void)data;
    if (closing) {
        return FALSE;
    }
    if (in_panel(event->x, event->y)) {
        cursor_outside_since_us = 0;
        if (cursor_poll_source) {
            g_source_remove(cursor_poll_source);
            cursor_poll_source = 0;
        }
        return FALSE;
    }
    refresh_arch_button_geometry(g_get_monotonic_time());
    if (point_in_arch_button((int)event->x + monitor_origin_x,
                             (int)event->y + monitor_origin_y)) {
        cursor_outside_since_us = 0;
        if (cursor_poll_source) {
            g_source_remove(cursor_poll_source);
            cursor_poll_source = 0;
        }
    } else if (!cursor_poll_source) {
        cursor_poll_source = g_timeout_add(CURSOR_POLL_MS,
                                          poll_cursor_for_auto_close, NULL);
    }
    return FALSE;
}

static gboolean on_window_map(GtkWidget *widget, gpointer data) {
    (void)widget;
    (void)data;
    refresh_panel_geometry();
    gtk_revealer_set_transition_duration(GTK_REVEALER(revealer), OPEN_ANIM_MS);
    gtk_revealer_set_reveal_child(GTK_REVEALER(revealer), TRUE);
    cursor_outside_since_us = 0;
    last_arch_geometry_us = 0;
    if (!cursor_poll_source) {
        cursor_poll_source = g_timeout_add(CURSOR_POLL_MS,
                                          poll_cursor_for_auto_close, NULL);
    }
    return FALSE;
}

static gboolean in_panel(double x, double y) {
    int allocated_height = gtk_widget_get_allocated_height(panel_border);
    int height = MAX(panel_h, allocated_height);
    return x >= panel_x && x < panel_x + panel_w
        && y >= panel_y && y < panel_y + height;
}

/*
 * A button-release event propagated up from a child keeps coordinates relative
 * to that child.  Comparing those coordinates with the panel rectangle made
 * clicks on the Calendar button look like outside clicks.  Prefer GTK's event
 * widget: anything below the panel surface is inside, regardless of which
 * child owns the event window.  Synthetic events (self-test) have no widget,
 * so keep the coordinate fallback.
 */
static gboolean event_hits_panel(GdkEventButton *event) {
    GtkWidget *event_widget = gtk_get_event_widget((GdkEvent *)event);
    gboolean inside;

    if (event_widget) {
        inside = event_widget == panel_surface
            || gtk_widget_is_ancestor(event_widget, panel_surface);
    } else {
        inside = in_panel(event->x, event->y);
    }

    DEBUG_LOG("button event widget=%s name=%s coords=%.1f,%.1f inside=%d",
              event_widget ? G_OBJECT_TYPE_NAME(event_widget) : "(none)",
              event_widget ? gtk_widget_get_name(event_widget) : "",
              event->x, event->y, inside);
    return inside;
}

static gboolean on_window_button_press(GtkWidget *widget, GdkEventButton *event,
                                       gpointer data) {
    (void)widget;
    (void)data;
    if (closing) {
        return TRUE;
    }
    if (!event_hits_panel(event)) {
        outside_gesture_consumed = TRUE;
        /* Begin closing before doing any AT-SPI/Wayland hit testing. */
        close_panel();
        /* AT-SPI reports global screen coordinates. */
        classify_outside_click_async(event->x + monitor_origin_x,
                                     event->y + monitor_origin_y);
        return TRUE;
    }
    return FALSE;
}

static gboolean on_window_button_release(GtkWidget *widget, GdkEventButton *event,
                                         gpointer data) {
    (void)widget;
    (void)data;
    gboolean inside = event_hits_panel(event);
    if (outside_gesture_consumed) {
        outside_gesture_consumed = FALSE;
        return TRUE;
    }
    if (closing) {
        return TRUE;
    }
    if (!inside) {
        close_panel();
        return TRUE;
    }
    return FALSE;
}

static gboolean on_window_key_press(GtkWidget *widget, GdkEventKey *event,
                                    gpointer data) {
    (void)widget;
    (void)data;
    if (event->keyval == GDK_KEY_Escape) {
        close_panel();
        return TRUE;
    }
    return FALSE;
}

static gboolean on_quit_signal(gpointer data) {
    (void)data;
    if (window) {
        close_panel();
    } else {
        gtk_main_quit();
    }
    return G_SOURCE_REMOVE;
}

static void avatar_ring_color(GtkWidget *widget, GdkRGBA *ring) {
    /* Fallback actual: lavanda #b4befe con alpha 0.55. */
    ring->red = 0.706;
    ring->green = 0.745;
    ring->blue = 0.996;
    ring->alpha = 0.55;

    GtkStyleContext *context = gtk_widget_get_style_context(widget);
    GValue value = G_VALUE_INIT;
    gtk_style_context_get_property(context, "border-color",
                                   GTK_STATE_FLAG_NORMAL, &value);
    if (G_VALUE_HOLDS(&value, GDK_TYPE_RGBA)) {
        const GdkRGBA *css = g_value_get_boxed(&value);
        /*
         * Sin regla CSS, GTK devuelve blanco opaco. La regla de
         * #user-panel-avatar solo aporta el RGB; el aro conserva su alpha 0.55.
         */
        if (css && css->alpha > 0.0 &&
            !(css->red == 1.0 && css->green == 1.0 &&
              css->blue == 1.0 && css->alpha == 1.0)) {
            ring->red = css->red;
            ring->green = css->green;
            ring->blue = css->blue;
        }
    }
    g_value_unset(&value);
}

static void draw_avatar(GtkWidget *widget, cairo_t *cr, gpointer data) {
    (void)data;
    GtkAllocation allocation;
    gtk_widget_get_allocation(widget, &allocation);

    double side = MIN(allocation.width, allocation.height);
    double cx = allocation.width / 2.0;
    double cy = allocation.height / 2.0;
    double radius = side / 2.0 - 1.0;
    if (radius <= 1.0) {
        return;
    }

    cairo_save(cr);
    cairo_arc(cr, cx, cy, radius, 0, 2 * M_PI);
    cairo_clip(cr);

    if (avatar_pixbuf) {
        int target = (int)(radius * 2.0);
        int pw = gdk_pixbuf_get_width(avatar_pixbuf);
        int ph = gdk_pixbuf_get_height(avatar_pixbuf);
        double scale = MAX((double)target / MAX(1, pw),
                           (double)target / MAX(1, ph));
        int dw = MAX(1, (int)(pw * scale + 0.5));
        int dh = MAX(1, (int)(ph * scale + 0.5));
        GdkPixbuf *scaled = gdk_pixbuf_scale_simple(avatar_pixbuf, dw, dh,
                                                    GDK_INTERP_BILINEAR);
        if (scaled) {
            gdk_cairo_set_source_pixbuf(cr, scaled, cx - dw / 2.0,
                                        cy - dh / 2.0);
            cairo_paint(cr);
            g_object_unref(scaled);
        }
    } else {
        cairo_pattern_t *pattern = cairo_pattern_create_linear(
            cx - radius, cy - radius, cx + radius, cy + radius);
        cairo_pattern_add_color_stop_rgb(pattern, 0.0, 0.153, 0.157, 0.212);
        cairo_pattern_add_color_stop_rgb(pattern, 1.0, 0.231, 0.239, 0.310);
        cairo_set_source(cr, pattern);
        cairo_paint(cr);
        cairo_pattern_destroy(pattern);

        cairo_set_source_rgb(cr, 0.651, 0.678, 0.784);
        cairo_arc(cr, cx, cy - side * 0.12, side * 0.19, 0, 2 * M_PI);
        cairo_fill(cr);

        cairo_set_source_rgb(cr, 0.651, 0.678, 0.784);
        cairo_arc(cr, cx, cy + side * 0.56, side * 0.34, M_PI, 2 * M_PI);
        cairo_fill(cr);
    }

    cairo_restore(cr);
    cairo_arc(cr, cx, cy, radius - 0.5, 0, 2 * M_PI);
    cairo_set_line_width(cr, 1.0);
    GdkRGBA ring;
    avatar_ring_color(widget, &ring);
    cairo_set_source_rgba(cr, ring.red, ring.green, ring.blue, ring.alpha);
    cairo_stroke(cr);
}

static GtkWidget *create_action_button(const char *name, const char *glyph,
                                       const char *tooltip,
                                       GCallback callback) {
    GtkWidget *button = gtk_button_new();
    GtkStyleContext *context = gtk_widget_get_style_context(button);
    gtk_widget_set_name(button, name);
    gtk_style_context_add_class(context, "panel-action");
    gtk_button_set_relief(GTK_BUTTON(button), GTK_RELIEF_NONE);
    gtk_widget_set_size_request(button, 42, 40);
    gtk_widget_set_halign(button, GTK_ALIGN_CENTER);
    gtk_widget_set_valign(button, GTK_ALIGN_CENTER);
    gtk_widget_set_tooltip_text(button, tooltip);

    GtkWidget *icon = gtk_label_new(glyph);
    gtk_style_context_add_class(gtk_widget_get_style_context(icon), "panel-icon");
    gtk_label_set_xalign(GTK_LABEL(icon), 0.5);
    gtk_label_set_yalign(GTK_LABEL(icon), 0.5);
    gtk_widget_set_halign(icon, GTK_ALIGN_CENTER);
    gtk_widget_set_valign(icon, GTK_ALIGN_CENTER);
    gtk_container_add(GTK_CONTAINER(button), icon);

    g_signal_connect(button, "clicked", callback, NULL);
    return button;
}

static void launch_and_close(const char *label, char *const argv[]) {
    spawn_argv(label, argv);
    close_panel();
}

static void on_settings_clicked(GtkButton *button, gpointer data) {
    (void)button;
    (void)data;
    DEBUG_LOG("settings clicked");
    char *argv[] = {
        "/home/maxi/.local/bin/theme-editor", NULL
    };
    launch_and_close("settings", argv);
}

static void on_task_manager_clicked(GtkButton *button, gpointer data) {
    (void)button;
    (void)data;
    DEBUG_LOG("task-manager clicked");
    char *argv[] = {
        "/usr/bin/foot", "-e", "/usr/bin/btop", NULL
    };
    launch_and_close("task-manager", argv);
}

static void set_calendar_visible(gboolean visible);

static void on_calendar_clicked(GtkButton *button, gpointer data) {
    (void)button;
    (void)data;
    DEBUG_LOG("calendar clicked (active=%d)", calendar_active);
    set_calendar_visible(!calendar_active);
}

static void update_notifications_visibility(void) {
    guint count = 0;
    GList *children = gtk_container_get_children(GTK_CONTAINER(notifications_list));
    for (GList *item = children; item; item = item->next) {
        if (gtk_widget_get_visible(GTK_WIDGET(item->data))) {
            count++;
        }
    }
    g_list_free(children);

    if (count == 0) {
        gtk_widget_hide(notifications_scroller);
        gtk_widget_show(notifications_empty);
        gtk_widget_set_sensitive(clear_all_button, FALSE);
        if (notifications_title) {
            gtk_label_set_text(GTK_LABEL(notifications_title), "Notifications");
        }
    } else {
        gtk_widget_hide(notifications_empty);
        gtk_widget_show(notifications_scroller);
        gtk_widget_set_sensitive(clear_all_button, TRUE);
        char *title = count == 1
            ? g_strdup("1 notification")
            : g_strdup_printf("%u notifications", count);
        gtk_label_set_text(GTK_LABEL(notifications_title), title);
        g_free(title);
    }

    if (window) {
        gtk_widget_queue_resize(window);
        refresh_panel_geometry();
    }
}

static void on_dismiss_notification(GtkButton *button, gpointer data) {
    (void)button;
    NotificationWidget *item = (NotificationWidget *)data;
    char id[32];
    snprintf(id, sizeof(id), "%d", item->id);
    char *argv[] = {
        "/usr/bin/dunstctl", "history-rm", id, NULL
    };
    spawn_argv("dismiss-notification", argv);

    GtkWidget *card = item->card;
    gtk_widget_destroy(card);
    update_notifications_visibility();
}

static void clear_notifications_list(void) {
    GList *children = gtk_container_get_children(GTK_CONTAINER(notifications_list));
    for (GList *item = children; item; item = item->next) {
        gtk_widget_destroy(GTK_WIDGET(item->data));
    }
    g_list_free(children);
}

static void on_clear_all_clicked(GtkButton *button, gpointer data) {
    (void)button;
    (void)data;
    char *argv[] = {
        "/usr/bin/dunstctl", "history-clear", NULL
    };
    spawn_argv("clear-all", argv);
    clear_notifications_list();
    update_notifications_visibility();
}

static GtkWidget *create_action_row(void) {
    GtkWidget *row = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 9);
    gtk_widget_set_name(row, "user-panel-actions");
    gtk_widget_set_halign(row, GTK_ALIGN_CENTER);
    gtk_widget_set_valign(row, GTK_ALIGN_CENTER);
    gtk_widget_set_margin_top(row, 13);
    gtk_widget_set_margin_bottom(row, 13);

    action_buttons[0] = create_action_button(
        "settings", "\xef\x80\x93", "Settings",
        G_CALLBACK(on_settings_clicked));
    action_buttons[1] = create_action_button(
        "task-manager", "\xef\x83\xae", "Task Manager",
        G_CALLBACK(on_task_manager_clicked));
    action_buttons[2] = create_action_button(
        "calendar", "\xef\x84\xb3", "Calendar",
        G_CALLBACK(on_calendar_clicked));

    for (int i = 0; i < 3; i++) {
        gtk_box_pack_start(GTK_BOX(row), action_buttons[i], FALSE, FALSE, 0);
    }
    return row;
}

static void free_notification_widget(gpointer data, GClosure *closure) {
    (void)closure;
    g_free(data);
}

static GtkWidget *create_notification_card(Notification *notification) {
    GtkWidget *card = gtk_box_new(GTK_ORIENTATION_VERTICAL, 2);
    gtk_widget_set_name(card, "notification-card");
    gtk_style_context_add_class(gtk_widget_get_style_context(card),
                                "notification-card");

    GtkWidget *top = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 6);
    GtkWidget *summary = gtk_label_new(
        notification->summary && *notification->summary
            ? notification->summary : "Notification");
    gtk_widget_set_name(summary, "notification-summary");
    gtk_label_set_xalign(GTK_LABEL(summary), 0.0);
    gtk_label_set_ellipsize(GTK_LABEL(summary), PANGO_ELLIPSIZE_END);
    gtk_label_set_max_width_chars(GTK_LABEL(summary), 31);
    gtk_widget_set_hexpand(summary, TRUE);

    GtkWidget *dismiss = gtk_button_new_with_label("\xc3\x97");
    gtk_widget_set_name(dismiss, "notification-dismiss");
    gtk_style_context_add_class(gtk_widget_get_style_context(dismiss),
                                "notification-dismiss");
    gtk_button_set_relief(GTK_BUTTON(dismiss), GTK_RELIEF_NONE);
    gtk_widget_set_size_request(dismiss, 20, 20);
    gtk_widget_set_valign(dismiss, GTK_ALIGN_START);
    gtk_widget_set_tooltip_text(dismiss, "Dismiss notification");

    NotificationWidget *item = g_new0(NotificationWidget, 1);
    item->id = notification->id;
    item->card = card;
    g_signal_connect_data(dismiss, "clicked", G_CALLBACK(on_dismiss_notification),
                          item, free_notification_widget, 0);

    gtk_box_pack_start(GTK_BOX(top), summary, TRUE, TRUE, 0);
    gtk_box_pack_end(GTK_BOX(top), dismiss, FALSE, FALSE, 0);
    gtk_box_pack_start(GTK_BOX(card), top, FALSE, FALSE, 0);

    if (notification->appname && *notification->appname) {
        GtkWidget *app = gtk_label_new(notification->appname);
        gtk_widget_set_name(app, "notification-app");
        gtk_label_set_xalign(GTK_LABEL(app), 0.0);
        gtk_label_set_ellipsize(GTK_LABEL(app), PANGO_ELLIPSIZE_END);
        gtk_label_set_max_width_chars(GTK_LABEL(app), 36);
        gtk_box_pack_start(GTK_BOX(card), app, FALSE, FALSE, 0);
    }

    if (notification->body && *notification->body) {
        GtkWidget *body = gtk_label_new(notification->body);
        gtk_widget_set_name(body, "notification-body");
        gtk_label_set_xalign(GTK_LABEL(body), 0.0);
        gtk_label_set_yalign(GTK_LABEL(body), 0.0);
        gtk_label_set_line_wrap(GTK_LABEL(body), TRUE);
        gtk_label_set_line_wrap_mode(GTK_LABEL(body), PANGO_WRAP_WORD_CHAR);
        gtk_label_set_lines(GTK_LABEL(body), 3);
        gtk_label_set_ellipsize(GTK_LABEL(body), PANGO_ELLIPSIZE_END);
        gtk_label_set_max_width_chars(GTK_LABEL(body), 36);
        gtk_widget_set_margin_top(body, 2);
        gtk_box_pack_start(GTK_BOX(card), body, FALSE, FALSE, 0);
    }

    return card;
}

static gchar *json_variant_string(JsonObject *object, const char *key) {
    JsonNode *node = json_object_get_member(object, key);
    if (!node || !JSON_NODE_HOLDS_OBJECT(node)) {
        return NULL;
    }
    JsonObject *wrapper = json_node_get_object(node);
    JsonNode *data = json_object_get_member(wrapper, "data");
    if (!data || !JSON_NODE_HOLDS_VALUE(data)) {
        return NULL;
    }
    if (json_node_get_value_type(data) != G_TYPE_STRING) {
        return NULL;
    }
    const gchar *value = json_node_get_string(data);
    return value ? g_strdup(value) : NULL;
}

static gint64 json_variant_int(JsonObject *object, const char *key,
                               gint64 fallback) {
    JsonNode *node = json_object_get_member(object, key);
    if (!node || !JSON_NODE_HOLDS_OBJECT(node)) {
        return fallback;
    }
    JsonObject *wrapper = json_node_get_object(node);
    JsonNode *data = json_object_get_member(wrapper, "data");
    if (!data || !JSON_NODE_HOLDS_VALUE(data)) {
        return fallback;
    }
    GType type = json_node_get_value_type(data);
    if (type == G_TYPE_INT64) {
        return json_node_get_int(data);
    }
    if (type == G_TYPE_DOUBLE) {
        return (gint64)json_node_get_double(data);
    }
    return fallback;
}

static void add_notification_from_object(JsonObject *object) {
    Notification notification = { 0 };
    notification.id = (gint)json_variant_int(object, "id", -1);
    notification.appname = json_variant_string(object, "appname");
    notification.summary = json_variant_string(object, "summary");
    notification.body = json_variant_string(object, "body");

    if (notification.id >= 0) {
        GtkWidget *card = create_notification_card(&notification);
        gtk_box_pack_start(GTK_BOX(notifications_list), card, FALSE, FALSE, 0);
        gtk_widget_show_all(card);
    }

    g_free(notification.appname);
    g_free(notification.summary);
    g_free(notification.body);
}

static void parse_history(const gchar *json_text) {
    if (!json_text || !*json_text) {
        return;
    }

    JsonParser *parser = json_parser_new();
    GError *error = NULL;
    if (!json_parser_load_from_data(parser, json_text, -1, &error)) {
        DEBUG_LOG("could not parse dunst history: %s", error->message);
        g_error_free(error);
        g_object_unref(parser);
        return;
    }

    JsonNode *root = json_parser_get_root(parser);
    if (root && JSON_NODE_HOLDS_OBJECT(root)) {
        JsonObject *root_object = json_node_get_object(root);
        JsonNode *data_node = json_object_get_member(root_object, "data");
        if (data_node && JSON_NODE_HOLDS_ARRAY(data_node)) {
            JsonArray *data = json_node_get_array(data_node);
            guint data_len = json_array_get_length(data);
            for (guint i = 0; i < data_len; i++) {
                JsonNode *entry = json_array_get_element(data, i);
                if (entry && JSON_NODE_HOLDS_ARRAY(entry)) {
                    JsonArray *group = json_node_get_array(entry);
                    guint group_len = json_array_get_length(group);
                    for (guint j = 0; j < group_len; j++) {
                        JsonNode *item = json_array_get_element(group, j);
                        if (item && JSON_NODE_HOLDS_OBJECT(item)) {
                            add_notification_from_object(json_node_get_object(item));
                        }
                    }
                } else if (entry && JSON_NODE_HOLDS_OBJECT(entry)) {
                    add_notification_from_object(json_node_get_object(entry));
                }
            }
        }
    }

    g_object_unref(parser);
}

static void load_notifications(void) {
    clear_notifications_list();

    /*
     * Move currently visible popups into history first.  This makes the panel a
     * complete view of what arrived, instead of silently omitting the messages
     * that are still on screen.  Nothing is lost: Dunst keeps them in history.
     */
    char *close_all_argv[] = {
        "/usr/bin/dunstctl", "close-all", NULL
    };
    run_sync(close_all_argv, NULL);

    gchar *history = NULL;
    char *history_argv[] = {
        "/usr/bin/dunstctl", "history", NULL
    };
    if (run_sync(history_argv, &history)) {
        parse_history(history);
    }
    g_free(history);

    update_notifications_visibility();
}

static GtkWidget *create_notifications_page(void) {
    GtkWidget *page = gtk_box_new(GTK_ORIENTATION_VERTICAL, 0);
    gtk_widget_set_name(page, "notifications-page");

    GtkWidget *header = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 8);
    gtk_widget_set_margin_bottom(header, 7);

    notifications_title = gtk_label_new("Notifications");
    gtk_widget_set_name(notifications_title, "notifications-title");
    gtk_label_set_xalign(GTK_LABEL(notifications_title), 0.0);
    gtk_widget_set_hexpand(notifications_title, TRUE);

    clear_all_button = gtk_button_new_with_label("Clear all");
    gtk_widget_set_name(clear_all_button, "notifications-clear");
    gtk_style_context_add_class(gtk_widget_get_style_context(clear_all_button),
                                "notifications-clear");
    gtk_button_set_relief(GTK_BUTTON(clear_all_button), GTK_RELIEF_NONE);
    gtk_widget_set_valign(clear_all_button, GTK_ALIGN_CENTER);
    gtk_widget_set_tooltip_text(clear_all_button, "Clear notification history");
    g_signal_connect(clear_all_button, "clicked",
                     G_CALLBACK(on_clear_all_clicked), NULL);

    gtk_box_pack_start(GTK_BOX(header), notifications_title, TRUE, TRUE, 0);
    gtk_box_pack_end(GTK_BOX(header), clear_all_button, FALSE, FALSE, 0);
    gtk_box_pack_start(GTK_BOX(page), header, FALSE, FALSE, 0);

    notifications_scroller = gtk_scrolled_window_new(NULL, NULL);
    gtk_widget_set_name(notifications_scroller, "notifications-scroller");
    gtk_scrolled_window_set_policy(GTK_SCROLLED_WINDOW(notifications_scroller),
                                   GTK_POLICY_NEVER, GTK_POLICY_AUTOMATIC);
    gtk_scrolled_window_set_propagate_natural_height(
        GTK_SCROLLED_WINDOW(notifications_scroller), TRUE);
    gtk_scrolled_window_set_max_content_height(
        GTK_SCROLLED_WINDOW(notifications_scroller),
        NOTIFICATION_LIST_MAX_HEIGHT);
    gtk_scrolled_window_set_min_content_height(
        GTK_SCROLLED_WINDOW(notifications_scroller), 0);
    gtk_widget_set_hexpand(notifications_scroller, TRUE);
    gtk_widget_set_vexpand(notifications_scroller, FALSE);
    gtk_widget_set_valign(notifications_scroller, GTK_ALIGN_START);

    notifications_list = gtk_box_new(GTK_ORIENTATION_VERTICAL, 6);
    gtk_widget_set_name(notifications_list, "notifications-list");
    gtk_container_add(GTK_CONTAINER(notifications_scroller), notifications_list);
    gtk_box_pack_start(GTK_BOX(page), notifications_scroller, FALSE, FALSE, 0);

    notifications_empty = gtk_label_new("No notifications");
    gtk_widget_set_name(notifications_empty, "notifications-empty");
    gtk_style_context_add_class(gtk_widget_get_style_context(notifications_empty),
                                "notifications-empty");
    gtk_label_set_xalign(GTK_LABEL(notifications_empty), 0.5);
    gtk_widget_set_halign(notifications_empty, GTK_ALIGN_CENTER);
    gtk_widget_set_margin_top(notifications_empty, 12);
    gtk_widget_set_margin_bottom(notifications_empty, 12);
    gtk_box_pack_start(GTK_BOX(page), notifications_empty, FALSE, FALSE, 0);

    return page;
}

static void update_calendar(void) {
    if (!calendar_view) {
        return;
    }

    int year = g_date_time_get_year(calendar_view);
    int month = g_date_time_get_month(calendar_view);
    char title[64];
    snprintf(title, sizeof(title), "%s %d", month_names[month - 1], year);
    gtk_label_set_text(GTK_LABEL(calendar_month_label), title);

    GDate first = { 0 };
    g_date_set_dmy(&first, 1, (GDateMonth)month, (GDateYear)year);
    int days_in_month = g_date_get_days_in_month((GDateMonth)month,
                                                 (GDateYear)year);
    int leading = g_date_get_weekday(&first) - 1;

    GDateTime *today = g_date_time_new_now_local();
    int today_year = g_date_time_get_year(today);
    int today_month = g_date_time_get_month(today);
    int today_day = g_date_time_get_day_of_month(today);

    for (int i = 0; i < 42; i++) {
        GtkWidget *label = calendar_day_labels[i];
        GtkStyleContext *context = gtk_widget_get_style_context(label);
        gtk_style_context_remove_class(context, "calendar-today");
        gtk_style_context_remove_class(context, "calendar-outside");
        int day = i - leading + 1;
        if (day < 1 || day > days_in_month) {
            gtk_label_set_text(GTK_LABEL(label), "");
            gtk_style_context_add_class(context, "calendar-outside");
            continue;
        }
        char text[8];
        snprintf(text, sizeof(text), "%d", day);
        gtk_label_set_text(GTK_LABEL(label), text);
        if (day == today_day && month == today_month && year == today_year) {
            gtk_style_context_add_class(context, "calendar-today");
        }
    }

    g_date_time_unref(today);
}

static void shift_calendar_month(int months) {
    if (!calendar_view) {
        return;
    }
    int year = g_date_time_get_year(calendar_view);
    int month = g_date_time_get_month(calendar_view);
    GDateTime *first = g_date_time_new_local(year, month, 1, 0, 0, 0);
    GDateTime *next = g_date_time_add_months(first, months);
    g_date_time_unref(first);
    g_date_time_unref(calendar_view);
    calendar_view = next;
    update_calendar();
}

static void on_previous_month(GtkButton *button, gpointer data) {
    (void)button;
    (void)data;
    shift_calendar_month(-1);
}

static void on_next_month(GtkButton *button, gpointer data) {
    (void)button;
    (void)data;
    shift_calendar_month(1);
}

static GtkWidget *create_calendar_page(void) {
    GtkWidget *page = gtk_box_new(GTK_ORIENTATION_VERTICAL, 0);
    gtk_widget_set_name(page, "calendar-page");

    GtkWidget *header = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 8);
    gtk_widget_set_margin_bottom(header, 4);

    GtkWidget *previous = gtk_button_new_with_label("\xe2\x80\xb9");
    gtk_widget_set_name(previous, "calendar-previous");
    gtk_style_context_add_class(gtk_widget_get_style_context(previous),
                                "calendar-nav");
    gtk_button_set_relief(GTK_BUTTON(previous), GTK_RELIEF_NONE);
    gtk_widget_set_size_request(previous, 26, 26);
    gtk_widget_set_tooltip_text(previous, "Previous month");
    g_signal_connect(previous, "clicked", G_CALLBACK(on_previous_month), NULL);

    calendar_month_label = gtk_label_new("");
    gtk_widget_set_name(calendar_month_label, "calendar-month");
    gtk_widget_set_hexpand(calendar_month_label, TRUE);
    gtk_label_set_xalign(GTK_LABEL(calendar_month_label), 0.5);

    GtkWidget *next = gtk_button_new_with_label("\xe2\x80\xba");
    gtk_widget_set_name(next, "calendar-next");
    gtk_style_context_add_class(gtk_widget_get_style_context(next),
                                "calendar-nav");
    gtk_button_set_relief(GTK_BUTTON(next), GTK_RELIEF_NONE);
    gtk_widget_set_size_request(next, 26, 26);
    gtk_widget_set_tooltip_text(next, "Next month");
    g_signal_connect(next, "clicked", G_CALLBACK(on_next_month), NULL);

    gtk_box_pack_start(GTK_BOX(header), previous, FALSE, FALSE, 0);
    gtk_box_pack_start(GTK_BOX(header), calendar_month_label, TRUE, TRUE, 0);
    gtk_box_pack_end(GTK_BOX(header), next, FALSE, FALSE, 0);
    gtk_box_pack_start(GTK_BOX(page), header, FALSE, FALSE, 0);

    GtkWidget *weekdays = gtk_grid_new();
    gtk_widget_set_name(weekdays, "calendar-weekdays");
    gtk_grid_set_column_homogeneous(GTK_GRID(weekdays), TRUE);
    gtk_grid_set_column_spacing(GTK_GRID(weekdays), 1);
    for (int i = 0; i < 7; i++) {
        GtkWidget *label = gtk_label_new(weekday_names[i]);
        gtk_style_context_add_class(gtk_widget_get_style_context(label),
                                    "calendar-weekday");
        gtk_widget_set_halign(label, GTK_ALIGN_CENTER);
        gtk_grid_attach(GTK_GRID(weekdays), label, i, 0, 1, 1);
    }
    gtk_box_pack_start(GTK_BOX(page), weekdays, FALSE, FALSE, 0);

    GtkWidget *days = gtk_grid_new();
    gtk_widget_set_name(days, "calendar-days");
    gtk_grid_set_column_homogeneous(GTK_GRID(days), TRUE);
    gtk_grid_set_row_homogeneous(GTK_GRID(days), TRUE);
    gtk_grid_set_column_spacing(GTK_GRID(days), 1);
    gtk_grid_set_row_spacing(GTK_GRID(days), 1);
    gtk_widget_set_margin_top(days, 5);
    for (int i = 0; i < 42; i++) {
        GtkWidget *label = gtk_label_new("");
        gtk_widget_set_name(label, "calendar-day");
        gtk_style_context_add_class(gtk_widget_get_style_context(label),
                                    "calendar-day");
        gtk_widget_set_size_request(label, 35, 28);
        gtk_widget_set_halign(label, GTK_ALIGN_CENTER);
        gtk_widget_set_valign(label, GTK_ALIGN_CENTER);
        calendar_day_labels[i] = label;
        gtk_grid_attach(GTK_GRID(days), label, i % 7, i / 7, 1, 1);
    }
    gtk_box_pack_start(GTK_BOX(page), days, FALSE, FALSE, 0);

    calendar_view = g_date_time_new_now_local();
    update_calendar();
    return page;
}

static void set_calendar_visible(gboolean visible) {
    DEBUG_LOG("calendar visible=%d", visible);
    calendar_active = visible;
    if (visible) {
        gtk_stack_set_visible_child(GTK_STACK(notifications_stack), calendar_page);
    } else {
        gtk_stack_set_visible_child(GTK_STACK(notifications_stack),
                                    notifications_page);
    }
    if (action_buttons[2]) {
        GtkStyleContext *context =
            gtk_widget_get_style_context(action_buttons[2]);
        if (visible) {
            gtk_style_context_add_class(context, "active");
        } else {
            gtk_style_context_remove_class(context, "active");
        }
    }
    gtk_widget_queue_resize(window);
    refresh_panel_geometry();
}

static GtkWidget *create_main_content(void) {
    GtkWidget *content = gtk_box_new(GTK_ORIENTATION_VERTICAL, 0);
    gtk_widget_set_name(content, "user-panel-content");

    profile_area = gtk_drawing_area_new();
    gtk_widget_set_name(profile_area, "user-panel-avatar");
    gtk_widget_set_size_request(profile_area, AVATAR_SIZE, AVATAR_SIZE);
    gtk_widget_set_halign(profile_area, GTK_ALIGN_CENTER);
    gtk_widget_set_valign(profile_area, GTK_ALIGN_CENTER);
    g_signal_connect(profile_area, "draw", G_CALLBACK(draw_avatar), NULL);
    gtk_box_pack_start(GTK_BOX(content), profile_area, FALSE, FALSE, 0);

    GtkWidget *username = gtk_label_new(g_get_user_name());
    gtk_widget_set_name(username, "user-panel-name");
    gtk_label_set_xalign(GTK_LABEL(username), 0.5);
    gtk_widget_set_halign(username, GTK_ALIGN_CENTER);
    gtk_widget_set_margin_top(username, 7);
    gtk_box_pack_start(GTK_BOX(content), username, FALSE, FALSE, 0);

    gtk_box_pack_start(GTK_BOX(content), create_action_row(), FALSE, FALSE, 0);

    GtkWidget *separator = gtk_separator_new(GTK_ORIENTATION_HORIZONTAL);
    gtk_widget_set_name(separator, "user-panel-separator");
    gtk_box_pack_start(GTK_BOX(content), separator, FALSE, FALSE, 0);

    notifications_stack = gtk_stack_new();
    gtk_widget_set_name(notifications_stack, "user-panel-stack");
    gtk_stack_set_transition_type(GTK_STACK(notifications_stack),
                                  GTK_STACK_TRANSITION_TYPE_NONE);
    gtk_stack_set_hhomogeneous(GTK_STACK(notifications_stack), FALSE);
    gtk_stack_set_vhomogeneous(GTK_STACK(notifications_stack), FALSE);
    gtk_widget_set_margin_top(notifications_stack, 10);

    notifications_page = create_notifications_page();
    calendar_page = create_calendar_page();
    gtk_stack_add_named(GTK_STACK(notifications_stack), notifications_page,
                        "notifications");
    gtk_stack_add_named(GTK_STACK(notifications_stack), calendar_page,
                        "calendar");
    gtk_stack_set_visible_child_name(GTK_STACK(notifications_stack),
                                     "notifications");
    gtk_box_pack_start(GTK_BOX(content), notifications_stack, FALSE, FALSE, 0);

    return content;
}

static GtkWidget *create_panel_frame(void) {
    GtkWidget *border = gtk_overlay_new();
    gtk_widget_set_name(border, "user-panel-border");
    gtk_widget_set_halign(border, GTK_ALIGN_FILL);
    gtk_widget_set_valign(border, GTK_ALIGN_START);
    gtk_widget_set_size_request(border, PANEL_WIDTH, -1);

    GtkWidget *surface = gtk_event_box_new();
    gtk_event_box_set_visible_window(GTK_EVENT_BOX(surface), TRUE);
    gtk_widget_set_name(surface, "user-panel-surface");
    gtk_widget_set_halign(surface, GTK_ALIGN_FILL);
    gtk_widget_set_valign(surface, GTK_ALIGN_START);
    gtk_widget_set_hexpand(surface, TRUE);
    gtk_container_add(GTK_CONTAINER(border), surface);
    panel_surface = surface;

    GtkWidget *content = create_main_content();
    gtk_container_add(GTK_CONTAINER(surface), content);

    /*
     * The surface is the entire visible frame.  Do not add a full-size
     * GtkDrawingArea for a border: it sits above the buttons in the overlay
     * and swallows their pointer events.
     */
    return border;
}

static void load_css(void) {
    char *path = g_build_filename(g_get_user_config_dir(), "waybar",
                                  "user-panel", "style.css", NULL);
    GtkCssProvider *provider = gtk_css_provider_new();
    GError *error = NULL;

    if (!gtk_css_provider_load_from_path(provider, path, &error)) {
        g_warning("could not load %s: %s", path, error->message);
        g_error_free(error);
    } else {
        gtk_style_context_add_provider_for_screen(
            gdk_screen_get_default(), GTK_STYLE_PROVIDER(provider),
            GTK_STYLE_PROVIDER_PRIORITY_APPLICATION);
    }

    g_object_unref(provider);
    g_free(path);
}

static void load_avatar(void) {
    char *path = g_build_filename(g_get_home_dir(), ".face", NULL);
    GError *error = NULL;
    avatar_pixbuf = gdk_pixbuf_new_from_file(path, &error);
    if (!avatar_pixbuf) {
        if (g_error_matches(error, G_FILE_ERROR, G_FILE_ERROR_NOENT)) {
            DEBUG_LOG("no ~/.face, using generic avatar");
        } else {
            DEBUG_LOG("could not load ~/.face: %s", error->message);
        }
        g_error_free(error);
    }
    g_free(path);
}

static gboolean acquire_single_instance_lock(void) {
    char *path = g_build_filename(g_get_user_runtime_dir(),
                                  "waybar-user-panel.lock", NULL);
    lock_fd = open(path, O_CREAT | O_RDWR | O_CLOEXEC, 0600);
    g_free(path);
    if (lock_fd < 0) {
        return FALSE;
    }
    return flock(lock_fd, LOCK_EX | LOCK_NB) == 0;
}

/*
 * The panel is a one-shot process started by a Waybar click, so the pointer
 * is already over the Arch button when it starts.  Resolve the monitor from
 * that position instead of assuming the primary: GDK reports no primary
 * monitor on this setup, which always selected monitor 0 (HDMI-A-1).
 */
static void select_monitor_from_cursor(void) {
    GdkDisplay *display = gdk_display_get_default();
    if (!display) {
        return;
    }

    GdkMonitor *monitor = NULL;
    int cursor_x = 0;
    int cursor_y = 0;
    if (read_cursor_position(&cursor_x, &cursor_y)) {
        monitor = gdk_display_get_monitor_at_point(display, cursor_x, cursor_y);
    }
    if (!monitor) {
        monitor = gdk_display_get_primary_monitor(display);
    }
    if (!monitor) {
        monitor = gdk_display_get_monitor(display, 0);
    }
    if (!monitor) {
        return;
    }

    GdkRectangle geometry = { 0 };
    gdk_monitor_get_geometry(monitor, &geometry);
    if (geometry.width <= 0 || geometry.height <= 0) {
        return;
    }

    panel_monitor = monitor;
    monitor_origin_x = geometry.x;
    monitor_origin_y = geometry.y;
    screen_width = geometry.width;
    screen_height = geometry.height;
}

static void create_window(void) {
    select_monitor_from_cursor();
    GdkMonitor *monitor = panel_monitor;

    window = gtk_window_new(GTK_WINDOW_TOPLEVEL);
    gtk_widget_set_name(window, "user-panel-window");
    gtk_window_set_decorated(GTK_WINDOW(window), FALSE);
    gtk_window_set_resizable(GTK_WINDOW(window), FALSE);
    gtk_window_set_skip_taskbar_hint(GTK_WINDOW(window), TRUE);
    gtk_window_set_skip_pager_hint(GTK_WINDOW(window), TRUE);
    gtk_window_set_accept_focus(GTK_WINDOW(window), TRUE);
    gtk_window_set_focus_on_map(GTK_WINDOW(window), TRUE);
    gtk_window_set_default_size(GTK_WINDOW(window), screen_width, screen_height);

    GdkScreen *screen = gtk_widget_get_screen(window);
    GdkVisual *visual = gdk_screen_get_rgba_visual(screen);
    if (visual) {
        gtk_widget_set_visual(window, visual);
    }
    gtk_widget_set_app_paintable(window, TRUE);

    gtk_layer_init_for_window(GTK_WINDOW(window));
    gtk_layer_set_namespace(GTK_WINDOW(window), PANEL_NAMESPACE);
    gtk_layer_set_layer(GTK_WINDOW(window), GTK_LAYER_SHELL_LAYER_OVERLAY);
    if (monitor) {
        gtk_layer_set_monitor(GTK_WINDOW(window), monitor);
    }
    gtk_layer_set_anchor(GTK_WINDOW(window), GTK_LAYER_SHELL_EDGE_TOP, TRUE);
    gtk_layer_set_anchor(GTK_WINDOW(window), GTK_LAYER_SHELL_EDGE_BOTTOM, TRUE);
    gtk_layer_set_anchor(GTK_WINDOW(window), GTK_LAYER_SHELL_EDGE_LEFT, TRUE);
    gtk_layer_set_anchor(GTK_WINDOW(window), GTK_LAYER_SHELL_EDGE_RIGHT, TRUE);
    gtk_layer_set_exclusive_zone(GTK_WINDOW(window), -1);
    gtk_layer_set_keyboard_mode(GTK_WINDOW(window),
                                GTK_LAYER_SHELL_KEYBOARD_MODE_EXCLUSIVE);

    gtk_widget_add_events(window, GDK_BUTTON_PRESS_MASK
                                  | GDK_BUTTON_RELEASE_MASK
                                  | GDK_KEY_PRESS_MASK
                                  | GDK_POINTER_MOTION_MASK);
    g_signal_connect(window, "button-press-event",
                     G_CALLBACK(on_window_button_press), NULL);
    g_signal_connect(window, "button-release-event",
                     G_CALLBACK(on_window_button_release), NULL);
    g_signal_connect(window, "key-press-event",
                     G_CALLBACK(on_window_key_press), NULL);
    g_signal_connect(window, "motion-notify-event",
                     G_CALLBACK(on_window_motion), NULL);
    g_signal_connect(window, "map", G_CALLBACK(on_window_map), NULL);

    GtkWidget *overlay = gtk_overlay_new();
    gtk_container_add(GTK_CONTAINER(window), overlay);

    GtkWidget *base = gtk_box_new(GTK_ORIENTATION_VERTICAL, 0);
    gtk_widget_set_hexpand(base, TRUE);
    gtk_widget_set_vexpand(base, TRUE);
    gtk_container_add(GTK_CONTAINER(overlay), base);

    revealer = gtk_revealer_new();
    gtk_revealer_set_transition_type(GTK_REVEALER(revealer), popup_at_bottom
        ? GTK_REVEALER_TRANSITION_TYPE_SLIDE_UP
        : GTK_REVEALER_TRANSITION_TYPE_SLIDE_DOWN);
    gtk_revealer_set_transition_duration(GTK_REVEALER(revealer), OPEN_ANIM_MS);
    gtk_revealer_set_reveal_child(GTK_REVEALER(revealer), FALSE);
    gtk_widget_set_halign(revealer, GTK_ALIGN_START);
    gtk_widget_set_valign(revealer, popup_at_bottom ? GTK_ALIGN_END : GTK_ALIGN_START);
    gtk_widget_set_margin_start(revealer, popup_left);
    gtk_widget_set_margin_top(revealer, popup_top);
    gtk_widget_set_margin_bottom(revealer, popup_at_bottom
        ? waybar_height + popup_yoffset : 0);
    gtk_widget_set_size_request(revealer, PANEL_WIDTH, -1);
    gtk_overlay_add_overlay(GTK_OVERLAY(overlay), revealer);

    panel_border = create_panel_frame();
    gtk_container_add(GTK_CONTAINER(revealer), panel_border);

    /*
     * Keep the window hidden until history has been loaded.  The map handler
     * then measures the final content and starts the slide-down reveal.
     */
    refresh_panel_geometry();
}

#ifdef USER_PANEL_TEST
static void test_auto_close_cursor_sequence(void) {
    const gint64 base = 10 * G_USEC_PER_SEC;
    int saved_x = panel_x, saved_y = panel_y;
    int saved_w = panel_w, saved_h = panel_h;
    GdkRectangle saved_arch = arch_button_geometry;
    gboolean saved_arch_valid = arch_button_geometry_valid;
    panel_x = 100;
    panel_y = 100;
    panel_w = 300;
    panel_h = 200;
    arch_button_geometry = (GdkRectangle){ .x = 10, .y = 5,
                                           .width = 30, .height = 25 };
    arch_button_geometry_valid = TRUE;
    cursor_outside_since_us = 0;
    g_assert_false(auto_close_delay_elapsed(in_panel(500, 500),
        point_in_arch_button(500, 500), base));
    g_assert_false(auto_close_delay_elapsed(in_panel(500, 500),
        point_in_arch_button(500, 500), base + 1499 * 1000));
    g_assert_false(auto_close_delay_elapsed(in_panel(120, 120),
        point_in_arch_button(120, 120), base + 1500 * 1000));
    g_assert_false(auto_close_delay_elapsed(in_panel(500, 500),
        point_in_arch_button(500, 500), base + 1600 * 1000));
    g_assert_false(auto_close_delay_elapsed(in_panel(15, 10),
        point_in_arch_button(15, 10), base + 2000 * 1000));
    g_assert_false(auto_close_delay_elapsed(in_panel(500, 500),
        point_in_arch_button(500, 500), base + 2100 * 1000));
    g_assert_true(auto_close_delay_elapsed(in_panel(500, 500),
        point_in_arch_button(500, 500), base + 3600 * 1000));
    DEBUG_LOG("synthetic cursor positions passed (panel/Arch re-entry resets 1500 ms)");
    cursor_outside_since_us = 0;
    panel_x = saved_x;
    panel_y = saved_y;
    panel_w = saved_w;
    panel_h = saved_h;
    arch_button_geometry = saved_arch;
    arch_button_geometry_valid = saved_arch_valid;
}

static void log_test_calendar_state(const char *phase) {
    FILE *file = fopen(test_log_path, "a");
    if (!file) {
        return;
    }
    GtkWidget *visible = gtk_stack_get_visible_child(
        GTK_STACK(notifications_stack));
    const char *stack = visible == calendar_page
        ? "calendar"
        : (visible == notifications_page ? "notifications" : "other");
    fprintf(file, "calendar-state: %s active=%d stack=%s\n",
            phase, calendar_active ? 1 : 0, stack);
    fclose(file);
}

static gboolean run_self_test(gpointer data) {
    (void)data;
    DEBUG_LOG("self-test start");
    test_auto_close_cursor_sequence();

    load_notifications();
    gtk_widget_show_all(window);
    update_notifications_visibility();
    refresh_panel_geometry();

    char *settings[] = {
        "/home/maxi/.local/bin/nwg-look-mocha", NULL
    };
    spawn_argv("settings", settings);
    char *task[] = {
        "/usr/bin/foot", "-e", "/usr/bin/btop", NULL
    };
    spawn_argv("task-manager", task);
    char *dismiss[] = {
        "/usr/bin/dunstctl", "history-rm", "9999", NULL
    };
    spawn_argv("dismiss-notification-test", dismiss);
    char *clear_all[] = {
        "/usr/bin/dunstctl", "history-clear", NULL
    };
    spawn_argv("clear-all-test", clear_all);

    log_test_calendar_state("initial");
    g_signal_emit_by_name(action_buttons[2], "clicked");
    log_test_calendar_state("after-first-click");
    g_signal_emit_by_name(action_buttons[2], "clicked");
    log_test_calendar_state("after-second-click");

    /*
     * Exercise the same click-routing path used at runtime: Apps lives at
     * x=46..91 today, but the panel asks AT-SPI instead of assuming that.
     */
    GdkEventButton apps_click = { 0 };
    apps_click.x = 60;
    apps_click.y = 15;
    apps_click.button = 1;
    on_window_button_press(window, &apps_click, NULL);
    return G_SOURCE_REMOVE;
}
#endif

int main(int argc, char **argv) {
    debug_enabled = g_getenv("WAYBAR_USER_PANEL_DEBUG") != NULL;
    gboolean self_test = FALSE;
    gboolean start_calendar = FALSE;
    for (int i = 1; i < argc; i++) {
        if (g_strcmp0(argv[i], "--calendar") == 0) {
            start_calendar = TRUE;
        }
    }
#ifdef USER_PANEL_TEST
    test_log_path = g_getenv("WAYBAR_USER_PANEL_TEST_LOG");
    for (int i = 1; i < argc; i++) {
        if (g_strcmp0(argv[i], "--self-test") == 0) {
            self_test = TRUE;
        }
    }
    if (self_test && (!test_log_path || !*test_log_path)) {
        fprintf(stderr, "self-test requires WAYBAR_USER_PANEL_TEST_LOG\n");
        return 2;
    }
#else
    (void)self_test;
#endif

    if (!acquire_single_instance_lock()) {
        DEBUG_LOG("another waybar-user-panel is already running");
        return 0;
    }

    if (!load_popup_position()) {
        fprintf(stderr, "user-panel: missing or invalid geometry in %s\n",
                PANEL_POSITION_CONFIG);
        return 1;
    }
    gtk_init(&argc, &argv);
    g_set_prgname(PANEL_NAMESPACE);
    load_css();
    load_avatar();
    create_window();
    load_notifications();
    update_notifications_visibility();

    gtk_widget_show_all(window);
    update_notifications_visibility();
    if (start_calendar) {
        set_calendar_visible(TRUE);
    }
    gtk_widget_queue_resize(window);

    g_unix_signal_add(SIGINT, on_quit_signal, NULL);

    GtkCssProvider *fallback = gtk_css_provider_new();
    gtk_css_provider_load_from_data(fallback,
        "window#user-panel-window { background-color: transparent; }",
        -1, NULL);
    gtk_style_context_add_provider_for_screen(gdk_screen_get_default(),
        GTK_STYLE_PROVIDER(fallback),
        GTK_STYLE_PROVIDER_PRIORITY_APPLICATION + 1);
    g_object_unref(fallback);

#ifdef USER_PANEL_TEST
    if (self_test) {
        g_timeout_add(250, run_self_test, NULL);
    }
#endif

    gtk_main();
    if (avatar_pixbuf) {
        g_object_unref(avatar_pixbuf);
        avatar_pixbuf = NULL;
    }
    if (calendar_view) {
        g_date_time_unref(calendar_view);
        calendar_view = NULL;
    }
    return 0;
}
