/*
 * Modal context menu for the customized Wofi Apps grid. The fullscreen
 * gtk-layer-shell surface is transparent; only the custom-styled menu is visible.
 */
#include <gtk/gtk.h>
#include <gtk-layer-shell.h>
#include <glib/gstdio.h>
#include <glib-unix.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/types.h>
#include <unistd.h>

#define MENU_ARM_DISTANCE 4.0
#define DESKTOP_MENU_MIN_WIDTH 184
#define DESKTOP_MENU_MIN_HEIGHT 86

typedef struct {
    const char *label;
    const char *action;
    GtkWidget *event_box;
    GtkWidget *label_widget;
    gboolean enabled;
} Item;

static GtkWidget *window;
static GtkWidget *fixed;
static GtkWidget *menu_box;
static Item items[4];
static const int item_count = 4;
static gboolean finished = FALSE;
static gboolean cleanup_done = FALSE;
static gboolean hover_armed = FALSE;
static double arm_x = 0.0;
static double arm_y = 0.0;
static int selected = -1;
static char *state_path;
static char *dismissed_path;
static GdkRectangle monitor_geometry;
static int requested_x;
static int requested_y;
static GdkRectangle wofi_geometry;
static int menu_root_x;
static int menu_root_y;
static gboolean have_x = FALSE;
static gboolean have_y = FALSE;
static gboolean have_wofi_geometry = FALSE;
static gboolean allow_uninstall = FALSE;
static gchar *favorite_desktop_id;
static gboolean favorite_is_set = FALSE;
static gboolean favorite_state_valid = FALSE;

static char *runtime_path(const char *suffix) {
    const char *runtime = g_get_user_runtime_dir();
    if (runtime == NULL || *runtime == '\0') {
        runtime = "/tmp";
    }
    return g_strdup_printf("%s/wofi-apps-context-menu-%u.%s", runtime,
                           (unsigned int) getuid(), suffix);
}

static void write_opening_state(void) {
    if (state_path == NULL) {
        return;
    }
    char *content = g_strdup_printf("pid=%d\nopening=1\nheartbeat=%" G_GINT64_FORMAT "\n",
                                    (int) getpid(), g_get_real_time() / 1000);
    GError *error = NULL;
    if (!g_file_set_contents(state_path, content, -1, &error)) {
        fprintf(stderr, "wofi-apps-context-menu: could not publish opening state: %s\n",
                error != NULL ? error->message : "unknown error");
        g_clear_error(&error);
    } else {
        g_chmod(state_path, 0600);
    }
    g_free(content);
}

static void write_state(void) {
    if (state_path == NULL || menu_box == NULL) {
        return;
    }
    GtkAllocation alloc;
    gtk_widget_get_allocation(menu_box, &alloc);
    char *content = g_strdup_printf(
        "pid=%d\nx=%d\ny=%d\nw=%d\nh=%d\nopening=0\nheartbeat=%" G_GINT64_FORMAT "\n",
        (int) getpid(), menu_root_x, menu_root_y, alloc.width, alloc.height,
        g_get_real_time() / 1000);
    GError *error = NULL;
    if (!g_file_set_contents(state_path, content, -1, &error)) {
        fprintf(stderr, "wofi-apps-context-menu: could not write state: %s\n",
                error != NULL ? error->message : "unknown error");
        g_clear_error(&error);
    } else {
        g_chmod(state_path, 0600);
    }
    g_free(content);
}

static void write_dismissed(void) {
    if (dismissed_path == NULL) {
        return;
    }
    gint64 now_ms = g_get_real_time() / 1000;
    char *content = g_strdup_printf("%" G_GINT64_FORMAT "\n", now_ms);
    GError *error = NULL;
    if (!g_file_set_contents(dismissed_path, content, -1, &error)) {
        g_clear_error(&error);
    } else {
        g_chmod(dismissed_path, 0600);
    }
    g_free(content);
}

static void cleanup_state(void) {
    if (cleanup_done) {
        return;
    }
    cleanup_done = TRUE;
    if (state_path != NULL) {
        unlink(state_path);
    }
    write_dismissed();
}

