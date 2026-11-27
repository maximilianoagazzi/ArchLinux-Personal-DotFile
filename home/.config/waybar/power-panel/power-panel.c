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

static GtkWidget *window;
static GtkWidget *revealer;
static GtkWidget *panel_frame;
static GtkWidget *panel_box;
static GtkWidget *buttons[ACTION_COUNT];

static int screen_width = 1280;
static int screen_height = 720;
static int bar_height;
static int popup_yoffset;
static int power_panel_inset;
static gboolean popup_at_bottom;
static int panel_x;
static int panel_y;
static int panel_w = PANEL_WIDTH;
static int panel_h = PANEL_HEIGHT;

static gboolean panel_visible;
static gboolean panel_closing;
static gboolean suppress_power_zone;
static guint leave_timer;
static guint close_timer;
static PendingClick pending_click;
#ifdef POWER_PANEL_TEST
static const char *test_log_path;
#endif
static int lock_fd = -1;
static gboolean debug_enabled;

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

static int panel_y_for_position(int height) {
    int y = popup_at_bottom
        ? screen_height - bar_height + power_panel_inset - height - popup_yoffset
        : bar_height - power_panel_inset + popup_yoffset;
    return CLAMP(y, 0, MAX(0, screen_height - height));
}

static int panel_bottom_margin(void) {
    return MAX(0, bar_height - power_panel_inset + popup_yoffset);
}

static gboolean in_power_zone(int x, int y) {
    gboolean in_vertical_zone = popup_at_bottom
        ? y >= screen_height - bar_height && y < screen_height
        : y >= 0 && y < bar_height;
    return in_vertical_zone
        && x >= screen_width - POWER_ZONE_WIDTH && x < screen_width;
}

static gboolean in_panel(int x, int y) {
    return x >= panel_x && x < panel_x + panel_w
        && y >= panel_y && y < panel_y + panel_h;
}

static void refresh_panel_geometry(void) {
    int minimum_width = 0;
    int natural_width = 0;
    int minimum_height = 0;
    int natural_height = 0;

    /*
     * The revealer moves/clips its child while it opens.  Use the final
     * preferred size for hit-testing so hover retention does not depend on
     * the animated frame currently being drawn.
     */
    gtk_widget_get_preferred_width(panel_frame, &minimum_width, &natural_width);
    gtk_widget_get_preferred_height(panel_frame, &minimum_height, &natural_height);
    panel_w = MAX(PANEL_WIDTH, natural_width);
    panel_h = MAX(PANEL_HEIGHT, natural_height);

    int power_center_x = screen_width - POWER_BUTTON_RIGHT_OFFSET
        - POWER_BUTTON_WIDTH / 2;
    panel_x = power_center_x - panel_w / 2;
    if (panel_x < 0) {
        panel_x = 0;
    }
    if (panel_x + panel_w > screen_width) {
        panel_x = screen_width - panel_w;
    }
    panel_y = panel_y_for_position(panel_h);

    if (revealer) {
        gtk_widget_set_margin_start(revealer, panel_x);
        gtk_widget_set_margin_end(revealer, 0);
        gtk_widget_set_valign(revealer,
            popup_at_bottom ? GTK_ALIGN_END : GTK_ALIGN_START);
        gtk_widget_set_margin_top(revealer, popup_at_bottom ? 0 : panel_y);
        gtk_widget_set_margin_bottom(revealer,
            popup_at_bottom ? panel_bottom_margin() : 0);
    }
    DEBUG_LOG("panel geometry x=%d y=%d w=%d h=%d (power center x=%d)",
              panel_x, panel_y, panel_w, panel_h, power_center_x);
}

static void begin_reveal(void) {
    if (!panel_visible || panel_closing) {
        return;
    }
    gtk_revealer_set_transition_duration(GTK_REVEALER(revealer), OPEN_ANIM_MS);
    gtk_revealer_set_reveal_child(GTK_REVEALER(revealer), TRUE);
    DEBUG_LOG("reveal opening (%d ms)", OPEN_ANIM_MS);
}

static void cancel_close_animation(void) {
    if (close_timer) {
        g_source_remove(close_timer);
        close_timer = 0;
    }
    if (panel_closing) {
        panel_closing = FALSE;
        DEBUG_LOG("close cancelled");
        begin_reveal();
    }
}

