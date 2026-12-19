/*
 * waybar-power-panel
 *
 * A small hover panel for the Waybar power button.  The daemon watches the
 * Hyprland cursor, shows a compact GTK3 layer-shell surface under the power
 * button, and starts closing it 300 ms after the pointer leaves.  The panel
 * contains icon-only action buttons; their names are available as tooltips.
 * Opening and closing use a lightweight GtkRevealer inside this surface, so
 * no Hyprland layer animation (and no other app/layer) is involved.
 *
 * Build:
 *   cc -O2 -Wall -Wextra -o ~/.local/bin/waybar-power-panel \
 *      ~/.config/waybar/power-panel/power-panel.c \
 *      $(pkg-config --cflags --libs gtk+-3.0 gtk-layer-shell-0)
 *
 * Test build (does not execute system actions):
 *   cc -O2 -Wall -Wextra -DPOWER_PANEL_TEST \
 *      -o /tmp/waybar-power-panel-test \
 *      ~/.config/waybar/power-panel/power-panel.c \
 *      $(pkg-config --cflags --libs gtk+-3.0 gtk-layer-shell-0)
 *   WAYBAR_POWER_PANEL_TEST_LOG=/tmp/power-panel-actions.log \
 *      /tmp/waybar-power-panel-test --self-test
 */

#define _GNU_SOURCE

#include <gtk/gtk.h>
#include <gtk-layer-shell.h>

#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/un.h>
#include <unistd.h>

#define PANEL_NAMESPACE "waybar-power-panel"
#define PANEL_POSITION_CONFIG "/home/maxi/.config/waybar/popup-position.conf"

/*
 * Reference measured from Waybar through AT-SPI:
 * #custom-power @ x=1248, y=5, 20x26 px, including its 6 px horizontal
 * padding.  Its right edge is 12 px from the right edge of the screen, so
 * 1280 - 12 - 20 / 2 = 1258 is the center of the real power button.
 */
#define POWER_BUTTON_WIDTH 20
#define POWER_BUTTON_HEIGHT 26
#define POWER_BUTTON_RIGHT_OFFSET 12
#define POWER_ZONE_WIDTH 32

/*
 * Ajustes rápidos del panel:
 *
 * PANEL_SCALE
 *   Escala general. 1.0 deja el ancho base de 20 px; 1.68 lleva el panel a
 *   34 px, el 80.95 % de los 42 px de ancho del paso 1. Escala en bloque
 *   íconos, botones, borde, radios, ancho y alto.
 *
 * PANEL_ICON_SPACING
 *   Píxeles extra de separación vertical entre botones (0 = pegados).
 *   El hueco visual actual es 14 - 9 = 5 px; su 10 % es 0.5 px, que se
 *   redondea a 1 px porque la asignación de GTK es entera.
 */
#define PANEL_SCALE 1.68f
#define PANEL_ICON_SPACING 1

#define PANEL_BASE_BUTTON_WIDTH 20
#define PANEL_BASE_BUTTON_HEIGHT 14
#define PANEL_BASE_ICON_SIZE 9
#define PANEL_BASE_BORDER_WIDTH 0.5f
/*
 * Radios = 90 % del redondeo máximo visible (mitad del ancho/alto).
 * Los valores anteriores (14/9) superaban la mitad y GTK los limitaba a
 * 17/12 px; con 9.0/6.3 y la escala 1.68 quedan en 15/11 px, cerca del
 * 10 % menos que el redondeo visible previo, sin cambiar otras medidas.
 */
#define PANEL_BASE_FRAME_RADIUS 9.0f
#define PANEL_BASE_BUTTON_RADIUS 6.3f
#define PANEL_CONTENT_MARGIN 0

#define PANEL_SCALE_INT(value) ((int)((value) * PANEL_SCALE + 0.5f))
#define PANEL_BUTTON_WIDTH PANEL_SCALE_INT(PANEL_BASE_BUTTON_WIDTH)
#define PANEL_BUTTON_HEIGHT PANEL_SCALE_INT(PANEL_BASE_BUTTON_HEIGHT)
#define PANEL_ICON_SIZE PANEL_SCALE_INT(PANEL_BASE_ICON_SIZE)
#define PANEL_FRAME_RADIUS PANEL_SCALE_INT(PANEL_BASE_FRAME_RADIUS)
#define PANEL_BUTTON_RADIUS PANEL_SCALE_INT(PANEL_BASE_BUTTON_RADIUS)
#define PANEL_BORDER_WIDTH (PANEL_BASE_BORDER_WIDTH * PANEL_SCALE)
#define PANEL_BUTTON_SPACING PANEL_ICON_SPACING
#define PANEL_WIDTH (PANEL_BUTTON_WIDTH + 2 * PANEL_CONTENT_MARGIN)
#define PANEL_HEIGHT (4 * PANEL_BUTTON_HEIGHT + 3 * PANEL_BUTTON_SPACING + 2 * PANEL_CONTENT_MARGIN)
#define OPEN_ANIM_MS 300
#define CLOSE_ANIM_MS 180
#define CLOSE_FINISH_SLACK_MS 30
#define HIDE_DELAY_MS 300
#define POLL_INTERVAL_MS 80