static void finish(const char *action) {
    if (finished) {
        return;
    }
    finished = TRUE;
    printf("%s\n", action);
    fflush(stdout);
    cleanup_state();
    gtk_main_quit();
}

static gboolean on_terminate(gpointer data) {
    (void) data;
    finish("dismiss");
    return G_SOURCE_REMOVE;
}

static void clear_hover(void) {
    for (int i = 0; i < item_count; ++i) {
        if (items[i].event_box != NULL) {
            gtk_style_context_remove_class(
                gtk_widget_get_style_context(items[i].event_box), "context-hover");
        }
    }
    selected = -1;
}

static void set_hover(int index) {
    if (index < 0 || index >= item_count || !items[index].enabled) {
        clear_hover();
        return;
    }
    if (selected == index) {
        return;
    }
    for (int i = 0; i < item_count; ++i) {
        gtk_style_context_remove_class(
            gtk_widget_get_style_context(items[i].event_box), "context-hover");
    }
    selected = index;
    gtk_style_context_add_class(
        gtk_widget_get_style_context(items[index].event_box), "context-hover");
}

static int item_at_root(double x, double y) {
    for (int i = 0; i < item_count; ++i) {
        if (!items[i].enabled) {
            continue;
        }
        GtkAllocation alloc;
        gtk_widget_get_allocation(items[i].event_box, &alloc);
        gint root_x = 0, root_y = 0;
        gtk_widget_translate_coordinates(items[i].event_box, window, 0, 0,
                                         &root_x, &root_y);
        /* Event and translated widget coordinates are local to this layer. */
        double left = root_x;
        double top = root_y;
        if (x >= left && x < left + alloc.width
                && y >= top && y < top + alloc.height) {
            return i;
        }
    }
    return -1;
}

static gboolean point_in_any_item(double x, double y) {
    for (int i = 0; i < item_count; ++i) {
        GtkAllocation alloc;
        gtk_widget_get_allocation(items[i].event_box, &alloc);
        gint root_x = 0, root_y = 0;
        gtk_widget_translate_coordinates(items[i].event_box, window, 0, 0,
                                         &root_x, &root_y);
        /* Event and translated widget coordinates are local to this layer. */
        double left = root_x;
        double top = root_y;
        if (x >= left && x < left + alloc.width
                && y >= top && y < top + alloc.height) {
            return TRUE;
        }
    }
    return FALSE;
}

static gboolean menu_inside(double x, double y) {
    return point_in_any_item(x, y);
}

static void move_selection(int direction) {
    for (int step = 0; step < item_count; ++step) {
        int next = selected;
        if (next < 0) {
            next = direction > 0 ? -1 : 0;
        }
        next = (next + direction + item_count) % item_count;
        if (items[next].enabled) {
            set_hover(next);
            return;
        }
        selected = next;
    }
    clear_hover();
}

static gboolean on_window_key(GtkWidget *widget, GdkEventKey *event, gpointer data) {
    (void) widget;
    (void) data;
    if (event->keyval == GDK_KEY_Escape) {
        finish("dismiss");
        return TRUE;
    }
    if (event->keyval == GDK_KEY_Down || event->keyval == GDK_KEY_Right) {
        hover_armed = TRUE;
        move_selection(1);
        return TRUE;
    }
    if (event->keyval == GDK_KEY_Up || event->keyval == GDK_KEY_Left) {
        hover_armed = TRUE;
        move_selection(-1);
        return TRUE;
    }
    if (event->keyval == GDK_KEY_Return || event->keyval == GDK_KEY_KP_Enter
            || event->keyval == GDK_KEY_space) {
        if (selected < 0) {
            hover_armed = TRUE;
            move_selection(1);
        }
        if (selected >= 0) {
            finish(items[selected].action);
        }
        return TRUE;
    }
    return FALSE;
}