static void hide_panel_now(void) {
    if (leave_timer) {
        g_source_remove(leave_timer);
        leave_timer = 0;
    }
    if (close_timer) {
        g_source_remove(close_timer);
        close_timer = 0;
    }
    pending_click = PENDING_NONE;
    panel_closing = FALSE;
    if (panel_visible) {
        gtk_revealer_set_reveal_child(GTK_REVEALER(revealer), FALSE);
        gtk_widget_hide(window);
        panel_visible = FALSE;
        DEBUG_LOG("panel hidden immediately");
    }
}

static gboolean finish_close_callback(gpointer data) {
    (void)data;
    close_timer = 0;
    if (panel_visible && panel_closing) {
        gtk_widget_hide(window);
        panel_visible = FALSE;
        panel_closing = FALSE;
        pending_click = PENDING_NONE;
        DEBUG_LOG("panel hidden after close animation");
    }
    return G_SOURCE_REMOVE;
}

static void start_close_animation(void) {
    if (!panel_visible || panel_closing) {
        return;
    }
    if (leave_timer) {
        g_source_remove(leave_timer);
        leave_timer = 0;
    }
    pending_click = PENDING_NONE;
    panel_closing = TRUE;
    if (close_timer) {
        g_source_remove(close_timer);
    }
    gtk_revealer_set_transition_duration(GTK_REVEALER(revealer), CLOSE_ANIM_MS);
    gtk_revealer_set_reveal_child(GTK_REVEALER(revealer), FALSE);
    close_timer = g_timeout_add(CLOSE_ANIM_MS + CLOSE_FINISH_SLACK_MS,
                                finish_close_callback, NULL);
    DEBUG_LOG("close animation started (%d ms)", CLOSE_ANIM_MS);
}

static void show_panel(void) {
    if (panel_visible) {
        if (panel_closing) {
            cancel_close_animation();
        }
        pending_click = PENDING_NONE;
        return;
    }

    pending_click = PENDING_NONE;
    panel_closing = FALSE;
    gtk_revealer_set_reveal_child(GTK_REVEALER(revealer), FALSE);
    panel_visible = TRUE;
    gtk_widget_show_all(window);
    refresh_panel_geometry();
    DEBUG_LOG("panel mapped, reveal starts on map");
}

static gboolean hide_timer_callback(gpointer data) {
    (void)data;
    leave_timer = 0;
    if (panel_visible) {
        start_close_animation();
    }
    return G_SOURCE_REMOVE;
}

static gboolean poll_cursor(gpointer data) {
    (void)data;
    int x = 0;
    int y = 0;

    if (!read_cursor_position(&x, &y)) {
        /* Hide rather than leave a full-screen input surface stuck open. */
        if (panel_visible && !panel_closing && !leave_timer) {
            leave_timer = g_timeout_add(HIDE_DELAY_MS, hide_timer_callback, NULL);
        }
        return G_SOURCE_CONTINUE;
    }

    if (!panel_visible) {
        if (!in_power_zone(x, y)) {
            suppress_power_zone = FALSE;
        }
        if (!suppress_power_zone && in_power_zone(x, y)) {
            show_panel();
        }
        return G_SOURCE_CONTINUE;
    }

    if (panel_closing) {
        /*
         * If the pointer comes back while the panel is sliding away, cancel
         * the close and reopen it instead of leaving a mostly-closed panel.
         */
        if (in_power_zone(x, y) || in_panel(x, y)) {
            cancel_close_animation();
        }
        return G_SOURCE_CONTINUE;
    }

    if (in_power_zone(x, y) || in_panel(x, y)) {
        if (leave_timer) {
            g_source_remove(leave_timer);
            leave_timer = 0;
        }
    } else if (!leave_timer) {
        leave_timer = g_timeout_add(HIDE_DELAY_MS, hide_timer_callback, NULL);
    }

    return G_SOURCE_CONTINUE;
}

/*
 * A click outside the panel is consumed by the full-screen layer surface.
 * It is dismissed on release so the release cannot reach a window below.
 * A click on the power-button zone keeps the old Waybar action (wlogout).
 */