typedef enum {
    ACTION_POWEROFF,
    ACTION_REBOOT,
    ACTION_SLEEP,
    ACTION_LOGOUT,
    ACTION_COUNT
} PanelAction;

typedef enum {
    PENDING_NONE,
    PENDING_DISMISS,
    PENDING_POWER
} PendingClick;

typedef struct PanelSurface PanelSurface;

typedef struct {
    PanelSurface *surface;
    PanelAction action;
} ActionCallback;

struct PanelSurface {
    GtkWidget *window;
    GtkWidget *revealer;
    GtkWidget *panel_frame;
    GtkWidget *panel_box;
    GtkWidget *buttons[ACTION_COUNT];
    ActionCallback action_callbacks[ACTION_COUNT];
    GdkMonitor *monitor;
    int monitor_index;
    int origin_x;
    int origin_y;
    int screen_width;
    int screen_height;
    int panel_x;
    int panel_y;
    int panel_w;
    int panel_h;
    gboolean panel_visible;
    gboolean panel_closing;
    gboolean suppress_power_zone;
    guint leave_timer;
    guint close_timer;
    PendingClick pending_click;
};

static const char *const action_names[ACTION_COUNT] = {
    "poweroff", "reboot", "suspend", "logout"
};
static const char *const button_texts[ACTION_COUNT] = {
    "Shut down", "Restart", "Sleep", "Log out"
};
static const char *const button_ids[ACTION_COUNT] = {
    "poweroff", "reboot", "sleep", "logout"
};
static const gunichar button_glyphs[ACTION_COUNT] = {
    0xf011, /* fa-power-off */
    0xf2f1, /* fa-arrow-rotate-right */
    0xf186, /* fa-moon */
    0xf2f5  /* fa-right-from-bracket */
};

static int bar_height;
static int popup_yoffset;
static int power_panel_inset;
static gboolean popup_at_bottom;
static GPtrArray *panel_surfaces;
static PanelSurface *visible_surface;
#ifdef POWER_PANEL_TEST
static const char *test_log_path;
#endif
static int lock_fd = -1;
static gboolean debug_enabled;

static void refresh_panel_geometry(PanelSurface *surface);

#define DEBUG_LOG(...) do { \
    if (debug_enabled) { \
        fprintf(stderr, "power-panel: " __VA_ARGS__); \
        fputc('\n', stderr); \
        fflush(stderr); \
    } \
} while (0)

static char *glyph_utf8(gunichar codepoint) {
    char buffer[8];
    int length = g_unichar_to_utf8(codepoint, buffer);
    buffer[length] = '\0';
    return g_strdup(buffer);
}

#ifdef POWER_PANEL_TEST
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

static void run_command(const char *label, char *const argv[]) {
#ifdef POWER_PANEL_TEST
    if (test_log_path && *test_log_path) {
        log_test_command(label, argv);
        return;
    }
#endif
    GError *error = NULL;
    if (!g_spawn_async(NULL, (gchar **)argv, NULL, G_SPAWN_DEFAULT,
                       NULL, NULL, NULL, &error)) {
        g_warning("could not run %s: %s", label, error->message);
        g_error_free(error);
    }
}

static void perform_action(PanelAction action) {
    char *argv[4] = { NULL, NULL, NULL, NULL };

    switch (action) {
    case ACTION_POWEROFF:
        argv[0] = "/usr/bin/systemctl";
        argv[1] = "poweroff";
        break;
    case ACTION_REBOOT:
        argv[0] = "/usr/bin/systemctl";
        argv[1] = "reboot";
        break;
    case ACTION_SLEEP:
        argv[0] = "/usr/bin/systemctl";
        argv[1] = "suspend";
        break;
    case ACTION_LOGOUT:
        argv[0] = "/usr/bin/hyprctl";
        argv[1] = "dispatch";
        argv[2] = "hl.dsp.exit()";
        break;
    default:
        return;
    }

    run_command(action_names[action], argv);
}

static void open_wlogout(void) {
    char *argv[] = {
        "/usr/bin/wlogout", "--protocol", "layer-shell", NULL
    };
    run_command("wlogout", argv);
}

static gboolean read_cursor_position(int *x, int *y) {
    const char *runtime = g_getenv("XDG_RUNTIME_DIR");
    const char *signature = g_getenv("HYPRLAND_INSTANCE_SIGNATURE");
    char path[PATH_MAX];

    if (!runtime || !*runtime || !signature || !*signature) {
        return FALSE;
    }
    if (snprintf(path, sizeof(path), "%s/hypr/%s/.socket.sock",
                 runtime, signature) >= (int)sizeof(path)) {
        return FALSE;
    }

    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (fd < 0) {
        return FALSE;
    }

    struct timeval timeout = { 0, 100000 };
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout));

    struct sockaddr_un address = { 0 };
    address.sun_family = AF_UNIX;
    if (strlen(path) >= sizeof(address.sun_path)) {
        close(fd);
        return FALSE;
    }
    strcpy(address.sun_path, path);

    if (connect(fd, (struct sockaddr *)&address, sizeof(address)) < 0) {
        close(fd);
        return FALSE;
    }

    const char request[] = "cursorpos";
    if (write(fd, request, sizeof(request) - 1) != (ssize_t)(sizeof(request) - 1)) {
        close(fd);
        return FALSE;
    }

    char response[64];
    ssize_t received = read(fd, response, sizeof(response) - 1);
    close(fd);
    if (received <= 0) {
        return FALSE;
    }
    response[received] = '\0';

    return sscanf(response, "%d, %d", x, y) == 2;
}