static gboolean on_window_press(GtkWidget *widget, GdkEventButton *event, gpointer data) {
    (void) widget;
    (void) data;
    if (event->button != 1 && event->button != 3) {
        return TRUE;
    }
    if (!menu_inside(event->x_root, event->y_root)) {
        /* GDK event coordinates are layer-local; Wofi's geometry is global. */
        double global_x = event->x_root + monitor_geometry.x;
        double global_y = event->y_root + monitor_geometry.y;
        gboolean inside_wofi = have_wofi_geometry
            && global_x >= wofi_geometry.x
            && global_x < wofi_geometry.x + wofi_geometry.width
            && global_y >= wofi_geometry.y
            && global_y < wofi_geometry.y + wofi_geometry.height;
        finish(inside_wofi ? "dismiss" : "dismiss-all");
    }
    return TRUE;
}

static gboolean on_window_release(GtkWidget *widget, GdkEventButton *event, gpointer data) {
    (void) widget;
    (void) data;
    if (event->button == 3) {
        return TRUE;
    }
    return FALSE;
}

static gboolean on_item_press(GtkWidget *widget, GdkEventButton *event, gpointer data) {
    (void) widget;
    (void) data;
    if (event->button == 3) {
        return TRUE;
    }
    return FALSE;
}

static gboolean on_item_release(GtkWidget *widget, GdkEventButton *event, gpointer data) {
    (void) widget;
    (void) data;
    if (event->button != 1 && event->button != 3) {
        return TRUE;
    }
    finish((const char *) data);
    return TRUE;
}

static gboolean on_item_enter(GtkWidget *widget, GdkEventCrossing *event, gpointer data) {
    (void) widget;
    (void) event;
    (void) data;
    return !hover_armed;
}

static gboolean on_window_motion(GtkWidget *widget, GdkEventMotion *event, gpointer data) {
    (void) widget;
    (void) data;
    if (finished) {
        return FALSE;
    }
    if (!hover_armed) {
        double dx = event->x_root - arm_x;
        double dy = event->y_root - arm_y;
        if (dx * dx + dy * dy < MENU_ARM_DISTANCE * MENU_ARM_DISTANCE) {
            return FALSE;
        }
        hover_armed = TRUE;
    }
    set_hover(item_at_root(event->x_root, event->y_root));
    return FALSE;
}

static gboolean on_window_leave(GtkWidget *widget, GdkEventCrossing *event, gpointer data) {
    (void) widget;
    (void) event;
    (void) data;
    clear_hover();
    return FALSE;
}

static gboolean write_state_idle(gpointer data) {
    (void) data;
    write_state();
    return G_SOURCE_REMOVE;
}

static gboolean heartbeat_state(gpointer data) {
    (void) data;
    if (!finished) {
        write_state();
        return G_SOURCE_CONTINUE;
    }
    return G_SOURCE_REMOVE;
}

static const char *fallback_css =
        "window, #context-root, #context-fixed { background-color: transparent; background-image: none; }\n"
        "#wofi-apps-context-menu {\n"
        "  background-color: rgba(30,30,46,0.91);\n"
        "  border: none; border-radius: 12px; padding: 4px;\n"
        "  box-shadow: none;\n"
        "}\n"
        "menuitem#apps-context-item {\n"
        "  color: #cdd6f4; font-family: \"Adwaita Sans\"; font-size: 11.7px; font-weight: 400;\n"
        "  padding: 5px 9px; margin: 0;\n"
        "  border: none; border-radius: 8px; background-color: transparent;\n"
        "}\n"
        "menuitem#apps-context-item.context-hover, menuitem#apps-context-item:hover {\n"
        "  background-color: rgba(49,50,68,0.91); color: #cdd6f4;\n"
        "}\n"
        "menuitem#apps-context-item:disabled { color: #7f849c; background-color: transparent; }\n";

static void css_parse_error(GtkCssProvider *provider, GtkCssSection *section,
                            const GError *error, gpointer data) {
    (void) provider;
    (void) section;
    (void) error;
    *(gboolean *) data = TRUE;
}