static gboolean click_press_at(double x, double y) {
    if (!panel_visible) {
        return FALSE;
    }
    if (in_panel((int)x, (int)y)) {
        return FALSE;
    }
    if (leave_timer) {
        g_source_remove(leave_timer);
        leave_timer = 0;
    }
    pending_click = in_power_zone((int)x, (int)y)
        ? PENDING_POWER : PENDING_DISMISS;
    return TRUE;
}

static gboolean click_release_at(double x, double y) {
    if (!panel_visible) {
        return FALSE;
    }

    if (pending_click == PENDING_NONE) {
        /*
         * The press may have reached Waybar just before the overlay mapped.
         * Do not lose the power-button click in that small race window.
         */
        if (in_power_zone((int)x, (int)y)) {
            suppress_power_zone = TRUE;
            hide_panel_now();
            open_wlogout();
            return TRUE;
        }
        return FALSE;
    }

    PendingClick pending = pending_click;
    pending_click = PENDING_NONE;

    if (pending == PENDING_POWER && in_power_zone((int)x, (int)y)) {
        suppress_power_zone = TRUE;
        hide_panel_now();
        open_wlogout();
    } else {
        start_close_animation();
    }
    return TRUE;
}

static gboolean on_window_button_press(GtkWidget *widget, GdkEventButton *event,
                                       gpointer data) {
    (void)widget;
    (void)data;
    return click_press_at(event->x, event->y);
}

static gboolean on_window_button_release(GtkWidget *widget, GdkEventButton *event,
                                         gpointer data) {
    (void)widget;
    (void)data;
    return click_release_at(event->x, event->y);
}

static void on_action_clicked(GtkButton *button, gpointer data) {
    (void)button;
    PanelAction action = (PanelAction)GPOINTER_TO_INT(data);
    hide_panel_now();
    perform_action(action);
}

static GtkWidget *create_action_button(PanelAction action) {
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

    g_signal_connect(button, "clicked", G_CALLBACK(on_action_clicked),
                     GINT_TO_POINTER(action));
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
            GTK_STYLE_PROVIDER_PRIORITY_APPLICATION);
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
            GTK_STYLE_PROVIDER_PRIORITY_APPLICATION + 1);
    }

    g_object_unref(provider);
    g_free(css);
}

static void on_window_map(GtkWidget *widget, gpointer data) {
    (void)widget;
    (void)data;
    DEBUG_LOG("window mapped");
    refresh_panel_geometry();
    begin_reveal();
}