static gboolean update_surface_geometry(PanelSurface *surface) {
    GdkRectangle geometry = { 0 };
    gdk_monitor_get_geometry(surface->monitor, &geometry);
    if (geometry.width <= 0 || geometry.height <= 0) {
        return FALSE;
    }

    gboolean changed = surface->origin_x != geometry.x
        || surface->origin_y != geometry.y
        || surface->screen_width != geometry.width
        || surface->screen_height != geometry.height;
    surface->origin_x = geometry.x;
    surface->origin_y = geometry.y;
    surface->screen_width = geometry.width;
    surface->screen_height = geometry.height;
    if (surface->window && changed) {
        gtk_window_resize(GTK_WINDOW(surface->window),
                          surface->screen_width, surface->screen_height);
        refresh_panel_geometry(surface);
    }
    return changed;
}

static PanelSurface *surface_for_monitor(GdkMonitor *monitor) {
    if (!panel_surfaces || !monitor) {
        return NULL;
    }
    for (guint i = 0; i < panel_surfaces->len; i++) {
        PanelSurface *surface = g_ptr_array_index(panel_surfaces, i);
        if (surface->monitor == monitor) {
            return surface;
        }
    }
    return NULL;
}

static gboolean load_popup_position(void) {
    gchar *contents = NULL;
    char waybar_position[16] = "";
    char popup_location[16] = "";
    gboolean have_position = FALSE, have_location = FALSE;
    gboolean have_height = FALSE, have_yoffset = FALSE, have_inset = FALSE;
    if (!g_file_get_contents(PANEL_POSITION_CONFIG, &contents, NULL, NULL)) {
        return FALSE;
    }
    gchar **lines = g_strsplit(contents, "\n", -1);
    for (guint i = 0; lines[i]; i++) {
        int value;
        if (sscanf(lines[i], "WAYBAR_POSITION=%15s", waybar_position) == 1) {
            have_position = TRUE;
            continue;
        }
        if (sscanf(lines[i], "POPUP_LOCATION=%15s", popup_location) == 1) {
            have_location = TRUE;
            continue;
        }
        if (sscanf(lines[i], "WAYBAR_HEIGHT=%d", &value) == 1 && value > 0) {
            bar_height = value;
            have_height = TRUE;
        } else if (sscanf(lines[i], "POPUP_YOFFSET=%d", &value) == 1) {
            popup_yoffset = value;
            have_yoffset = TRUE;
        } else if (sscanf(lines[i], "POWER_PANEL_INSET=%d", &value) == 1
                   && value >= 0) {
            power_panel_inset = value;
            have_inset = TRUE;
        }
    }
    gboolean top = g_strcmp0(waybar_position, "top") == 0
        && g_strcmp0(popup_location, "top_left") == 0;
    popup_at_bottom = g_strcmp0(waybar_position, "bottom") == 0
        && g_strcmp0(popup_location, "bottom_left") == 0;
    gboolean valid = have_position && have_location && have_height
        && have_yoffset && have_inset && (top || popup_at_bottom)
        && power_panel_inset <= bar_height;
    g_strfreev(lines);
    g_free(contents);
    return valid;
}

static int panel_y_for_position(const PanelSurface *surface, int height) {
    int y = popup_at_bottom
        ? surface->screen_height - bar_height + power_panel_inset - height - popup_yoffset
        : bar_height - power_panel_inset + popup_yoffset;
    return CLAMP(y, 0, MAX(0, surface->screen_height - height));
}

static int panel_bottom_margin(void) {
    return MAX(0, bar_height - power_panel_inset + popup_yoffset);
}

static gboolean in_power_zone(const PanelSurface *surface, int x, int y) {
    gboolean in_vertical_zone = popup_at_bottom
        ? y >= surface->screen_height - bar_height && y < surface->screen_height
        : y >= 0 && y < bar_height;
    return in_vertical_zone
        && x >= surface->screen_width - POWER_ZONE_WIDTH
        && x < surface->screen_width;
}

static gboolean in_panel(const PanelSurface *surface, int x, int y) {
    return x >= surface->panel_x && x < surface->panel_x + surface->panel_w
        && y >= surface->panel_y && y < surface->panel_y + surface->panel_h;
}