static void load_css(void) {
    GtkCssProvider *provider = gtk_css_provider_new();
    gboolean invalid = FALSE;
    char *path = g_build_filename(g_get_user_config_dir(), "wofi-apps",
                                  "context-menu.css", NULL);
    gulong parse_handler = g_signal_connect(
        provider, "parsing-error", G_CALLBACK(css_parse_error), &invalid);
    GError *error = NULL;
    gboolean loaded = gtk_css_provider_load_from_path(provider, path, &error);
    g_signal_handler_disconnect(provider, parse_handler);
    if (!loaded || invalid) {
        if (error != NULL) {
            fprintf(stderr, "wofi-apps-context-menu: CSS externo inválido/no disponible (%s); usando fallback embebido\n", error->message);
        } else if (invalid) {
            fprintf(stderr, "wofi-apps-context-menu: CSS externo inválido; usando fallback embebido\n");
        }
        g_clear_error(&error);
        g_object_unref(provider);
        provider = gtk_css_provider_new();
        gtk_css_provider_load_from_data(provider, fallback_css, -1, NULL);
    }
    g_free(path);
    gtk_style_context_add_provider_for_screen(gdk_screen_get_default(),
        GTK_STYLE_PROVIDER(provider), GTK_STYLE_PROVIDER_PRIORITY_APPLICATION);
    g_object_unref(provider);
}

static void position_menu(void) {
    GtkRequisition minimum;
    GtkRequisition natural;
    gtk_widget_get_preferred_size(menu_box, &minimum, &natural);
    int width = MAX(natural.width, DESKTOP_MENU_MIN_WIDTH);
    int height = MAX(natural.height, DESKTOP_MENU_MIN_HEIGHT);
    int root_x = requested_x;
    int root_y = requested_y;
    const int edge_margin = 4;
    if (root_x + width > monitor_geometry.x + monitor_geometry.width - edge_margin) {
        root_x = monitor_geometry.x + monitor_geometry.width - width - edge_margin;
    }
    if (root_y + height > monitor_geometry.y + monitor_geometry.height - edge_margin) {
        root_y = monitor_geometry.y + monitor_geometry.height - height - edge_margin;
    }
    if (root_x < monitor_geometry.x + edge_margin) {
        root_x = monitor_geometry.x + edge_margin;
    }
    if (root_y < monitor_geometry.y + edge_margin) {
        root_y = monitor_geometry.y + edge_margin;
    }
    menu_root_x = root_x;
    menu_root_y = root_y;
    int local_x = root_x - monitor_geometry.x;
    int local_y = root_y - monitor_geometry.y;
    gtk_fixed_move(GTK_FIXED(fixed), menu_box, local_x, local_y);
    gtk_widget_set_size_request(menu_box, width, height);
}

static gboolean open_menu(gpointer data) {
    (void) data;
    hover_armed = FALSE;
    clear_hover();
    position_menu();
    g_timeout_add(50, write_state_idle, NULL);
    return G_SOURCE_REMOVE;
}

static GtkWidget *make_item(Item *item) {
    item->event_box = gtk_menu_item_new_with_label(item->label);
    gtk_widget_set_sensitive(item->event_box, item->enabled);
    gtk_widget_set_name(item->event_box, "apps-context-item");
    GtkWidget *label = gtk_bin_get_child(GTK_BIN(item->event_box));
    if (GTK_IS_LABEL(label)) {
        gtk_label_set_xalign(GTK_LABEL(label), 0.0);
        gtk_widget_set_halign(label, GTK_ALIGN_FILL);
        /* A GtkMenu normally reserves a 16px leading gutter for indicators.
         * Its GtkMenuItem in our box has no menu-shell toggle column, so retain
         * that blank gutter without drawing a mark or submenu arrow. */
        gtk_widget_set_margin_start(label, 22);
    }
    item->label_widget = label;
    gtk_widget_add_events(item->event_box,
        GDK_BUTTON_PRESS_MASK | GDK_BUTTON_RELEASE_MASK
        | GDK_ENTER_NOTIFY_MASK | GDK_LEAVE_NOTIFY_MASK);
    g_signal_connect(item->event_box, "button-press-event",
                     G_CALLBACK(on_item_press), NULL);
    g_signal_connect(item->event_box, "button-release-event",
                     G_CALLBACK(on_item_release), (gpointer) item->action);
    g_signal_connect(item->event_box, "enter-notify-event",
                     G_CALLBACK(on_item_enter), NULL);
    return item->event_box;
}