static void create_window(void) {
    DEBUG_LOG("create_window start");
    GdkDisplay *display = gdk_display_get_default();
    GdkMonitor *monitor = gdk_display_get_primary_monitor(display);
    if (!monitor) {
        monitor = gdk_display_get_monitor(display, 0);
    }
    GdkRectangle geometry = { 0 };
    if (monitor) {
        gdk_monitor_get_geometry(monitor, &geometry);
    }
    if (geometry.width > 0) {
        screen_width = geometry.width;
        screen_height = geometry.height;
    }
    panel_x = screen_width - POWER_BUTTON_RIGHT_OFFSET
        - POWER_BUTTON_WIDTH / 2 - panel_w / 2;
    if (panel_x < 0) {
        panel_x = 0;
    }
    if (panel_x + panel_w > screen_width) {
        panel_x = screen_width - panel_w;
    }
    panel_y = panel_y_for_position(panel_h);

    DEBUG_LOG("screen %dx%d, creating window", screen_width, screen_height);
    window = gtk_window_new(GTK_WINDOW_TOPLEVEL);
    gtk_widget_set_name(window, "power-panel-window");
    gtk_window_set_decorated(GTK_WINDOW(window), FALSE);
    gtk_window_set_resizable(GTK_WINDOW(window), FALSE);
    gtk_window_set_skip_taskbar_hint(GTK_WINDOW(window), TRUE);
    gtk_window_set_skip_pager_hint(GTK_WINDOW(window), TRUE);
    gtk_window_set_accept_focus(GTK_WINDOW(window), FALSE);
    gtk_window_set_focus_on_map(GTK_WINDOW(window), FALSE);
    gtk_window_set_default_size(GTK_WINDOW(window), screen_width, screen_height);

    GdkScreen *screen = gtk_widget_get_screen(window);
    GdkVisual *visual = gdk_screen_get_rgba_visual(screen);
    if (visual) {
        gtk_widget_set_visual(window, visual);
    }
    gtk_widget_set_app_paintable(window, TRUE);

    DEBUG_LOG("initializing layer shell");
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
                                GTK_LAYER_SHELL_KEYBOARD_MODE_NONE);

    gtk_widget_add_events(window, GDK_BUTTON_PRESS_MASK | GDK_BUTTON_RELEASE_MASK);
    g_signal_connect(window, "button-press-event",
                     G_CALLBACK(on_window_button_press), NULL);
    g_signal_connect(window, "button-release-event",
                     G_CALLBACK(on_window_button_release), NULL);
    g_signal_connect(window, "map", G_CALLBACK(on_window_map), NULL);

    GtkWidget *overlay = gtk_overlay_new();
    gtk_container_add(GTK_CONTAINER(window), overlay);

    GtkWidget *base = gtk_box_new(GTK_ORIENTATION_VERTICAL, 0);
    gtk_container_add(GTK_CONTAINER(overlay), base);

    revealer = gtk_revealer_new();
    gtk_revealer_set_transition_type(GTK_REVEALER(revealer), popup_at_bottom
        ? GTK_REVEALER_TRANSITION_TYPE_SLIDE_UP
        : GTK_REVEALER_TRANSITION_TYPE_SLIDE_DOWN);
    gtk_revealer_set_transition_duration(GTK_REVEALER(revealer), OPEN_ANIM_MS);
    gtk_revealer_set_reveal_child(GTK_REVEALER(revealer), FALSE);
    gtk_widget_set_halign(revealer, GTK_ALIGN_START);
    gtk_widget_set_valign(revealer,
        popup_at_bottom ? GTK_ALIGN_END : GTK_ALIGN_START);
    gtk_widget_set_margin_start(revealer, panel_x);
    gtk_widget_set_margin_end(revealer, 0);
    gtk_widget_set_margin_top(revealer, popup_at_bottom ? 0 : panel_y);
    gtk_widget_set_margin_bottom(revealer,
        popup_at_bottom ? panel_bottom_margin() : 0);
    gtk_widget_set_size_request(revealer, PANEL_WIDTH, -1);
    gtk_overlay_add_overlay(GTK_OVERLAY(overlay), revealer);

    panel_frame = gtk_event_box_new();
    gtk_event_box_set_visible_window(GTK_EVENT_BOX(panel_frame), TRUE);
    gtk_widget_set_name(panel_frame, "power-panel-surface");
    gtk_widget_set_size_request(panel_frame, PANEL_WIDTH, -1);
    gtk_widget_set_halign(panel_frame, GTK_ALIGN_FILL);
    gtk_widget_set_valign(panel_frame, GTK_ALIGN_FILL);
    gtk_container_add(GTK_CONTAINER(revealer), panel_frame);

    panel_box = gtk_box_new(GTK_ORIENTATION_VERTICAL, PANEL_BUTTON_SPACING);
    gtk_widget_set_name(panel_box, "power-panel-content");
    gtk_container_set_border_width(GTK_CONTAINER(panel_box), PANEL_CONTENT_MARGIN);
    gtk_container_add(GTK_CONTAINER(panel_frame), panel_box);

    for (int i = 0; i < ACTION_COUNT; i++) {
        buttons[i] = create_action_button((PanelAction)i);
        gtk_box_pack_start(GTK_BOX(panel_box), buttons[i], FALSE, FALSE, 0);
    }

    gtk_widget_hide(window);
    DEBUG_LOG("create_window done");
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

    for (int i = 0; i < ACTION_COUNT; i++) {
        show_panel();
        g_signal_emit_by_name(buttons[i], "clicked");
    }

    show_panel();
    click_press_at(screen_width - 10, 18);
    click_release_at(screen_width - 10, 18);

    show_panel();
    click_press_at(200, 300);
    click_release_at(200, 300);

    hide_panel_now();
    g_print("self-test finished, panel_visible=%d\n", panel_visible);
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
    DEBUG_LOG("creating window");
    create_window();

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
    return 0;
}