static void refresh_panel_geometry(PanelSurface *surface) {
    int minimum_width = 0;
    int natural_width = 0;
    int minimum_height = 0;
    int natural_height = 0;

    /*
     * The revealer moves/clips its child while it opens.  Use the final
     * preferred size for hit-testing so hover retention does not depend on
     * the animated frame currently being drawn.
     */
    gtk_widget_get_preferred_width(surface->panel_frame,
                                   &minimum_width, &natural_width);
    gtk_widget_get_preferred_height(surface->panel_frame,
                                    &minimum_height, &natural_height);
    surface->panel_w = MAX(PANEL_WIDTH, natural_width);
    surface->panel_h = MAX(PANEL_HEIGHT, natural_height);

    int power_center_x = surface->screen_width - POWER_BUTTON_RIGHT_OFFSET
        - POWER_BUTTON_WIDTH / 2;
    surface->panel_x = power_center_x - surface->panel_w / 2;
    if (surface->panel_x < 0) {
        surface->panel_x = 0;
    }
    if (surface->panel_x + surface->panel_w > surface->screen_width) {
        surface->panel_x = surface->screen_width - surface->panel_w;
    }
    surface->panel_y = panel_y_for_position(surface, surface->panel_h);

    int margin_top = popup_at_bottom ? 0 : surface->panel_y;
    int margin_bottom = popup_at_bottom ? panel_bottom_margin() : 0;
    if (surface->revealer) {
        gtk_widget_set_margin_start(surface->revealer, surface->panel_x);
        gtk_widget_set_margin_end(surface->revealer, 0);
        gtk_widget_set_valign(surface->revealer,
            popup_at_bottom ? GTK_ALIGN_END : GTK_ALIGN_START);
        gtk_widget_set_margin_top(surface->revealer, margin_top);
        gtk_widget_set_margin_bottom(surface->revealer, margin_bottom);
    }
    const char *model = gdk_monitor_get_model(surface->monitor);
    DEBUG_LOG("surface target-index=%d target=%s "
              "geometry=(%d,%d %dx%d) natural=%dx%d "
              "anchors=top,bottom,left,right "
              "margins=(top:%d,right:0,bottom:%d,left:%d) "
              "rect-local=(%d,%d %dx%d) rect-global=(%d,%d %dx%d)",
              surface->monitor_index,
              model ? model : "unknown", surface->origin_x, surface->origin_y,
              surface->screen_width, surface->screen_height,
              natural_width, natural_height, margin_top, margin_bottom,
              surface->panel_x,
              surface->panel_x, surface->panel_y,
              surface->panel_w, surface->panel_h,
              surface->origin_x + surface->panel_x,
              surface->origin_y + surface->panel_y,
              surface->panel_w, surface->panel_h);
}

static void begin_reveal(PanelSurface *surface) {
    if (!surface->panel_visible || surface->panel_closing) {
        return;
    }
    gtk_revealer_set_transition_duration(
        GTK_REVEALER(surface->revealer), OPEN_ANIM_MS);
    gtk_revealer_set_reveal_child(GTK_REVEALER(surface->revealer), TRUE);
    DEBUG_LOG("reveal opening (%d ms)", OPEN_ANIM_MS);
}

static void cancel_close_animation(PanelSurface *surface) {
    if (surface->close_timer) {
        g_source_remove(surface->close_timer);
        surface->close_timer = 0;
    }
    if (surface->panel_closing) {
        surface->panel_closing = FALSE;
        DEBUG_LOG("close cancelled");
        begin_reveal(surface);
    }
}

static void hide_panel_now(PanelSurface *surface) {
    if (surface->leave_timer) {
        g_source_remove(surface->leave_timer);
        surface->leave_timer = 0;
    }
    if (surface->close_timer) {
        g_source_remove(surface->close_timer);
        surface->close_timer = 0;
    }
    surface->pending_click = PENDING_NONE;
    surface->panel_closing = FALSE;
    if (surface->panel_visible) {
        gtk_revealer_set_reveal_child(GTK_REVEALER(surface->revealer), FALSE);
        gtk_widget_hide(surface->window);
        surface->panel_visible = FALSE;
        if (visible_surface == surface) {
            visible_surface = NULL;
        }
        DEBUG_LOG("panel hidden immediately");
    }
}

static gboolean finish_close_callback(gpointer data) {
    PanelSurface *surface = data;
    surface->close_timer = 0;
    if (surface->panel_visible && surface->panel_closing) {
        gtk_widget_hide(surface->window);
        surface->panel_visible = FALSE;
        surface->panel_closing = FALSE;
        surface->pending_click = PENDING_NONE;
        if (visible_surface == surface) {
            visible_surface = NULL;
        }
        DEBUG_LOG("panel hidden after close animation");
    }
    return G_SOURCE_REMOVE;
}

static void start_close_animation(PanelSurface *surface) {
    if (!surface->panel_visible || surface->panel_closing) {
        return;
    }
    if (surface->leave_timer) {
        g_source_remove(surface->leave_timer);
        surface->leave_timer = 0;
    }
    surface->pending_click = PENDING_NONE;
    surface->panel_closing = TRUE;
    if (surface->close_timer) {
        g_source_remove(surface->close_timer);
    }
    gtk_revealer_set_transition_duration(
        GTK_REVEALER(surface->revealer), CLOSE_ANIM_MS);
    gtk_revealer_set_reveal_child(GTK_REVEALER(surface->revealer), FALSE);
    surface->close_timer = g_timeout_add(
        CLOSE_ANIM_MS + CLOSE_FINISH_SLACK_MS,
        finish_close_callback, surface);
    DEBUG_LOG("close animation started (%d ms)", CLOSE_ANIM_MS);
}