int main(int argc, char **argv) {
    gtk_init(&argc, &argv);
    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--x") == 0 && i + 1 < argc) {
            requested_x = (int) g_ascii_strtoll(argv[++i], NULL, 10);
            have_x = TRUE;
        } else if (strcmp(argv[i], "--y") == 0 && i + 1 < argc) {
            requested_y = (int) g_ascii_strtoll(argv[++i], NULL, 10);
            have_y = TRUE;
        } else if (strcmp(argv[i], "--wofi-x") == 0 && i + 1 < argc) {
            wofi_geometry.x = (int) g_ascii_strtoll(argv[++i], NULL, 10);
        } else if (strcmp(argv[i], "--wofi-y") == 0 && i + 1 < argc) {
            wofi_geometry.y = (int) g_ascii_strtoll(argv[++i], NULL, 10);
        } else if (strcmp(argv[i], "--wofi-w") == 0 && i + 1 < argc) {
            wofi_geometry.width = (int) g_ascii_strtoll(argv[++i], NULL, 10);
        } else if (strcmp(argv[i], "--wofi-h") == 0 && i + 1 < argc) {
            wofi_geometry.height = (int) g_ascii_strtoll(argv[++i], NULL, 10);
            have_wofi_geometry = TRUE;
        }
    }
    if (!have_x || !have_y) {
        fprintf(stderr, "uso: %s --x X --y Y --wofi-x X --wofi-y Y --wofi-w W --wofi-h H\n", argv[0]);
        return 2;
    }
    g_set_prgname("wofi-apps-context-menu");
    pid_t parent_pid = getppid();
    if (prctl(PR_SET_PDEATHSIG, SIGTERM) != 0 || getppid() != parent_pid || parent_pid == 1) {
        return 1;
    }
    state_path = runtime_path("state");
    dismissed_path = runtime_path("dismissed");
    unlink(dismissed_path);
    atexit(cleanup_state);
    write_opening_state();

    const char *favorite_state = NULL;
    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--allow-uninstall") == 0) {
            allow_uninstall = TRUE;
        } else if (strcmp(argv[i], "--desktop-id") == 0 && i + 1 < argc) {
            g_free(favorite_desktop_id);
            favorite_desktop_id = g_strdup(argv[++i]);
        } else if (strcmp(argv[i], "--favorite-state") == 0 && i + 1 < argc) {
            favorite_state = argv[++i];
        }
    }

    favorite_state_valid = favorite_desktop_id != NULL
        && *favorite_desktop_id != '\0'
        && (g_strcmp0(favorite_state, "yes") == 0
            || g_strcmp0(favorite_state, "no") == 0);
    favorite_is_set = g_strcmp0(favorite_state, "yes") == 0;
    items[0] = (Item){"Abrir", "open", NULL, NULL, TRUE};
    items[1] = (Item){
        favorite_is_set ? "Quitar de favoritas" : "Añadir a favoritas",
        "favorite", NULL, NULL, favorite_state_valid
    };
    items[2] = (Item){"Añadir al escritorio", "add", NULL, NULL, TRUE};
    items[3] = (Item){"Desinstalar", "uninstall", NULL, NULL, allow_uninstall};

    GdkDisplay *display = gdk_display_get_default();
    GdkMonitor *monitor = gdk_display_get_monitor_at_point(display, requested_x, requested_y);
    if (monitor == NULL) {
        fprintf(stderr, "wofi-apps-context-menu: no monitor at cursor position\n");
        return 1;
    }
    gdk_monitor_get_geometry(monitor, &monitor_geometry);
    arm_x = requested_x - monitor_geometry.x;
    arm_y = requested_y - monitor_geometry.y;
    window = gtk_window_new(GTK_WINDOW_TOPLEVEL);
    gtk_window_set_decorated(GTK_WINDOW(window), FALSE);
    gtk_window_set_resizable(GTK_WINDOW(window), FALSE);
    gtk_window_set_skip_taskbar_hint(GTK_WINDOW(window), TRUE);
    gtk_window_set_skip_pager_hint(GTK_WINDOW(window), TRUE);
    gtk_widget_set_name(window, "context-root");
    gtk_layer_init_for_window(GTK_WINDOW(window));
    gtk_layer_set_monitor(GTK_WINDOW(window), monitor);
    gtk_layer_set_namespace(GTK_WINDOW(window), "wofi");
    gtk_layer_set_layer(GTK_WINDOW(window), GTK_LAYER_SHELL_LAYER_OVERLAY);
    gtk_layer_set_anchor(GTK_WINDOW(window), GTK_LAYER_SHELL_EDGE_LEFT, TRUE);
    gtk_layer_set_anchor(GTK_WINDOW(window), GTK_LAYER_SHELL_EDGE_RIGHT, TRUE);
    gtk_layer_set_anchor(GTK_WINDOW(window), GTK_LAYER_SHELL_EDGE_TOP, TRUE);
    gtk_layer_set_anchor(GTK_WINDOW(window), GTK_LAYER_SHELL_EDGE_BOTTOM, TRUE);
    gtk_layer_set_exclusive_zone(GTK_WINDOW(window), -1);
    gtk_layer_set_keyboard_mode(GTK_WINDOW(window), GTK_LAYER_SHELL_KEYBOARD_MODE_ON_DEMAND);
    gtk_window_set_accept_focus(GTK_WINDOW(window), TRUE);
    gtk_widget_add_events(window,
        GDK_BUTTON_PRESS_MASK | GDK_BUTTON_RELEASE_MASK | GDK_POINTER_MOTION_MASK
        | GDK_ENTER_NOTIFY_MASK | GDK_LEAVE_NOTIFY_MASK);
    g_signal_connect(window, "key-press-event", G_CALLBACK(on_window_key), NULL);
    g_signal_connect(window, "button-press-event", G_CALLBACK(on_window_press), NULL);
    g_signal_connect(window, "button-release-event", G_CALLBACK(on_window_release), NULL);
    g_signal_connect(window, "motion-notify-event", G_CALLBACK(on_window_motion), NULL);
    g_signal_connect(window, "leave-notify-event", G_CALLBACK(on_window_leave), NULL);
    g_unix_signal_add(SIGTERM, on_terminate, NULL);
    g_unix_signal_add(SIGINT, on_terminate, NULL);

    fixed = gtk_fixed_new();
    gtk_widget_set_name(fixed, "context-fixed");
    gtk_container_add(GTK_CONTAINER(window), fixed);

    gtk_window_set_default_size(GTK_WINDOW(window),
                                monitor_geometry.width, monitor_geometry.height);
    gtk_widget_show_all(window);
    load_css();

    menu_box = gtk_box_new(GTK_ORIENTATION_VERTICAL, 0);
    gtk_widget_set_name(menu_box, "wofi-apps-context-menu");
    gtk_widget_set_halign(menu_box, GTK_ALIGN_START);
    gtk_widget_set_valign(menu_box, GTK_ALIGN_START);
    for (int i = 0; i < item_count; ++i) {
        gtk_box_pack_start(GTK_BOX(menu_box), make_item(&items[i]), TRUE, TRUE, 0);
    }
    gtk_fixed_put(GTK_FIXED(fixed), menu_box, 0, 0);
    gtk_widget_show_all(menu_box);

    g_idle_add(open_menu, NULL);
    g_timeout_add_seconds(1, heartbeat_state, NULL);
    gtk_main();
    cleanup_state();
    g_free(state_path);
    state_path = NULL;
    g_free(dismissed_path);
    dismissed_path = NULL;
    g_free(favorite_desktop_id);
    favorite_desktop_id = NULL;
    return 0;
}