static void show_panel(PanelSurface *surface) {
    if (surface->panel_visible) {
        if (surface->panel_closing) {
            cancel_close_animation(surface);
        }
        surface->pending_click = PENDING_NONE;
        return;
    }

    surface->pending_click = PENDING_NONE;
    surface->panel_closing = FALSE;
    if (visible_surface && visible_surface != surface) {
        hide_panel_now(visible_surface);
    }
    visible_surface = surface;
    refresh_panel_geometry(surface);
    gtk_revealer_set_reveal_child(GTK_REVEALER(surface->revealer), FALSE);
    surface->panel_visible = TRUE;
    gtk_widget_show_all(surface->window);
    DEBUG_LOG("panel mapped, reveal starts on map");
}

static gboolean hide_timer_callback(gpointer data) {
    PanelSurface *surface = data;
    surface->leave_timer = 0;
    if (surface->panel_visible) {
        start_close_animation(surface);
    }
    return G_SOURCE_REMOVE;
}

static gboolean poll_cursor(gpointer data) {
    (void)data;
    int x = 0;
    int y = 0;

    if (!read_cursor_position(&x, &y)) {
        /* Hide rather than leave a full-screen input surface stuck open. */
        if (visible_surface && visible_surface->panel_visible
            && !visible_surface->panel_closing
            && !visible_surface->leave_timer) {
            visible_surface->leave_timer = g_timeout_add(
                HIDE_DELAY_MS, hide_timer_callback, visible_surface);
        }
        return G_SOURCE_CONTINUE;
    }

    GdkDisplay *display = gdk_display_get_default();
    GdkMonitor *monitor = display
        ? gdk_display_get_monitor_at_point(display, x, y) : NULL;
    PanelSurface *surface = surface_for_monitor(monitor);
    if (!surface) {
        if (visible_surface) {
            hide_panel_now(visible_surface);
        }
        return G_SOURCE_CONTINUE;
    }
    update_surface_geometry(surface);

    if (visible_surface && visible_surface != surface) {
        hide_panel_now(visible_surface);
        return G_SOURCE_CONTINUE;
    }
    int local_x = x - surface->origin_x;
    int local_y = y - surface->origin_y;

    if (!surface->panel_visible) {
        if (!in_power_zone(surface, local_x, local_y)) {
            surface->suppress_power_zone = FALSE;
        }
        if (!surface->suppress_power_zone
            && in_power_zone(surface, local_x, local_y)) {
            show_panel(surface);
        }
        return G_SOURCE_CONTINUE;
    }

    if (surface->panel_closing) {
        /*
         * If the pointer comes back while the panel is sliding away, cancel
         * the close and reopen it instead of leaving a mostly-closed panel.
         */
        if (in_power_zone(surface, local_x, local_y)
            || in_panel(surface, local_x, local_y)) {
            cancel_close_animation(surface);
        }
        return G_SOURCE_CONTINUE;
    }

    if (in_power_zone(surface, local_x, local_y)
        || in_panel(surface, local_x, local_y)) {
        if (surface->leave_timer) {
            g_source_remove(surface->leave_timer);
            surface->leave_timer = 0;
        }
    } else if (!surface->leave_timer) {
        surface->leave_timer = g_timeout_add(
            HIDE_DELAY_MS, hide_timer_callback, surface);
    }

    return G_SOURCE_CONTINUE;
}

/*
 * A click outside the panel is consumed by the full-screen layer surface.
 * It is dismissed on release so the release cannot reach a window below.
 * A click on the power-button zone keeps the old Waybar action (wlogout).
 */
static gboolean click_press_at(PanelSurface *surface, double x, double y) {
    if (!surface->panel_visible) {
        return FALSE;
    }
    if (in_panel(surface, (int)x, (int)y)) {
        return FALSE;
    }
    if (surface->leave_timer) {
        g_source_remove(surface->leave_timer);
        surface->leave_timer = 0;
    }
    surface->pending_click = in_power_zone(surface, (int)x, (int)y)
        ? PENDING_POWER : PENDING_DISMISS;
    return TRUE;
}

static gboolean click_release_at(PanelSurface *surface, double x, double y) {
    if (!surface->panel_visible) {
        return FALSE;
    }

    if (surface->pending_click == PENDING_NONE) {
        /*
         * The press may have reached Waybar just before the overlay mapped.
         * Do not lose the power-button click in that small race window.
         */
        if (in_power_zone(surface, (int)x, (int)y)) {
            surface->suppress_power_zone = TRUE;
            hide_panel_now(surface);
            open_wlogout();
            return TRUE;
        }
        return FALSE;
    }

    PendingClick pending = surface->pending_click;
    surface->pending_click = PENDING_NONE;

    if (pending == PENDING_POWER && in_power_zone(surface, (int)x, (int)y)) {
        surface->suppress_power_zone = TRUE;
        hide_panel_now(surface);
        open_wlogout();
    } else {
        start_close_animation(surface);
    }
    return TRUE;
}

static gboolean on_window_button_press(GtkWidget *widget, GdkEventButton *event,
                                       gpointer data) {
    (void)widget;
    return click_press_at(data, event->x, event->y);
}

static gboolean on_window_button_release(GtkWidget *widget, GdkEventButton *event,
                                         gpointer data) {
    (void)widget;
    return click_release_at(data, event->x, event->y);
}

static void on_action_clicked(GtkButton *button, gpointer data) {
    (void)button;
    ActionCallback *callback = data;
    hide_panel_now(callback->surface);
    perform_action(callback->action);
}

static GtkWidget *create_action_button(PanelSurface *surface,
                                       PanelAction action) {
    GtkWidget *button = gtk_button_new();
    gtk_widget_set_name(button, button_ids[action]);
    gtk_style_context_add_class(gtk_widget_get_style_context(button),
                                "power-action");
    gtk_button_set_relief(GTK_BUTTON(button), GTK_RELIEF_NONE);
    gtk_widget_set_hexpand(button, TRUE);
    gtk_widget_set_halign(button, GTK_ALIGN_FILL);
    gtk_widget_set_size_request(button, PANEL_BUTTON_WIDTH, PANEL_BUTTON_HEIGHT);

    char *glyph = glyph_utf8(button_glyphs[action]);
    GtkWidget *icon = gtk_label_new(glyph);
    g_free(glyph);
    gtk_label_set_xalign(GTK_LABEL(icon), 0.5);
    gtk_label_set_yalign(GTK_LABEL(icon), 0.5);
    gtk_widget_set_halign(icon, GTK_ALIGN_CENTER);
    gtk_widget_set_valign(icon, GTK_ALIGN_CENTER);
    gtk_style_context_add_class(gtk_widget_get_style_context(icon),
                                "power-icon");

    gtk_container_add(GTK_CONTAINER(button), icon);
    gtk_widget_set_tooltip_text(button, button_texts[action]);

    surface->action_callbacks[action] = (ActionCallback) {
        .surface = surface,
        .action = action,
    };
    g_signal_connect(button, "clicked", G_CALLBACK(on_action_clicked),
                     &surface->action_callbacks[action]);
    return button;
}

static void load_css(void) {
    char *path = g_build_filename(g_get_user_config_dir(), "waybar",
                                  "power-panel", "style.css", NULL);
    GtkCssProvider *provider = gtk_css_provider_new();
    GError *error = NULL;

    if (!gtk_css_provider_load_from_path(provider, path, &error)) {
        g_warning("could not load %s: %s", path, error->message);
        g_error_free(error);
    } else {
        gtk_style_context_add_provider_for_screen(
            gdk_screen_get_default(), GTK_STYLE_PROVIDER(provider),
            GTK_STYLE_PROVIDER_PRIORITY_USER + 1);
    }

    g_object_unref(provider);
    g_free(path);
}

static void load_scaled_css(void) {
    char border_width[G_ASCII_DTOSTR_BUF_SIZE];
    g_ascii_formatd(border_width, sizeof(border_width), "%.2f",
                    PANEL_BORDER_WIDTH);

    char *css = g_strdup_printf(
        "#power-panel-surface {\n"
        "    border-width: %spx;\n"
        "    border-radius: %dpx;\n"
        "}\n"
        "button.power-action {\n"
        "    min-width: %dpx;\n"
        "    min-height: %dpx;\n"
        "    border-radius: %dpx;\n"
        "}\n"
        ".power-icon {\n"
        "    font-size: %dpx;\n"
        "}\n",
        border_width, PANEL_FRAME_RADIUS,
        PANEL_BUTTON_WIDTH, PANEL_BUTTON_HEIGHT, PANEL_BUTTON_RADIUS,
        PANEL_ICON_SIZE);

    GtkCssProvider *provider = gtk_css_provider_new();
    GError *error = NULL;

    if (!gtk_css_provider_load_from_data(provider, css, -1, &error)) {
        g_warning("could not load scaled panel CSS: %s", error->message);
        g_error_free(error);
    } else {
        gtk_style_context_add_provider_for_screen(
            gdk_screen_get_default(), GTK_STYLE_PROVIDER(provider),
            GTK_STYLE_PROVIDER_PRIORITY_USER + 2);
    }

    g_object_unref(provider);
    g_free(css);
}

static void on_window_map(GtkWidget *widget, gpointer data) {
    (void)widget;
    PanelSurface *surface = data;
    GdkDisplay *display = gdk_display_get_default();
    GdkMonitor *actual = display
        ? gdk_display_get_monitor_at_window(display, gtk_widget_get_window(widget))
        : NULL;
    const char *target_name = gdk_monitor_get_model(surface->monitor);
    const char *actual_name = actual ? gdk_monitor_get_model(actual) : NULL;
    DEBUG_LOG("window mapped target-index=%d target=%s actual=%s output-match=%s",
              surface->monitor_index,
              target_name ? target_name : "unknown",
              actual_name ? actual_name : "unknown",
              actual == surface->monitor ? "yes" : "no");
    refresh_panel_geometry(surface);
    begin_reveal(surface);
}

static void create_window(PanelSurface *surface) {
    update_surface_geometry(surface);
    surface->panel_w = PANEL_WIDTH;
    surface->panel_h = PANEL_HEIGHT;
    DEBUG_LOG("creating layer surface target-index=%d target=%s "
              "geometry=(%d,%d %dx%d)",
              surface->monitor_index,
              gdk_monitor_get_model(surface->monitor)
                  ? gdk_monitor_get_model(surface->monitor) : "unknown",
              surface->origin_x, surface->origin_y,
              surface->screen_width, surface->screen_height);
    surface->window = gtk_window_new(GTK_WINDOW_TOPLEVEL);
    gtk_widget_set_name(surface->window, "power-panel-window");
    gtk_window_set_decorated(GTK_WINDOW(surface->window), FALSE);
    gtk_window_set_resizable(GTK_WINDOW(surface->window), FALSE);
    gtk_window_set_skip_taskbar_hint(GTK_WINDOW(surface->window), TRUE);
    gtk_window_set_skip_pager_hint(GTK_WINDOW(surface->window), TRUE);
    gtk_window_set_accept_focus(GTK_WINDOW(surface->window), FALSE);
    gtk_window_set_focus_on_map(GTK_WINDOW(surface->window), FALSE);
    gtk_window_set_default_size(GTK_WINDOW(surface->window),
                                surface->screen_width, surface->screen_height);

    GdkScreen *screen = gtk_widget_get_screen(surface->window);
    GdkVisual *visual = gdk_screen_get_rgba_visual(screen);
    if (visual) {
        gtk_widget_set_visual(surface->window, visual);
    }
    gtk_widget_set_app_paintable(surface->window, TRUE);

    gtk_layer_init_for_window(GTK_WINDOW(surface->window));
    gtk_layer_set_namespace(GTK_WINDOW(surface->window), PANEL_NAMESPACE);
    gtk_layer_set_layer(GTK_WINDOW(surface->window), GTK_LAYER_SHELL_LAYER_OVERLAY);
    gtk_layer_set_monitor(GTK_WINDOW(surface->window), surface->monitor);
    gtk_layer_set_anchor(GTK_WINDOW(surface->window), GTK_LAYER_SHELL_EDGE_TOP, TRUE);
    gtk_layer_set_anchor(GTK_WINDOW(surface->window), GTK_LAYER_SHELL_EDGE_BOTTOM, TRUE);
    gtk_layer_set_anchor(GTK_WINDOW(surface->window), GTK_LAYER_SHELL_EDGE_LEFT, TRUE);
    gtk_layer_set_anchor(GTK_WINDOW(surface->window), GTK_LAYER_SHELL_EDGE_RIGHT, TRUE);
    gtk_layer_set_exclusive_zone(GTK_WINDOW(surface->window), -1);
    gtk_layer_set_keyboard_mode(GTK_WINDOW(surface->window),
                                GTK_LAYER_SHELL_KEYBOARD_MODE_NONE);

    gtk_widget_add_events(surface->window,
                          GDK_BUTTON_PRESS_MASK | GDK_BUTTON_RELEASE_MASK);
    g_signal_connect(surface->window, "button-press-event",
                     G_CALLBACK(on_window_button_press), surface);
    g_signal_connect(surface->window, "button-release-event",
                     G_CALLBACK(on_window_button_release), surface);
    g_signal_connect(surface->window, "map",
                     G_CALLBACK(on_window_map), surface);

    GtkWidget *overlay = gtk_overlay_new();
    gtk_container_add(GTK_CONTAINER(surface->window), overlay);

    GtkWidget *base = gtk_box_new(GTK_ORIENTATION_VERTICAL, 0);
    gtk_container_add(GTK_CONTAINER(overlay), base);

    surface->revealer = gtk_revealer_new();
    gtk_revealer_set_transition_type(GTK_REVEALER(surface->revealer), popup_at_bottom
        ? GTK_REVEALER_TRANSITION_TYPE_SLIDE_UP
        : GTK_REVEALER_TRANSITION_TYPE_SLIDE_DOWN);
    gtk_revealer_set_transition_duration(
        GTK_REVEALER(surface->revealer), OPEN_ANIM_MS);
    gtk_revealer_set_reveal_child(GTK_REVEALER(surface->revealer), FALSE);
    gtk_widget_set_halign(surface->revealer, GTK_ALIGN_START);
    gtk_widget_set_valign(surface->revealer,
        popup_at_bottom ? GTK_ALIGN_END : GTK_ALIGN_START);
    gtk_widget_set_size_request(surface->revealer, PANEL_WIDTH, -1);
    gtk_overlay_add_overlay(GTK_OVERLAY(overlay), surface->revealer);

    surface->panel_frame = gtk_event_box_new();
    gtk_event_box_set_visible_window(GTK_EVENT_BOX(surface->panel_frame), TRUE);
    gtk_widget_set_name(surface->panel_frame, "power-panel-surface");
    gtk_widget_set_size_request(surface->panel_frame, PANEL_WIDTH, -1);
    gtk_widget_set_halign(surface->panel_frame, GTK_ALIGN_FILL);
    gtk_widget_set_valign(surface->panel_frame, GTK_ALIGN_FILL);
    gtk_container_add(GTK_CONTAINER(surface->revealer), surface->panel_frame);

    surface->panel_box = gtk_box_new(
        GTK_ORIENTATION_VERTICAL, PANEL_BUTTON_SPACING);
    gtk_widget_set_name(surface->panel_box, "power-panel-content");
    gtk_container_set_border_width(
        GTK_CONTAINER(surface->panel_box), PANEL_CONTENT_MARGIN);
    gtk_container_add(GTK_CONTAINER(surface->panel_frame), surface->panel_box);

    for (int i = 0; i < ACTION_COUNT; i++) {
        surface->buttons[i] = create_action_button(surface, (PanelAction)i);
        gtk_box_pack_start(GTK_BOX(surface->panel_box), surface->buttons[i],
                           FALSE, FALSE, 0);
    }

    refresh_panel_geometry(surface);
    gtk_widget_hide(surface->window);
}

static gboolean acquire_single_instance_lock(void) {
    char *path = g_build_filename(g_get_user_runtime_dir(),
                                  "waybar-power-panel.lock", NULL);
    lock_fd = open(path, O_CREAT | O_RDWR | O_CLOEXEC, 0600);
    g_free(path);
    if (lock_fd < 0) {
        return FALSE;
    }
    return flock(lock_fd, LOCK_EX | LOCK_NB) == 0;
}

#ifdef POWER_PANEL_TEST
static gboolean finish_self_test(gpointer data) {
    (void)data;
    gtk_main_quit();
    return G_SOURCE_REMOVE;
}

static gboolean run_self_test(gpointer data) {
    (void)data;
    DEBUG_LOG("self-test start");
    PanelSurface *surface = panel_surfaces && panel_surfaces->len
        ? g_ptr_array_index(panel_surfaces, 0) : NULL;
    if (!surface) {
        gtk_main_quit();
        return G_SOURCE_REMOVE;
    }

    for (int i = 0; i < ACTION_COUNT; i++) {
        show_panel(surface);
        g_signal_emit_by_name(surface->buttons[i], "clicked");
    }

    show_panel(surface);
    int zone_y = popup_at_bottom
        ? surface->screen_height - bar_height / 2 : bar_height / 2;
    click_press_at(surface, surface->screen_width - 10, zone_y);
    click_release_at(surface, surface->screen_width - 10, zone_y);

    show_panel(surface);
    click_press_at(surface, 200, 300);
    click_release_at(surface, 200, 300);

    hide_panel_now(surface);
    g_print("self-test finished, surfaces=%u, panel_visible=%d\n",
            panel_surfaces->len, surface->panel_visible);
    g_timeout_add(100, finish_self_test, NULL);
    return G_SOURCE_REMOVE;
}
#endif

int main(int argc, char **argv) {
    debug_enabled = g_getenv("WAYBAR_POWER_PANEL_DEBUG") != NULL;
    if (!load_popup_position()) {
        fprintf(stderr, "power-panel: missing or invalid geometry in %s\n",
                PANEL_POSITION_CONFIG);
        return 1;
    }
#ifdef POWER_PANEL_TEST
    test_log_path = g_getenv("WAYBAR_POWER_PANEL_TEST_LOG");
#endif
    DEBUG_LOG("main start");

#ifdef POWER_PANEL_TEST
    gboolean self_test = FALSE;
    for (int i = 1; i < argc; i++) {
        if (g_strcmp0(argv[i], "--self-test") == 0) {
            self_test = TRUE;
        }
    }
    if (self_test && (!test_log_path || !*test_log_path)) {
        fprintf(stderr, "self-test requires WAYBAR_POWER_PANEL_TEST_LOG\n");
        return 2;
    }
#endif

    DEBUG_LOG("acquiring lock");
    if (!acquire_single_instance_lock()) {
        fprintf(stderr, "%s is already running\n", PANEL_NAMESPACE);
        return 0;
    }

    DEBUG_LOG("gtk_init");
    gtk_init(&argc, &argv);
    DEBUG_LOG("loading css");
    load_css();
    load_scaled_css();
    GdkDisplay *display = gdk_display_get_default();
    int monitor_count = display
        ? gdk_display_get_n_monitors(display) : 0;
    if (monitor_count <= 0) {
        fprintf(stderr, "power-panel: no monitors reported by GDK\n");
        return 1;
    }
    panel_surfaces = g_ptr_array_new_with_free_func(g_free);
    DEBUG_LOG("creating %d monitor-targeted layer surfaces", monitor_count);
    for (int i = 0; i < monitor_count; i++) {
        GdkMonitor *monitor = gdk_display_get_monitor(display, i);
        if (!monitor) {
            continue;
        }
        PanelSurface *surface = g_new0(PanelSurface, 1);
        surface->monitor = monitor;
        surface->monitor_index = i;
        surface->panel_w = PANEL_WIDTH;
        surface->panel_h = PANEL_HEIGHT;
        update_surface_geometry(surface);
        g_ptr_array_add(panel_surfaces, surface);
        create_window(surface);
    }
    if (panel_surfaces->len == 0) {
        fprintf(stderr, "power-panel: failed to create monitor surfaces\n");
        return 1;
    }

#ifdef POWER_PANEL_TEST
    if (self_test) {
        DEBUG_LOG("scheduling self-test");
        g_timeout_add(200, run_self_test, NULL);
    } else
#endif
    {
        g_timeout_add(POLL_INTERVAL_MS, poll_cursor, NULL);
    }

    DEBUG_LOG("entering gtk_main");
    gtk_main();
    g_ptr_array_free(panel_surfaces, TRUE);
    return 0;
}
