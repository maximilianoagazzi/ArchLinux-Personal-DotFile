/*
 * desktop-icons — iconos de escritorio para Hyprland/Wayland.
 *
 * Superficie GTK3 + gtk-layer-shell, capa BOTTOM.
 * Fase 4: posiciones persistentes en grilla y arrastre con snap.
 */

#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

#include <glib-unix.h>
#include <glib/gstdio.h>
#include <gio/gdesktopappinfo.h>
#include <gio/gio.h>
#include <gtk/gtk.h>
#include <gtk-layer-shell/gtk-layer-shell.h>

#define APP_NAME "desktop-icons"
#define APP_NAMESPACE "desktop-icons"
#define CELL_MARGIN 12
#define DRAG_THRESHOLD 6
#define DRAG_OPACITY 0.75
#define VIEW_SUBMENU_DELAY_MS 500
#define SUBMENU_ANIM_MS 180
#define SUBMENU_ANIM_FRAME_MS 16
#define MENU_HOVER_ARM_DISTANCE 4.0

typedef enum { PROFILE_SMALL, PROFILE_MEDIUM, PROFILE_LARGE } SizeProfile;

typedef struct {
    int icon_size;
    int cell_width;
    int cell_height;
    int label_size;
} ProfileMetrics;

static const ProfileMetrics profile_metrics[] = {
    [PROFILE_SMALL]  = { 32, 64, 64, 10 },
    [PROFILE_MEDIUM] = { 48, 92, 88, 11 },
    [PROFILE_LARGE]  = { 64, 124, 120, 12 },
};

typedef enum {
    ITEM_DIRECTORY,
    ITEM_DESKTOP,
    ITEM_FILE
} ItemKind;

typedef struct {
    int col;
    int row;
} GridPos;

typedef struct {
    char *path;
    char *filename;      /* nombre crudo dentro de la carpeta de escritorio */
    char *name;          /* nombre visible */
    ItemKind kind;
    GIcon *icon;
    GAppInfo *app_info;
    GtkWidget *cell;
    GtkWidget *image;
    GtkWidget *label;
    int grid_col;
    int grid_row;
} DesktopItem;

typedef struct {
    GtkWidget *window;
    GtkWidget *fixed;
    GtkCssProvider *css;

    GPtrArray *items;
    DesktopItem *selected_item;

    char *desktop_path;
    char *runtime_dir;
    char *lock_path;
    char *pid_path;
    char *startup_lock_path;
    char *hypr_socket_path;
    int lock_fd;
    GFileMonitor *desktop_monitor;
    GFileMonitor *hypr_monitor;
    guint hypr_check_source;
    guint reload_source;
    guint layout_source;
    GtkWidget *active_menu;
    GtkWidget *view_item;
    GtkWidget *hover_item;
    GtkWidget *manual_hover_item;
    GtkWidget *active_submenu;
    guint submenu_delay_source;
    guint submenu_anim_source;
    gint64 submenu_anim_start;
    GdkEvent *view_trigger_event;
    double menu_arm_x;
    double menu_arm_y;
    gboolean menu_hover_armed;
    int last_layout_width;
    int last_layout_height;

    GHashTable *positions;       /* filename crudo -> GridPos */
    char *positions_path;
    char *profile_path;
    SizeProfile profile;
    gboolean positions_need_save;
    int grid_cols;
    int grid_rows;

    DesktopItem *press_item;
    DesktopItem *drag_item;
    double press_root_x;
    double press_root_y;
    int press_cell_x;
    int press_cell_y;
    gboolean suppress_double_click;
} App;

typedef enum {
    MENU_OPEN,
    MENU_RENAME,
    MENU_TRASH,
    MENU_OPEN_TERMINAL,
    MENU_NEW_FOLDER,
    MENU_REFRESH,
    MENU_SET_PROFILE
} MenuAction;

static App *app = NULL;

static void app_cleanup(App *a);
static void free_item(gpointer data);
static void clear_items(App *a);
static void load_items(App *a);
static void layout_items(App *a);
static void schedule_layout(App *a);
static void schedule_reload(App *a);
static void start_desktop_monitor(App *a);
static void show_context_menu(App *a, DesktopItem *item, GdkEventButton *event);
static gboolean load_positions(App *a);
static gboolean save_positions(App *a);
static void assign_positions(App *a, int cols, int rows);
static void migrate_position(App *a, const char *from, const char *to);
static void cancel_submenu_delay(App *a);
static void cancel_submenu_animation(App *a);
static void clear_manual_menu_hover(App *a);

static const ProfileMetrics *metrics_for(const App *a) {
    SizeProfile profile = a ? a->profile : PROFILE_MEDIUM;
    if (profile < PROFILE_SMALL || profile > PROFILE_LARGE)
        profile = PROFILE_MEDIUM;
    return &profile_metrics[profile];
}

static char *get_runtime_dir(void) {
    const char *runtime = g_get_user_runtime_dir();
    char *base = g_build_filename(runtime, APP_NAME, NULL);
    if (g_mkdir_with_parents(base, 0700) != 0) {
        g_printerr("%s: no se pudo crear %s: %s\n", APP_NAME, base, g_strerror(errno));
        g_free(base);
        return NULL;
    }
    return base;
}

static char *hypr_socket_path_for_signature(const char *signature) {
    const char *runtime = g_get_user_runtime_dir();
    char *dir = g_build_filename(runtime, "hypr", signature, NULL);
    char *path = g_build_filename(dir, ".socket.sock", NULL);
    g_free(dir);
    return path;
}

static gboolean read_process_signature(pid_t pid, char **signature) {
    char *path = g_strdup_printf("/proc/%ld/environ", (long)pid);
    char *contents = NULL;
    gsize length = 0;
    gboolean found = FALSE;

    *signature = NULL;
    if (!g_file_get_contents(path, &contents, &length, NULL)) {
        g_free(path);
        return FALSE;
    }
    g_free(path);

    for (gsize i = 0; i < length;) {
        const char *entry = contents + i;
        if (g_str_has_prefix(entry, "HYPRLAND_INSTANCE_SIGNATURE=")) {
            *signature = g_strdup(entry + strlen("HYPRLAND_INSTANCE_SIGNATURE="));
            found = TRUE;
            break;
        }
        i += strlen(entry) + 1;
    }
    g_free(contents);
    return found;
}

static gboolean process_is_our_binary(pid_t pid) {
    char *exe_path = g_strdup_printf("/proc/%ld/exe", (long)pid);
    char *target = g_file_read_link(exe_path, NULL);
    gboolean ours = FALSE;
    if (target) {
        char *base = g_path_get_basename(target);
        ours = g_strcmp0(base, APP_NAME) == 0;
        g_free(base);
    }
    g_free(target);
    g_free(exe_path);
    return ours;
}

static gboolean process_is_dead(pid_t pid) {
    char *stat_path = g_strdup_printf("/proc/%ld/stat", (long)pid);
    char *contents = NULL;
    gsize length = 0;
    gboolean dead = TRUE;
    if (g_file_get_contents(stat_path, &contents, &length, NULL) && length > 2) {
        char *close_paren = strrchr(contents, ')');
        if (close_paren && close_paren[1] == ' ') {
            char state = close_paren[2];
            dead = (state == 'Z') || (state == 'X');
        }
    }
    g_free(contents);
    g_free(stat_path);
    return dead;
}

static void terminate_pid(pid_t pid) {
    if (pid <= 1 || pid == getpid())
        return;

    if (kill(pid, SIGTERM) != 0 && errno != ESRCH)
        return;

    for (int i = 0; i < 40; i++) {
        if (kill(pid, 0) != 0 || process_is_dead(pid))
            return;
        g_usleep(50 * 1000);
    }
    kill(pid, SIGKILL);
}

static void kill_stale_instances(void) {
    GDir *proc = g_dir_open("/proc", 0, NULL);
    if (!proc)
        return;

    const char *entry;
    while ((entry = g_dir_read_name(proc)) != NULL) {
        char *end = NULL;
        long value = strtol(entry, &end, 10);
        if (!end || *end != '\0' || value <= 1 || value == (long)getpid())
            continue;

        pid_t pid = (pid_t)value;
        if (!process_is_our_binary(pid))
            continue;

        char *sig = NULL;
        gboolean kill_it = FALSE;
        if (!read_process_signature(pid, &sig) || !sig) {
            kill_it = TRUE;
        } else if (g_strcmp0(sig, g_getenv("HYPRLAND_INSTANCE_SIGNATURE")) == 0) {
            kill_it = TRUE;
        } else {
            char *other_socket = hypr_socket_path_for_signature(sig);
            if (!g_file_test(other_socket, G_FILE_TEST_EXISTS))
                kill_it = TRUE;
            g_free(other_socket);
        }

        if (kill_it) {
            g_print("%s: reemplazando instancia vieja pid=%ld\n", APP_NAME, (long)pid);
            terminate_pid(pid);
        }
        g_free(sig);
    }
    g_dir_close(proc);
}

static gboolean write_pid_file(const char *path) {
    char *text = g_strdup_printf("%ld\n", (long)getpid());
    gboolean ok = g_file_set_contents(path, text, -1, NULL);
    g_free(text);
    return ok;
}

static gboolean ensure_single_instance(App *a) {
    const char *signature = g_getenv("HYPRLAND_INSTANCE_SIGNATURE");
    if (!signature || !*signature) {
        g_printerr("%s: falta HYPRLAND_INSTANCE_SIGNATURE; no se inicia\n", APP_NAME);
        return FALSE;
    }

    a->runtime_dir = get_runtime_dir();
    if (!a->runtime_dir)
        return FALSE;

    char *startup_name = g_strdup_printf("startup-%s.lock", signature);
    char *instance_name = g_strdup_printf("instance-%s.lock", signature);
    char *pid_name = g_strdup_printf("instance-%s.pid", signature);
    a->startup_lock_path = g_build_filename(a->runtime_dir, startup_name, NULL);
    a->lock_path = g_build_filename(a->runtime_dir, instance_name, NULL);
    a->pid_path = g_build_filename(a->runtime_dir, pid_name, NULL);
    g_free(startup_name);
    g_free(instance_name);
    g_free(pid_name);

    int startup_fd = g_open(a->startup_lock_path, O_CREAT | O_RDWR, 0600);
    if (startup_fd < 0) {
        g_printerr("%s: no se pudo abrir %s: %s\n", APP_NAME, a->startup_lock_path, g_strerror(errno));
        return FALSE;
    }
    if (flock(startup_fd, LOCK_EX) != 0) {
        g_printerr("%s: no se pudo bloquear el arranque: %s\n", APP_NAME, g_strerror(errno));
        close(startup_fd);
        return FALSE;
    }

    kill_stale_instances();

    int lock_fd = g_open(a->lock_path, O_CREAT | O_RDWR, 0600);
    if (lock_fd < 0) {
        g_printerr("%s: no se pudo abrir %s: %s\n", APP_NAME, a->lock_path, g_strerror(errno));
        flock(startup_fd, LOCK_UN);
        close(startup_fd);
        return FALSE;
    }
    if (flock(lock_fd, LOCK_EX | LOCK_NB) != 0) {
        g_printerr("%s: ya hay otra instancia activa para esta sesión de Hyprland\n", APP_NAME);
        close(lock_fd);
        flock(startup_fd, LOCK_UN);
        close(startup_fd);
        return FALSE;
    }
    a->lock_fd = lock_fd;

    if (!write_pid_file(a->pid_path)) {
        g_printerr("%s: no se pudo escribir el pid en %s\n", APP_NAME, a->pid_path);
        flock(lock_fd, LOCK_UN);
        close(lock_fd);
        a->lock_fd = -1;
        flock(startup_fd, LOCK_UN);
        close(startup_fd);
        return FALSE;
    }

    flock(startup_fd, LOCK_UN);
    close(startup_fd);
    return TRUE;
}

static void release_instance(App *a) {
    if (a->pid_path) {
        char *contents = NULL;
        if (g_file_get_contents(a->pid_path, &contents, NULL, NULL)) {
            long pid = strtol(contents, NULL, 10);
            if (pid == (long)getpid())
                g_unlink(a->pid_path);
            g_free(contents);
        }
    }
    if (a->lock_fd >= 0) {
        flock(a->lock_fd, LOCK_UN);
        close(a->lock_fd);
        a->lock_fd = -1;
    }
}

static gboolean on_signal(gpointer data) {
    (void)data;
    gtk_main_quit();
    return G_SOURCE_CONTINUE;
}

static gboolean on_hypr_check(gpointer data) {
    App *a = data;
    if (!g_file_test(a->hypr_socket_path, G_FILE_TEST_EXISTS)) {
        g_print("%s: Hyprland terminó; cerrando\n", APP_NAME);
        gtk_main_quit();
        return G_SOURCE_REMOVE;
    }
    return G_SOURCE_CONTINUE;
}

static void on_hypr_changed(GFileMonitor *monitor, GFile *file, GFile *other_file,
                            GFileMonitorEvent event_type, gpointer data) {
    (void)monitor;
    (void)file;
    (void)other_file;
    App *a = data;
    if (event_type == G_FILE_MONITOR_EVENT_DELETED ||
        event_type == G_FILE_MONITOR_EVENT_MOVED_OUT ||
        event_type == G_FILE_MONITOR_EVENT_RENAMED) {
        if (!g_file_test(a->hypr_socket_path, G_FILE_TEST_EXISTS)) {
            g_print("%s: socket de Hyprland desapareció; cerrando\n", APP_NAME);
            gtk_main_quit();
        }
    }
}

static void start_hypr_monitor(App *a) {
    GFile *socket_file = g_file_new_for_path(a->hypr_socket_path);
    GError *error = NULL;
    a->hypr_monitor = g_file_monitor_file(socket_file, G_FILE_MONITOR_NONE, NULL, &error);
    if (!a->hypr_monitor) {
        g_printerr("%s: no se pudo monitorear Hyprland: %s\n", APP_NAME,
                   error ? error->message : "error desconocido");
        g_clear_error(&error);
    } else {
        g_signal_connect(a->hypr_monitor, "changed", G_CALLBACK(on_hypr_changed), a);
    }
    g_object_unref(socket_file);
    a->hypr_check_source = g_timeout_add_seconds(2, on_hypr_check, a);
}

static GridPos *grid_pos_new(int col, int row) {
    GridPos *pos = g_new(GridPos, 1);
    pos->col = col;
    pos->row = row;
    return pos;
}

static int clamp_int(int value, int min_value, int max_value) {
    if (value < min_value)
        return min_value;
    if (value > max_value)
        return max_value;
    return value;
}

static char *escape_filename(const char *filename) {
    static const char hex[] = "0123456789ABCDEF";
    GString *escaped = g_string_new(NULL);

    for (const unsigned char *p = (const unsigned char *)filename; *p; p++) {
        if (g_ascii_isalnum(*p) || *p == '.' || *p == '_' || *p == '-') {
            g_string_append_c(escaped, (char)*p);
        } else {
            g_string_append_c(escaped, '%');
            g_string_append_c(escaped, hex[*p >> 4]);
            g_string_append_c(escaped, hex[*p & 0x0f]);
        }
    }
    return g_string_free(escaped, FALSE);
}

static char *unescape_filename(const char *text) {
    GString *filename = g_string_new(NULL);

    for (const char *p = text; *p; p++) {
        if (*p == '%') {
            if (!p[1] || !p[2] || !g_ascii_isxdigit(p[1]) || !g_ascii_isxdigit(p[2])) {
                g_string_free(filename, TRUE);
                return NULL;
            }
            int value = (g_ascii_xdigit_value(p[1]) << 4) | g_ascii_xdigit_value(p[2]);
            if (value == 0) {
                g_string_free(filename, TRUE);
                return NULL;
            }
            g_string_append_c(filename, (char)value);
            p += 2;
        } else {
            g_string_append_c(filename, *p);
        }
    }
    if (filename->len == 0) {
        g_string_free(filename, TRUE);
        return NULL;
    }
    return g_string_free(filename, FALSE);
}

static gboolean parse_grid_coord(const char *text, int *out) {
    if (!text || !*text)
        return FALSE;
    char *end = NULL;
    errno = 0;
    long value = strtol(text, &end, 10);
    if (errno != 0 || !end || *end != '\0' || value < 0 || value > 9999)
        return FALSE;
    *out = (int)value;
    return TRUE;
}

static gboolean positions_equal(GHashTable *left, GHashTable *right) {
    if (g_hash_table_size(left) != g_hash_table_size(right))
        return FALSE;

    GHashTableIter iter;
    gpointer key, value;
    g_hash_table_iter_init(&iter, left);
    while (g_hash_table_iter_next(&iter, &key, &value)) {
        GridPos *ours = value;
        GridPos *theirs = g_hash_table_lookup(right, key);
        if (!theirs || theirs->col != ours->col || theirs->row != ours->row)
            return FALSE;
    }
    return TRUE;
}

static gboolean load_positions(App *a) {
    if (!a || !a->positions_path || !a->positions)
        return FALSE;

    gboolean exists = g_file_test(a->positions_path, G_FILE_TEST_EXISTS);
    GError *error = NULL;
    char *contents = NULL;
    if (!g_file_get_contents(a->positions_path, &contents, NULL, &error)) {
        if (exists) {
            g_printerr("%s: no se pudo leer %s: %s; se usa el orden por defecto\n",
                       APP_NAME, a->positions_path,
                       error ? error->message : "error desconocido");
        }
        g_clear_error(&error);
        a->positions_need_save = TRUE;
        return FALSE;
    }

    gboolean valid = TRUE;
    GHashTable *parsed = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, g_free);
    gchar **lines = g_strsplit(contents, "\n", -1);
    g_free(contents);

    if (!lines[0] || g_strcmp0(lines[0], "desktop-icons-positions-v1") != 0)
        valid = FALSE;

    for (guint i = 1; valid && lines[i]; i++) {
        if (!*lines[i]) {
            if (lines[i + 1])
                valid = FALSE;
            continue;
        }
        gchar **fields = g_strsplit(lines[i], "\t", -1);
        if (g_strv_length(fields) != 3) {
            valid = FALSE;
        } else {
            char *filename = unescape_filename(fields[0]);
            int col = 0;
            int row = 0;
            if (!filename || !parse_grid_coord(fields[1], &col) ||
                !parse_grid_coord(fields[2], &row)) {
                g_free(filename);
                valid = FALSE;
            } else if (g_hash_table_contains(parsed, filename)) {
                g_free(filename);
                valid = FALSE;
            } else {
                g_hash_table_insert(parsed, filename, grid_pos_new(col, row));
            }
        }
        g_strfreev(fields);
    }
    g_strfreev(lines);

    if (!valid) {
        g_printerr("%s: posiciones inválidas en %s; se reconstruye el orden por defecto\n",
                   APP_NAME, a->positions_path);
        g_hash_table_destroy(parsed);
        a->positions_need_save = TRUE;
        return FALSE;
    }

    g_hash_table_destroy(a->positions);
    a->positions = parsed;
    return TRUE;
}

static gboolean save_positions(App *a) {
    if (!a || !a->positions_path || !a->positions)
        return FALSE;

    GString *contents = g_string_new("desktop-icons-positions-v1\n");
    GList *names = g_hash_table_get_keys(a->positions);
    names = g_list_sort(names, (GCompareFunc)g_strcmp0);
    for (GList *link = names; link; link = link->next) {
        const char *filename = link->data;
        GridPos *pos = g_hash_table_lookup(a->positions, filename);
        char *escaped = escape_filename(filename);
        g_string_append_printf(contents, "%s\t%d\t%d\n", escaped, pos->col, pos->row);
        g_free(escaped);
    }
    g_list_free(names);

    char *tmp_path = g_strdup_printf("%s.tmp.%ld", a->positions_path, (long)getpid());
    g_unlink(tmp_path);
    GError *error = NULL;
    gboolean ok = g_file_set_contents(tmp_path, contents->str, (gssize)contents->len, &error);
    if (ok)
        g_chmod(tmp_path, 0600);
    if (ok && g_rename(tmp_path, a->positions_path) != 0) {
        g_printerr("%s: no se pudo renombrar %s: %s\n", APP_NAME, tmp_path, g_strerror(errno));
        ok = FALSE;
    } else if (!ok) {
        g_printerr("%s: no se pudo escribir %s: %s\n", APP_NAME, tmp_path,
                   error ? error->message : "error desconocido");
    }
    if (!ok)
        g_unlink(tmp_path);
    g_clear_error(&error);
    g_free(tmp_path);
    g_string_free(contents, TRUE);
    return ok;
}

static void load_profile(App *a) {
    a->profile = PROFILE_MEDIUM;
    if (!a->profile_path)
        return;
    char *value = NULL;
    if (!g_file_get_contents(a->profile_path, &value, NULL, NULL))
        return;
    g_strstrip(value);
    if (g_strcmp0(value, "small") == 0)
        a->profile = PROFILE_SMALL;
    else if (g_strcmp0(value, "large") == 0)
        a->profile = PROFILE_LARGE;
    else if (g_strcmp0(value, "medium") != 0)
        g_printerr("%s: perfil inválido en %s; se usa mediano\n", APP_NAME, a->profile_path);
    g_free(value);
}

static gboolean save_profile(App *a) {
    static const char *names[] = { "small", "medium", "large" };
    if (!a || !a->profile_path)
        return FALSE;
    char *tmp = g_strdup_printf("%s.tmp.%ld", a->profile_path, (long)getpid());
    gboolean ok = g_file_set_contents(tmp, names[a->profile], -1, NULL);
    if (ok)
        g_chmod(tmp, 0600);
    if (ok && g_rename(tmp, a->profile_path) != 0)
        ok = FALSE;
    if (!ok)
        g_unlink(tmp);
    g_free(tmp);
    return ok;
}

static void apply_profile(App *a, SizeProfile profile) {
    if (!a || profile < PROFILE_SMALL || profile > PROFILE_LARGE || a->profile == profile)
        return;
    a->profile = profile;
    save_profile(a);
    const ProfileMetrics *metrics = metrics_for(a);
    for (guint i = 0; i < a->items->len; i++) {
        DesktopItem *item = g_ptr_array_index(a->items, i);
        gtk_widget_set_size_request(item->cell, metrics->cell_width, metrics->cell_height);
        gtk_image_set_pixel_size(GTK_IMAGE(item->image), metrics->icon_size);
        gtk_widget_set_size_request(item->label, metrics->cell_width - 16, -1);
    }
    gtk_style_context_remove_class(gtk_widget_get_style_context(a->fixed), "profile-small");
    gtk_style_context_remove_class(gtk_widget_get_style_context(a->fixed), "profile-large");
    if (profile == PROFILE_SMALL)
        gtk_style_context_add_class(gtk_widget_get_style_context(a->fixed), "profile-small");
    else if (profile == PROFILE_LARGE)
        gtk_style_context_add_class(gtk_widget_get_style_context(a->fixed), "profile-large");
    a->grid_cols = -1;
    a->grid_rows = -1;
    schedule_layout(a);
}

static gboolean find_first_free_cell(const gboolean *occupied, int cols, int rows,
                                     int *out_col, int *out_row) {
    for (int col = 0; col < cols; col++) {
        for (int row = 0; row < rows; row++) {
            if (!occupied[col * rows + row]) {
                *out_col = col;
                *out_row = row;
                return TRUE;
            }
        }
    }
    return FALSE;
}

static gboolean find_nearest_free_cell(const gboolean *occupied, int cols, int rows,
                                       int from_col, int from_row,
                                       int *out_col, int *out_row) {
    gboolean found = FALSE;
    long best_distance = 0;
    int best_index = -1;

    for (int col = 0; col < cols; col++) {
        for (int row = 0; row < rows; row++) {
            int index = col * rows + row;
            if (occupied[index])
                continue;
            long dc = col - from_col;
            long dr = row - from_row;
            long distance = dc * dc + dr * dr;
            if (!found || distance < best_distance ||
                (distance == best_distance && index < best_index)) {
                found = TRUE;
                best_distance = distance;
                best_index = index;
                *out_col = col;
                *out_row = row;
            }
        }
    }
    return found;
}

static void place_cell(App *a, DesktopItem *item, int x, int y) {
    if (!a || !item || !item->cell)
        return;
    gtk_fixed_move(GTK_FIXED(a->fixed), item->cell, x, y);
    const ProfileMetrics *metrics = metrics_for(a);
    GtkAllocation allocation = { x, y, metrics->cell_width, metrics->cell_height };
    gtk_widget_size_allocate(item->cell, &allocation);
    gtk_widget_queue_draw(item->cell);
    gtk_widget_queue_draw(a->fixed);
    gtk_widget_queue_draw(a->window);
}

static void assign_positions(App *a, int cols, int rows) {
    if (!a || !a->positions || !a->items || cols < 1 || rows < 1)
        return;

    int total = cols * rows;
    gboolean *occupied = g_new0(gboolean, total);
    GHashTable *next = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, g_free);

    /* Posiciones guardadas son la verdad persistente; grid_col/grid_row son
     * solo la ubicación efectiva del perfil y viewport actuales. */
    for (guint i = 0; i < a->items->len; i++) {
        DesktopItem *item = g_ptr_array_index(a->items, i);
        GridPos *stored = g_hash_table_lookup(a->positions, item->filename);
        if (!stored)
            continue;

        int wanted_col = clamp_int(stored->col, 0, cols - 1);
        int wanted_row = clamp_int(stored->row, 0, rows - 1);
        int col = wanted_col;
        int row = wanted_row;
        gboolean original_visible = stored->col < cols && stored->row < rows;
        if ((!original_visible || occupied[wanted_col * rows + wanted_row]) &&
            !find_nearest_free_cell(occupied, cols, rows, stored->col, stored->row, &col, &row)) {
            col = wanted_col;
            row = wanted_row;
        }
        occupied[col * rows + row] = TRUE;
        item->grid_col = col;
        item->grid_row = row;
        g_hash_table_insert(next, g_strdup(item->filename), grid_pos_new(stored->col, stored->row));
    }

    /* Nuevos elementos reciben una posición persistente inicial. */
    for (guint i = 0; i < a->items->len; i++) {
        DesktopItem *item = g_ptr_array_index(a->items, i);
        if (g_hash_table_lookup(a->positions, item->filename))
            continue;

        int col = 0;
        int row = 0;
        if (!find_first_free_cell(occupied, cols, rows, &col, &row)) {
            col = 0;
            row = 0;
        }
        occupied[col * rows + row] = TRUE;
        item->grid_col = col;
        item->grid_row = row;
        g_hash_table_insert(next, g_strdup(item->filename), grid_pos_new(col, row));
    }

    for (guint i = 0; i < a->items->len; i++) {
        DesktopItem *item = g_ptr_array_index(a->items, i);
        const ProfileMetrics *metrics = metrics_for(a);
        place_cell(a, item,
                   CELL_MARGIN + item->grid_col * metrics->cell_width,
                   CELL_MARGIN + item->grid_row * metrics->cell_height);
    }

    gboolean changed = a->positions_need_save || !positions_equal(a->positions, next);
    g_hash_table_destroy(a->positions);
    a->positions = next;
    a->grid_cols = cols;
    a->grid_rows = rows;
    g_free(occupied);

    if (changed)
        a->positions_need_save = !save_positions(a);
    else
        a->positions_need_save = FALSE;
}

static void migrate_position(App *a, const char *from, const char *to) {
    if (!a || !a->positions || !from || !to || g_strcmp0(from, to) == 0)
        return;

    GridPos *old = g_hash_table_lookup(a->positions, from);
    if (!old)
        return;

    GridPos *copy = grid_pos_new(old->col, old->row);
    g_hash_table_remove(a->positions, from);
    g_hash_table_replace(a->positions, g_strdup(to), copy);
    a->positions_need_save = TRUE;
}

static DesktopItem *desktop_item_new(const char *path, const char *filename) {
    DesktopItem *item = g_new0(DesktopItem, 1);
    char *base = g_filename_display_basename(path);
    gboolean is_dir = g_file_test(path, G_FILE_TEST_IS_DIR);

    item->path = g_strdup(path);
    item->filename = g_strdup(filename);
    item->name = g_strdup(base);
    item->kind = ITEM_FILE;
    item->grid_col = -1;
    item->grid_row = -1;

    if (is_dir) {
        item->kind = ITEM_DIRECTORY;
        item->icon = g_themed_icon_new("folder");
    } else if (g_str_has_suffix(filename, ".desktop")) {
        GDesktopAppInfo *info = g_desktop_app_info_new_from_filename(path);
        if (info) {
            const char *display = g_app_info_get_display_name(G_APP_INFO(info));
            if (display && *display) {
                g_free(item->name);
                item->name = g_strdup(display);
            }
            GIcon *icon = g_app_info_get_icon(G_APP_INFO(info));
            item->icon = icon ? g_object_ref(icon) : g_themed_icon_new("application-x-executable");
            item->kind = ITEM_DESKTOP;
            item->app_info = G_APP_INFO(g_object_ref(info));
            g_object_unref(info);
        }
    }

    if (!item->icon) {
        char *content_type = g_content_type_guess(path, NULL, 0, NULL);
        if (content_type) {
            item->icon = g_content_type_get_icon(content_type);
            g_free(content_type);
        }
        if (!item->icon)
            item->icon = g_themed_icon_new("text-x-generic");
    }

    g_free(base);
    return item;
}

static void free_item(gpointer data) {
    DesktopItem *item = data;
    if (!item)
        return;
    if (item->cell) {
        gtk_widget_destroy(item->cell);
        item->cell = NULL;
    }
    g_clear_object(&item->icon);
    g_clear_object(&item->app_info);
    g_free(item->path);
    g_free(item->filename);
    g_free(item->name);
    g_free(item);
}

static gint compare_items(gconstpointer pa, gconstpointer pb) {
    const DesktopItem *a = *(const DesktopItem *const *)pa;
    const DesktopItem *b = *(const DesktopItem *const *)pb;
    gboolean a_dir = (a->kind == ITEM_DIRECTORY);
    gboolean b_dir = (b->kind == ITEM_DIRECTORY);

    if (a_dir != b_dir)
        return a_dir ? -1 : 1;
    return g_utf8_collate(a->name, b->name);
}

static void select_item(App *a, DesktopItem *item) {
    if (a->selected_item && a->selected_item->cell) {
        GtkStyleContext *ctx = gtk_widget_get_style_context(a->selected_item->cell);
        gtk_style_context_remove_class(ctx, "selected");
    }
    a->selected_item = item;
    if (item && item->cell) {
        GtkStyleContext *ctx = gtk_widget_get_style_context(item->cell);
        gtk_style_context_add_class(ctx, "selected");
    }
}

static void activate_item(App *a, DesktopItem *item) {
    (void)a;
    GError *error = NULL;

    if (item->kind == ITEM_DESKTOP) {
        if (!item->app_info) {
            g_printerr("%s: no se pudo interpretar %s\n", APP_NAME, item->path);
            return;
        }
        if (!g_app_info_launch(item->app_info, NULL, NULL, &error)) {
            g_printerr("%s: no se pudo lanzar %s: %s\n", APP_NAME, item->name,
                       error ? error->message : "error desconocido");
        }
    } else if (item->kind == ITEM_DIRECTORY) {
        gchar *dolphin = g_strdup("dolphin");
        gchar *argv[] = { dolphin, item->path, NULL };
        if (!g_spawn_async(NULL, argv, NULL, G_SPAWN_SEARCH_PATH, NULL, NULL, NULL, &error)) {
            g_printerr("%s: no se pudo abrir %s con dolphin: %s\n", APP_NAME, item->path,
                       error ? error->message : "error desconocido");
        }
        g_free(dolphin);
    } else {
        char *uri = g_filename_to_uri(item->path, NULL, &error);
        if (!uri) {
            g_printerr("%s: no se pudo construir la URI de %s: %s\n", APP_NAME, item->path,
                       error ? error->message : "error desconocido");
        } else if (!g_app_info_launch_default_for_uri(uri, NULL, &error)) {
            g_printerr("%s: no se pudo abrir %s: %s\n", APP_NAME, item->path,
                       error ? error->message : "error desconocido");
        }
        g_free(uri);
    }
    g_clear_error(&error);
}

static gboolean run_rename_dialog(App *a, const char *path, gboolean create_folder) {
    char *basename = g_path_get_basename(path);
    GtkWidget *dialog = gtk_dialog_new_with_buttons(
        create_folder ? "Nueva carpeta" : "Renombrar",
        GTK_WINDOW(a->window), GTK_DIALOG_MODAL | GTK_DIALOG_DESTROY_WITH_PARENT,
        "Cancelar", GTK_RESPONSE_CANCEL,
        create_folder ? "Crear" : "Renombrar", GTK_RESPONSE_ACCEPT,
        NULL);
    gtk_window_set_type_hint(GTK_WINDOW(dialog), GDK_WINDOW_TYPE_HINT_DIALOG);
    gtk_window_set_default_size(GTK_WINDOW(dialog), 440, 145);
    gtk_window_set_resizable(GTK_WINDOW(dialog), FALSE);
    GtkWidget *entry = gtk_entry_new();
    gtk_entry_set_activates_default(GTK_ENTRY(entry), TRUE);
    gtk_entry_set_text(GTK_ENTRY(entry), create_folder ? "" : basename);
    gtk_entry_set_activates_default(GTK_ENTRY(entry), TRUE);
    gtk_dialog_set_default_response(GTK_DIALOG(dialog), GTK_RESPONSE_ACCEPT);
    GtkWidget *content = gtk_dialog_get_content_area(GTK_DIALOG(dialog));
    GtkWidget *label = gtk_label_new(create_folder ? "Nombre de la carpeta:" : "Nuevo nombre:");
    gtk_widget_set_halign(label, GTK_ALIGN_START);
    gtk_container_set_border_width(GTK_CONTAINER(content), 12);
    gtk_box_pack_start(GTK_BOX(content), label, FALSE, FALSE, 4);
    gtk_box_pack_start(GTK_BOX(content), entry, FALSE, FALSE, 4);
    gtk_widget_show_all(dialog);
    gtk_window_present(GTK_WINDOW(dialog));
    gtk_widget_grab_focus(entry);
    if (!create_folder)
        gtk_editable_select_region(GTK_EDITABLE(entry), 0, -1);

    gboolean ok = FALSE;
    if (gtk_dialog_run(GTK_DIALOG(dialog)) == GTK_RESPONSE_ACCEPT) {
        const char *new_name = gtk_entry_get_text(GTK_ENTRY(entry));
        if (new_name && *new_name && !strchr(new_name, G_DIR_SEPARATOR) &&
            !g_str_equal(new_name, ".") && !g_str_equal(new_name, "..")) {
            GFile *source = g_file_new_for_path(path);
            GError *error = NULL;
            if (create_folder) {
                GFile *child = g_file_get_child(source, new_name);
                ok = g_file_make_directory(child, NULL, &error);
                g_object_unref(child);
            } else {
                GFile *renamed = g_file_set_display_name(source, new_name, NULL, &error);
                ok = renamed != NULL;
                if (renamed) {
                    char *old_filename = g_path_get_basename(path);
                    char *new_filename = g_file_get_basename(renamed);
                    migrate_position(a, old_filename, new_filename);
                    g_free(old_filename);
                    g_free(new_filename);
                }
                g_clear_object(&renamed);
            }
            if (!ok) {
                GtkWidget *message = gtk_message_dialog_new(GTK_WINDOW(dialog), GTK_DIALOG_MODAL,
                    GTK_MESSAGE_ERROR, GTK_BUTTONS_CLOSE, "%s",
                    error ? error->message : "No se pudo completar la operación.");
                gtk_dialog_run(GTK_DIALOG(message));
                gtk_widget_destroy(message);
            }
            g_clear_error(&error);
            g_object_unref(source);
        }
    }
    gtk_widget_destroy(dialog);
    gtk_layer_set_keyboard_mode(GTK_WINDOW(a->window), GTK_LAYER_SHELL_KEYBOARD_MODE_NONE);
    gtk_window_set_accept_focus(GTK_WINDOW(a->window), FALSE);
    g_free(basename);
    if (ok)
        schedule_reload(a);
    return ok;
}

static void cancel_submenu_delay(App *a) {
    if (!a)
        return;
    if (a->submenu_delay_source) {
        g_source_remove(a->submenu_delay_source);
        a->submenu_delay_source = 0;
    }
    g_clear_pointer(&a->view_trigger_event, gdk_event_free);
}

static void cancel_submenu_animation(App *a) {
    if (a && a->submenu_anim_source) {
        g_source_remove(a->submenu_anim_source);
        a->submenu_anim_source = 0;
    }
    if (a)
        a->active_submenu = NULL;
}

static void clear_manual_menu_hover(App *a) {
    if (!a)
        return;
    if (a->manual_hover_item && a->active_menu)
        gtk_widget_unset_state_flags(a->manual_hover_item, GTK_STATE_FLAG_PRELIGHT);
    a->manual_hover_item = NULL;
}

static void set_view_trigger_event(App *a, GdkEvent *event) {
    if (!a || !event)
        return;
    g_clear_pointer(&a->view_trigger_event, gdk_event_free);
    a->view_trigger_event = gdk_event_copy(event);
}

static gboolean on_view_hover_timeout(gpointer data) {
    App *a = data;
    if (!a)
        return G_SOURCE_REMOVE;
    a->submenu_delay_source = 0;

    if (!a->active_menu || !a->view_item)
        return G_SOURCE_REMOVE;
    if (!gtk_widget_get_mapped(a->active_menu))
        return G_SOURCE_REMOVE;
    if (a->hover_item != a->view_item)
        return G_SOURCE_REMOVE;

    GtkWidget *submenu = gtk_menu_item_get_submenu(GTK_MENU_ITEM(a->view_item));
    if (!submenu || gtk_widget_get_mapped(submenu))
        return G_SOURCE_REMOVE;

    GdkEvent *trigger = a->view_trigger_event;
    a->view_trigger_event = NULL;
    if (a->manual_hover_item == a->view_item)
        a->manual_hover_item = NULL;
    g_object_set(submenu, "anchor-hints",
                 (GDK_ANCHOR_FLIP_X | GDK_ANCHOR_SLIDE | GDK_ANCHOR_RESIZE),
                 NULL);
    gtk_menu_popup_at_widget(GTK_MENU(submenu), a->view_item,
                             GDK_GRAVITY_NORTH_EAST, GDK_GRAVITY_NORTH_WEST,
                             trigger);
    g_clear_pointer(&trigger, gdk_event_free);
    if (gtk_widget_get_mapped(submenu)) {
        gtk_menu_shell_select_item(GTK_MENU_SHELL(a->active_menu), a->view_item);
        gtk_menu_shell_deselect(GTK_MENU_SHELL(submenu));
    }
    return G_SOURCE_REMOVE;
}

static gboolean on_submenu_animation_tick(gpointer data) {
    App *a = data;
    if (!a || !a->active_submenu ||
        !gtk_widget_get_mapped(a->active_submenu)) {
        if (a)
            a->submenu_anim_source = 0;
        return G_SOURCE_REMOVE;
    }

    gint64 elapsed_us = g_get_monotonic_time() - a->submenu_anim_start;
    gint64 duration_us = (gint64)SUBMENU_ANIM_MS * 1000;
    if (elapsed_us >= duration_us) {
        gtk_widget_set_opacity(a->active_submenu, 1.0);
        a->submenu_anim_source = 0;
        return G_SOURCE_REMOVE;
    }

    double t = (double)elapsed_us / (double)duration_us;
    double inv = 1.0 - t;
    double eased = 1.0 - inv * inv * inv;
    gtk_widget_set_opacity(a->active_submenu, eased);
    return G_SOURCE_CONTINUE;
}

static void start_submenu_animation(App *a, GtkWidget *submenu) {
    if (!a || !submenu)
        return;
    cancel_submenu_animation(a);
    a->active_submenu = submenu;
    gtk_widget_set_opacity(submenu, 0.0);
    a->submenu_anim_start = g_get_monotonic_time();
    a->submenu_anim_source = g_timeout_add(SUBMENU_ANIM_FRAME_MS,
                                           on_submenu_animation_tick, a);
}

static void on_submenu_map(GtkWidget *widget, gpointer data) {
    App *a = data;
    if (!a || !a->active_menu)
        return;
    cancel_submenu_delay(a);
    a->menu_hover_armed = TRUE;
    start_submenu_animation(a, widget);
}

static void on_submenu_unmap(GtkWidget *widget, gpointer data) {
    App *a = data;
    if (a && a->active_submenu == widget) {
        cancel_submenu_animation(a);
        gtk_widget_set_opacity(widget, 0.0);
    }
}

static void on_submenu_destroy(GtkWidget *widget, gpointer data) {
    App *a = data;
    if (a && a->active_submenu == widget)
        cancel_submenu_animation(a);
}

static gboolean on_menu_item_enter(GtkWidget *widget, GdkEventCrossing *event,
                                   gpointer data) {
    App *a = data;
    if (!a || !a->active_menu)
        return FALSE;
    if (event->mode == GDK_CROSSING_GTK_GRAB ||
        event->mode == GDK_CROSSING_GTK_UNGRAB ||
        event->mode == GDK_CROSSING_STATE_CHANGED)
        return FALSE;

    a->hover_item = widget;
    if (!a->menu_hover_armed)
        return TRUE;

    if (widget == a->view_item) {
        GtkWidget *submenu = gtk_menu_item_get_submenu(GTK_MENU_ITEM(widget));
        if (submenu && gtk_widget_get_mapped(submenu)) {
            cancel_submenu_delay(a);
            return FALSE;
        }
        cancel_submenu_delay(a);
        clear_manual_menu_hover(a);
        set_view_trigger_event(a, (GdkEvent *)event);
        gtk_widget_set_state_flags(widget, GTK_STATE_FLAG_PRELIGHT, FALSE);
        a->manual_hover_item = widget;
        a->submenu_delay_source = g_timeout_add(VIEW_SUBMENU_DELAY_MS,
                                                on_view_hover_timeout, a);
        return TRUE;
    }

    cancel_submenu_delay(a);
    clear_manual_menu_hover(a);
    return FALSE;
}

static gboolean on_menu_item_leave(GtkWidget *widget, GdkEventCrossing *event,
                                   gpointer data) {
    (void)event;
    App *a = data;
    if (!a)
        return FALSE;
    if (a->hover_item == widget)
        a->hover_item = NULL;
    if (widget == a->view_item) {
        cancel_submenu_delay(a);
        GtkWidget *submenu = gtk_menu_item_get_submenu(GTK_MENU_ITEM(widget));
        if ((!submenu || !gtk_widget_get_mapped(submenu)) &&
            a->manual_hover_item == widget)
            clear_manual_menu_hover(a);
    }
    return FALSE;
}

static gboolean on_menu_motion(GtkWidget *widget, GdkEventMotion *event,
                               gpointer data) {
    App *a = data;
    if (!a || !a->active_menu || a->menu_hover_armed)
        return FALSE;

    GtkWidget *menu = GTK_IS_MENU(widget) ? widget : gtk_widget_get_parent(widget);
    if (!GTK_IS_MENU(menu) || menu != a->active_menu)
        return FALSE;

    double dx = event->x_root - a->menu_arm_x;
    double dy = event->y_root - a->menu_arm_y;
    if (dx * dx + dy * dy <
        MENU_HOVER_ARM_DISTANCE * MENU_HOVER_ARM_DISTANCE)
        return FALSE;

    a->menu_hover_armed = TRUE;
    GtkWidget *item = gtk_get_event_widget((GdkEvent *)event);
    while (item && !GTK_IS_MENU_ITEM(item))
        item = gtk_widget_get_parent(item);
    if (!item || gtk_widget_get_parent(item) != menu)
        return FALSE;

    a->hover_item = item;
    if (item == a->view_item) {
        GtkWidget *submenu = gtk_menu_item_get_submenu(GTK_MENU_ITEM(item));
        if (submenu && gtk_widget_get_mapped(submenu)) {
            gtk_menu_shell_select_item(GTK_MENU_SHELL(menu), item);
            return FALSE;
        }
        cancel_submenu_delay(a);
        clear_manual_menu_hover(a);
        set_view_trigger_event(a, (GdkEvent *)event);
        gtk_widget_set_state_flags(item, GTK_STATE_FLAG_PRELIGHT, FALSE);
        a->manual_hover_item = item;
        a->submenu_delay_source = g_timeout_add(VIEW_SUBMENU_DELAY_MS,
                                                on_view_hover_timeout, a);
        return FALSE;
    }

    cancel_submenu_delay(a);
    clear_manual_menu_hover(a);
    gtk_menu_shell_select_item(GTK_MENU_SHELL(menu), item);
    return FALSE;
}

static void close_context_menu(App *a) {
    if (!a || !a->window)
        return;
    cancel_submenu_delay(a);
    cancel_submenu_animation(a);
    clear_manual_menu_hover(a);
    a->hover_item = NULL;
    a->view_item = NULL;
    a->menu_hover_armed = FALSE;
    a->active_menu = NULL;
    gtk_layer_set_keyboard_mode(GTK_WINDOW(a->window), GTK_LAYER_SHELL_KEYBOARD_MODE_NONE);
    gtk_window_set_accept_focus(GTK_WINDOW(a->window), FALSE);
}

static void on_context_menu_deactivate(GtkWidget *menu, gpointer data) {
    App *a = data;
    if (a && a->active_menu == menu) {
        close_context_menu(a);
        gtk_widget_destroy(menu);
    }
}

static void on_context_menu_selection_done(GtkWidget *menu, gpointer data) {
    on_context_menu_deactivate(menu, data);
}

static gboolean on_context_menu_key(GtkWidget *menu, GdkEventKey *event, gpointer data) {
    App *a = data;
    if (event->keyval == GDK_KEY_Escape) {
        gtk_menu_popdown(GTK_MENU(menu));
        if (a && a->active_menu == menu) {
            close_context_menu(a);
            gtk_widget_destroy(menu);
        }
        return TRUE;
    }
    if (event->keyval == GDK_KEY_Down || event->keyval == GDK_KEY_Right ||
        event->keyval == GDK_KEY_Up || event->keyval == GDK_KEY_Left ||
        event->keyval == GDK_KEY_Return || event->keyval == GDK_KEY_KP_Enter ||
        event->keyval == GDK_KEY_space) {
        cancel_submenu_delay(a);
        clear_manual_menu_hover(a);
    }
    if (event->keyval == GDK_KEY_Down || event->keyval == GDK_KEY_Right ||
        event->keyval == GDK_KEY_Up || event->keyval == GDK_KEY_Left) {
        GList *children = gtk_container_get_children(GTK_CONTAINER(menu));
        GList *selected_link = g_list_find(children,
            gtk_menu_shell_get_selected_item(GTK_MENU_SHELL(menu)));
        gboolean forward = event->keyval == GDK_KEY_Down || event->keyval == GDK_KEY_Right;
        GList *next = NULL;
        if (!selected_link)
            next = forward ? children : g_list_last(children);
        else
            next = forward ? (selected_link->next ? selected_link->next : children)
                           : (selected_link->prev ? selected_link->prev : g_list_last(children));
        if (next)
            gtk_menu_shell_select_item(GTK_MENU_SHELL(menu), GTK_WIDGET(next->data));
        g_list_free(children);
        return TRUE;
    }
    if (event->keyval == GDK_KEY_Return || event->keyval == GDK_KEY_KP_Enter ||
        event->keyval == GDK_KEY_space) {
        GtkWidget *selected = gtk_menu_shell_get_selected_item(GTK_MENU_SHELL(menu));
        if (!selected) {
            gtk_menu_shell_select_first(GTK_MENU_SHELL(menu), TRUE);
            selected = gtk_menu_shell_get_selected_item(GTK_MENU_SHELL(menu));
        }
        if (selected)
            gtk_menu_item_activate(GTK_MENU_ITEM(selected));
        return TRUE;
    }
    return FALSE;
}

static void on_menu_action(GtkMenuItem *menu_item, gpointer user_data) {
    App *a = app;
    MenuAction action = GPOINTER_TO_INT(user_data);
    GtkWidget *menu = gtk_widget_get_parent(GTK_WIDGET(menu_item));
    GtkWidget *root_menu = a ? a->active_menu : NULL;
    char *target_path = g_strdup(g_object_get_data(G_OBJECT(menu), "desktop-icons-target"));

    gtk_menu_popdown(GTK_MENU(menu));
    if (!a) {
        g_free(target_path);
        return;
    }
    close_context_menu(a);

    if (action == MENU_SET_PROFILE) {
        SizeProfile profile = GPOINTER_TO_INT(g_object_get_data(G_OBJECT(menu_item), "desktop-icons-profile"));
        apply_profile(a, profile);
        if (root_menu)
            gtk_widget_destroy(root_menu);
        g_free(target_path);
        return;
    }

    if (action == MENU_OPEN && target_path) {
        for (guint i = 0; i < a->items->len; i++) {
            DesktopItem *item = g_ptr_array_index(a->items, i);
            if (g_strcmp0(item->path, target_path) == 0) {
                activate_item(a, item);
                break;
            }
        }
    } else if (action == MENU_RENAME && target_path) {
        run_rename_dialog(a, target_path, FALSE);
    } else if (action == MENU_TRASH && target_path) {
        GFile *file = g_file_new_for_path(target_path);
        GError *error = NULL;
        if (!g_file_trash(file, NULL, &error)) {
            GtkWidget *message = gtk_message_dialog_new(GTK_WINDOW(a->window), GTK_DIALOG_MODAL,
                GTK_MESSAGE_ERROR, GTK_BUTTONS_CLOSE, "%s",
                error ? error->message : "No se pudo mover el elemento a la papelera.");
            gtk_dialog_run(GTK_DIALOG(message));
            gtk_widget_destroy(message);
        }
        g_clear_error(&error);
        g_object_unref(file);
        schedule_reload(a);
    } else if (action == MENU_OPEN_TERMINAL) {
        char *argv[] = { (char *)"foot", NULL };
        GError *error = NULL;
        if (!g_spawn_async(a->desktop_path, argv, NULL, G_SPAWN_SEARCH_PATH,
                           NULL, NULL, NULL, &error)) {
            g_printerr("%s: no se pudo abrir foot en %s: %s\n", APP_NAME,
                       a->desktop_path, error ? error->message : "error desconocido");
        }
        g_clear_error(&error);
    } else if (action == MENU_NEW_FOLDER) {
        run_rename_dialog(a, a->desktop_path, TRUE);
    } else if (action == MENU_REFRESH) {
        load_items(a);
    }
    g_free(target_path);
}

static gboolean on_menu_item_button_release(GtkWidget *widget, GdkEventButton *event,
                                            gpointer data) {
    (void)data;
    if (event->button != 1)
        return FALSE;
    gtk_menu_item_activate(GTK_MENU_ITEM(widget));
    return TRUE;
}

static gboolean on_profile_menu_release(GtkWidget *widget, GdkEventButton *event, gpointer data) {
    (void)data;
    if (event->button != 1)
        return FALSE;
    App *a = app;
    if (!a)
        return TRUE;
    SizeProfile profile = GPOINTER_TO_INT(g_object_get_data(G_OBJECT(widget), "desktop-icons-profile"));
    GtkWidget *root_menu = a->active_menu;
    gtk_check_menu_item_set_active(GTK_CHECK_MENU_ITEM(widget), TRUE);
    apply_profile(a, profile);
    close_context_menu(a);
    if (root_menu)
        gtk_widget_destroy(root_menu);
    return TRUE;
}

static gboolean on_view_button_press(GtkWidget *widget, GdkEventButton *event,
                                     gpointer data) {
    App *a = data;
    if (!a || event->button != 1)
        return FALSE;
    cancel_submenu_delay(a);
    clear_manual_menu_hover(a);
    GtkWidget *submenu = gtk_menu_item_get_submenu(GTK_MENU_ITEM(widget));
    if (submenu && !gtk_widget_get_mapped(submenu)) {
        g_signal_emit_by_name(widget, "activate-item");
        if (gtk_widget_get_mapped(submenu))
            gtk_menu_shell_deselect(GTK_MENU_SHELL(submenu));
    }
    return FALSE;
}

static GtkWidget *append_menu_item(GtkWidget *menu, const char *label, MenuAction action) {
    GtkWidget *item = gtk_menu_item_new_with_label(label);
    gtk_menu_shell_append(GTK_MENU_SHELL(menu), item);
    g_signal_connect(item, "button-release-event", G_CALLBACK(on_menu_item_button_release), NULL);
    g_signal_connect(item, "activate", G_CALLBACK(on_menu_action), GINT_TO_POINTER(action));
    g_signal_connect(item, "enter-notify-event", G_CALLBACK(on_menu_item_enter), app);
    g_signal_connect(item, "leave-notify-event", G_CALLBACK(on_menu_item_leave), app);
    g_signal_connect(item, "motion-notify-event", G_CALLBACK(on_menu_motion), app);
    return item;
}

static void append_view_submenu(GtkWidget *menu, App *a) {
    static const char *labels[] = { "Iconos pequeños", "Iconos medianos", "Iconos grandes" };
    GtkWidget *view = gtk_menu_item_new_with_label("Ver");
    GtkWidget *submenu = gtk_menu_new();
    GSList *group = NULL;
    gtk_widget_set_name(submenu, "desktop-context-submenu");
    a->view_item = view;
    GdkVisual *submenu_visual = gdk_screen_get_rgba_visual(gtk_widget_get_screen(submenu));
    if (submenu_visual)
        gtk_widget_set_visual(submenu, submenu_visual);
    gtk_widget_set_opacity(submenu, 0.0);
    g_signal_connect(submenu, "map", G_CALLBACK(on_submenu_map), a);
    g_signal_connect(submenu, "unmap", G_CALLBACK(on_submenu_unmap), a);
    g_signal_connect(submenu, "destroy", G_CALLBACK(on_submenu_destroy), a);
    for (int i = PROFILE_SMALL; i <= PROFILE_LARGE; i++) {
        GtkWidget *choice = gtk_radio_menu_item_new_with_label(group, labels[i]);
        group = gtk_radio_menu_item_get_group(GTK_RADIO_MENU_ITEM(choice));
        gtk_check_menu_item_set_active(GTK_CHECK_MENU_ITEM(choice), a->profile == (SizeProfile)i);
        g_object_set_data(G_OBJECT(choice), "desktop-icons-profile", GINT_TO_POINTER(i));
        g_signal_connect(choice, "button-release-event",
                         G_CALLBACK(on_profile_menu_release), NULL);
        g_signal_connect(choice, "enter-notify-event", G_CALLBACK(on_menu_item_enter), a);
        g_signal_connect(choice, "leave-notify-event", G_CALLBACK(on_menu_item_leave), a);
        gtk_menu_shell_append(GTK_MENU_SHELL(submenu), choice);
    }
    g_signal_connect(view, "enter-notify-event", G_CALLBACK(on_menu_item_enter), a);
    g_signal_connect(view, "leave-notify-event", G_CALLBACK(on_menu_item_leave), a);
    g_signal_connect(view, "motion-notify-event", G_CALLBACK(on_menu_motion), a);
    g_signal_connect(view, "button-press-event", G_CALLBACK(on_view_button_press), a);
    gtk_menu_item_set_submenu(GTK_MENU_ITEM(view), submenu);
    gtk_menu_shell_append(GTK_MENU_SHELL(menu), view);
}

static void show_context_menu(App *a, DesktopItem *item, GdkEventButton *event) {
    if (!a || a->active_menu)
        return;
    GtkWidget *menu = gtk_menu_new();
    a->active_menu = menu;
    gtk_widget_set_name(menu, "desktop-context-menu");
    if (item) {
        g_object_set_data_full(G_OBJECT(menu), "desktop-icons-target", g_strdup(item->path), g_free);
        append_menu_item(menu, "Abrir", MENU_OPEN);
        append_menu_item(menu, "Renombrar", MENU_RENAME);
        append_menu_item(menu, "Mover a la papelera", MENU_TRASH);
    } else {
        append_view_submenu(menu, a);
        append_menu_item(menu, "Nueva carpeta…", MENU_NEW_FOLDER);
        append_menu_item(menu, "Abrir terminal aquí", MENU_OPEN_TERMINAL);
        append_menu_item(menu, "Actualizar", MENU_REFRESH);
    }
    g_signal_connect(menu, "deactivate", G_CALLBACK(on_context_menu_deactivate), a);
    g_signal_connect(menu, "selection-done", G_CALLBACK(on_context_menu_selection_done), a);
    g_signal_connect(menu, "key-press-event", G_CALLBACK(on_context_menu_key), a);
    g_signal_connect(menu, "motion-notify-event", G_CALLBACK(on_menu_motion), a);
    gtk_widget_add_events(menu, GDK_POINTER_MOTION_MASK);

    GdkVisual *menu_visual = gdk_screen_get_rgba_visual(gtk_widget_get_screen(menu));
    if (menu_visual)
        gtk_widget_set_visual(menu, menu_visual);
    gtk_widget_show_all(menu);

    a->hover_item = NULL;
    a->manual_hover_item = NULL;
    if (event) {
        a->menu_arm_x = event->x_root;
        a->menu_arm_y = event->y_root;
        a->menu_hover_armed = FALSE;
    } else {
        a->menu_hover_armed = TRUE;
    }

    gtk_window_set_accept_focus(GTK_WINDOW(a->window), TRUE);
    gtk_layer_set_keyboard_mode(GTK_WINDOW(a->window), GTK_LAYER_SHELL_KEYBOARD_MODE_ON_DEMAND);
    if (event)
        gtk_menu_popup_at_pointer(GTK_MENU(menu), (GdkEvent *)event);
    else
        gtk_menu_popup_at_widget(GTK_MENU(menu), a->window, GDK_GRAVITY_CENTER,
                                 GDK_GRAVITY_CENTER, NULL);
    gtk_menu_shell_deselect(GTK_MENU_SHELL(menu));
}

static void cancel_item_drag(App *a) {
    if (!a)
        return;
    if (a->drag_item && a->drag_item->cell) {
        gtk_widget_set_opacity(a->drag_item->cell, 1.0);
        gtk_widget_set_has_tooltip(a->drag_item->cell, TRUE);
    }
    a->drag_item = NULL;
    a->press_item = NULL;
}

static int snap_coordinate_to_cell(int position, int cell_size, int max_index) {
    int index = (position - CELL_MARGIN + cell_size / 2) / cell_size;
    return clamp_int(index, 0, max_index);
}

static gboolean wofi_apps_lock_is_held(void) {
    const char *runtime = g_get_user_runtime_dir();
    if (!runtime || !*runtime)
        runtime = "/tmp";
    char *lock_path = g_strdup_printf("%s/wofi-menu-%u.lock", runtime,
                                      (unsigned int)getuid());
    int lock_fd = open(lock_path, O_RDWR);
    g_free(lock_path);
    if (lock_fd < 0)
        return FALSE;
    gboolean held = flock(lock_fd, LOCK_EX | LOCK_NB) != 0;
    if (!held)
        flock(lock_fd, LOCK_UN);
    close(lock_fd);
    return held;
}

static gboolean on_item_button_press(GtkWidget *widget, GdkEventButton *event, gpointer data) {
    (void)widget;
    DesktopItem *item = data;
    App *a = app;
    if (!a)
        return FALSE;

    if (event->button == 3) {
        if (a->drag_item)
            return TRUE;
        if (wofi_apps_lock_is_held())
            return TRUE;
        select_item(a, item);
        show_context_menu(a, item, event);
        return TRUE;
    }
    if (event->button != 1)
        return FALSE;
    if (a->drag_item)
        return TRUE;

    if (event->type == GDK_2BUTTON_PRESS) {
        a->press_item = NULL;
        if (a->suppress_double_click) {
            a->suppress_double_click = FALSE;
            return TRUE;
        }
        activate_item(a, item);
        return TRUE;
    }
    if (event->type != GDK_BUTTON_PRESS)
        return TRUE;

    select_item(a, item);
    GtkAllocation alloc;
    gtk_widget_get_allocation(item->cell, &alloc);
    a->press_item = item;
    a->press_root_x = event->x_root;
    a->press_root_y = event->y_root;
    a->press_cell_x = alloc.x;
    a->press_cell_y = alloc.y;
    a->suppress_double_click = FALSE;
    return TRUE;
}

static gboolean on_item_motion(GtkWidget *widget, GdkEventMotion *event, gpointer data) {
    (void)widget;
    DesktopItem *item = data;
    App *a = app;
    if (!a || !item || a->press_item != item)
        return FALSE;
    if (!(event->state & GDK_BUTTON1_MASK))
        return FALSE;

    if (!a->drag_item) {
        double dx = event->x_root - a->press_root_x;
        double dy = event->y_root - a->press_root_y;
        if (dx * dx + dy * dy < (double)(DRAG_THRESHOLD * DRAG_THRESHOLD))
            return TRUE;
        a->drag_item = item;
        gtk_widget_set_has_tooltip(item->cell, FALSE);
        gtk_widget_set_opacity(item->cell, DRAG_OPACITY);
    }

    const ProfileMetrics *metrics = metrics_for(a);
    GtkAllocation alloc;
    gtk_widget_get_allocation(a->fixed, &alloc);
    int max_x = alloc.width - metrics->cell_width;
    int max_y = alloc.height - metrics->cell_height;
    if (max_x < 0)
        max_x = 0;
    if (max_y < 0)
        max_y = 0;

    int x = a->press_cell_x + (int)(event->x_root - a->press_root_x);
    int y = a->press_cell_y + (int)(event->y_root - a->press_root_y);
    x = clamp_int(x, 0, max_x);
    y = clamp_int(y, 0, max_y);
    place_cell(a, item, x, y);
    return TRUE;
}

static gboolean on_item_button_release(GtkWidget *widget, GdkEventButton *event, gpointer data) {
    (void)widget;
    DesktopItem *item = data;
    App *a = app;
    if (!a || event->button != 1)
        return FALSE;

    if (a->drag_item == item) {
        const ProfileMetrics *metrics = metrics_for(a);
        GtkAllocation alloc;
        gtk_widget_get_allocation(item->cell, &alloc);
        int cols = a->grid_cols > 0 ? a->grid_cols : 1;
        int rows = a->grid_rows > 0 ? a->grid_rows : 1;
        int col = snap_coordinate_to_cell(alloc.x, metrics->cell_width, cols - 1);
        int row = snap_coordinate_to_cell(alloc.y, metrics->cell_height, rows - 1);

        gboolean *occupied = g_new0(gboolean, cols * rows);
        for (guint i = 0; i < a->items->len; i++) {
            DesktopItem *other = g_ptr_array_index(a->items, i);
            if (other == item)
                continue;
            if (other->grid_col >= 0 && other->grid_row >= 0 &&
                other->grid_col < cols && other->grid_row < rows) {
                occupied[other->grid_col * rows + other->grid_row] = TRUE;
            }
        }

        int target_col = col;
        int target_row = row;
        if (occupied[target_col * rows + target_row] &&
            !find_nearest_free_cell(occupied, cols, rows, col, row, &target_col, &target_row)) {
            target_col = col;
            target_row = row;
        }
        g_free(occupied);

        item->grid_col = target_col;
        item->grid_row = target_row;
        place_cell(a, item,
                   CELL_MARGIN + target_col * metrics->cell_width,
                   CELL_MARGIN + target_row * metrics->cell_height);
        gtk_widget_set_opacity(item->cell, 1.0);
        gtk_widget_set_has_tooltip(item->cell, TRUE);
        g_hash_table_replace(a->positions, g_strdup(item->filename),
                             grid_pos_new(target_col, target_row));
        save_positions(a);

        a->drag_item = NULL;
        a->press_item = NULL;
        a->suppress_double_click = TRUE;
        return TRUE;
    }

    a->press_item = NULL;
    return TRUE;
}

static gboolean on_desktop_button_press(GtkWidget *widget, GdkEventButton *event, gpointer data) {
    (void)widget;
    App *a = data;
    if (!a)
        return FALSE;
    if (event->button == 3) {
        /* Suppress this click before Hyprland's non-consuming dismiss bind.
         * flock is kernel-managed, so stale lock files never block the menu. */
        if (wofi_apps_lock_is_held())
            return TRUE;
        select_item(a, NULL);
        show_context_menu(a, NULL, event);
        return TRUE;
    }
    if (event->button == 1) {
        select_item(a, NULL);
        return TRUE;
    }
    return FALSE;
}

static gboolean on_item_enter(GtkWidget *widget, GdkEventCrossing *event, gpointer data) {
    (void)event;
    (void)data;
    gtk_style_context_add_class(gtk_widget_get_style_context(widget), "hovered");
    return FALSE;
}

static gboolean on_item_leave(GtkWidget *widget, GdkEventCrossing *event, gpointer data) {
    (void)event;
    (void)data;
    gtk_style_context_remove_class(gtk_widget_get_style_context(widget), "hovered");
    return FALSE;
}

static GtkWidget *create_item_widget(App *a, DesktopItem *item) {
    const ProfileMetrics *metrics = metrics_for(a);
    GtkWidget *cell = gtk_event_box_new();
    gtk_widget_set_size_request(cell, metrics->cell_width, metrics->cell_height);
    gtk_widget_set_tooltip_text(cell, item->path);
    gtk_widget_add_events(cell, GDK_BUTTON_PRESS_MASK | GDK_BUTTON_RELEASE_MASK |
                                GDK_BUTTON1_MOTION_MASK |
                                GDK_ENTER_NOTIFY_MASK | GDK_LEAVE_NOTIFY_MASK);
    gtk_style_context_add_class(gtk_widget_get_style_context(cell), "icon-cell");

    GtkWidget *box = gtk_box_new(GTK_ORIENTATION_VERTICAL, 2);
    gtk_container_set_border_width(GTK_CONTAINER(box), 6);
    gtk_widget_set_halign(box, GTK_ALIGN_CENTER);

    item->image = gtk_image_new_from_gicon(item->icon, GTK_ICON_SIZE_INVALID);
    gtk_image_set_pixel_size(GTK_IMAGE(item->image), metrics->icon_size);
    gtk_widget_set_halign(item->image, GTK_ALIGN_CENTER);
    gtk_box_pack_start(GTK_BOX(box), item->image, FALSE, FALSE, 0);

    item->label = gtk_label_new(item->name);
    gtk_label_set_ellipsize(GTK_LABEL(item->label), PANGO_ELLIPSIZE_END);
    gtk_label_set_max_width_chars(GTK_LABEL(item->label), 12);
    gtk_label_set_justify(GTK_LABEL(item->label), GTK_JUSTIFY_CENTER);
    gtk_label_set_line_wrap(GTK_LABEL(item->label), FALSE);
    gtk_widget_set_halign(item->label, GTK_ALIGN_CENTER);
    gtk_widget_set_size_request(item->label, metrics->cell_width - 16, -1);
    gtk_style_context_add_class(gtk_widget_get_style_context(item->label), "icon-label");
    gtk_box_pack_start(GTK_BOX(box), item->label, FALSE, FALSE, 0);

    gtk_container_add(GTK_CONTAINER(cell), box);
    g_signal_connect(cell, "button-press-event", G_CALLBACK(on_item_button_press), item);
    g_signal_connect(cell, "button-release-event", G_CALLBACK(on_item_button_release), item);
    g_signal_connect(cell, "motion-notify-event", G_CALLBACK(on_item_motion), item);
    g_signal_connect(cell, "enter-notify-event", G_CALLBACK(on_item_enter), NULL);
    g_signal_connect(cell, "leave-notify-event", G_CALLBACK(on_item_leave), NULL);
    item->cell = cell;
    return cell;
}

static void layout_items(App *a) {
    if (!a->fixed || !a->items)
        return;

    GtkAllocation alloc;
    gtk_widget_get_allocation(a->fixed, &alloc);
    int width = alloc.width;
    int height = alloc.height;
    const ProfileMetrics *metrics = metrics_for(a);
    if (width < 2 * metrics->cell_width || height < 2 * metrics->cell_height)
        return; /* ignorar allocations transitorias; esperar el área de trabajo real */

    int cols = (width - 2 * CELL_MARGIN) / metrics->cell_width;
    int rows = (height - 2 * CELL_MARGIN) / metrics->cell_height;
    if (cols < 1)
        cols = 1;
    if (rows < 1)
        rows = 1;

    gboolean needs_assignment = a->grid_cols != cols || a->grid_rows != rows;
    for (guint i = 0; !needs_assignment && i < a->items->len; i++) {
        DesktopItem *item = g_ptr_array_index(a->items, i);
        if (item->grid_col < 0 || item->grid_row < 0)
            needs_assignment = TRUE;
    }

    if (needs_assignment) {
        assign_positions(a, cols, rows);
    } else {
        for (guint i = 0; i < a->items->len; i++) {
            DesktopItem *item = g_ptr_array_index(a->items, i);
            place_cell(a, item,
                       CELL_MARGIN + item->grid_col * metrics->cell_width,
                       CELL_MARGIN + item->grid_row * metrics->cell_height);
        }
    }
    gtk_widget_queue_resize(a->fixed);

    GdkWindow *gdk_window = gtk_widget_get_window(a->window);
    cairo_region_t *input = gdk_window ? cairo_region_create() : NULL;
    if (input) {
        cairo_rectangle_int_t desktop_rect = { 0, 0, width, height };
        cairo_region_union_rectangle(input, &desktop_rect);
    }

    if (input) {
        gdk_window_input_shape_combine_region(gdk_window, input, 0, 0);
        cairo_region_destroy(input);
    }
}

static void on_fixed_size_allocate(GtkWidget *widget, GtkAllocation *allocation, gpointer data) {
    (void)widget;
    App *a = data;
    if (allocation->width != a->last_layout_width ||
        allocation->height != a->last_layout_height)
        schedule_layout(a);
}

static gboolean on_layout_idle(gpointer data) {
    App *a = data;
    a->layout_source = 0;
    layout_items(a);
    GtkAllocation alloc;
    gtk_widget_get_allocation(a->fixed, &alloc);
    a->last_layout_width = alloc.width;
    a->last_layout_height = alloc.height;
    return G_SOURCE_REMOVE;
}

static void schedule_layout(App *a) {
    if (a && !a->layout_source)
        a->layout_source = g_idle_add(on_layout_idle, a);
}

static gboolean on_window_map(GtkWidget *widget, GdkEvent *event, gpointer data) {
    (void)widget;
    (void)event;
    App *a = data;
    layout_items(a);
    gtk_widget_queue_resize(a->fixed);
    return FALSE;
}

static void on_window_size_allocate(GtkWidget *widget, GtkAllocation *allocation, gpointer data) {
    (void)widget;
    App *a = data;
    if (!a->fixed || allocation->width <= 1 || allocation->height <= 1)
        return;

    int requested_width = 0;
    int requested_height = 0;
    gtk_widget_get_size_request(a->fixed, &requested_width, &requested_height);
    if (requested_width != allocation->width || requested_height != allocation->height) {
        gtk_widget_set_size_request(a->fixed, allocation->width, allocation->height);
    }
}

static void clear_items(App *a) {
    cancel_item_drag(a);
    a->selected_item = NULL;
    a->grid_cols = -1;
    a->grid_rows = -1;
    if (a->items)
        g_ptr_array_set_size(a->items, 0);
}

static void load_items(App *a) {
    GError *error = NULL;

    clear_items(a);
    GDir *dir = g_dir_open(a->desktop_path, 0, &error);
    if (!dir) {
        g_printerr("%s: no se pudo leer %s: %s\n", APP_NAME, a->desktop_path,
                   error ? error->message : "error desconocido");
        g_clear_error(&error);
        layout_items(a);
        return;
    }

    const char *filename;
    while ((filename = g_dir_read_name(dir)) != NULL) {
        if (filename[0] == '.')
            continue;
        char *path = g_build_filename(a->desktop_path, filename, NULL);
        if (g_file_test(path, G_FILE_TEST_IS_DIR) || g_file_test(path, G_FILE_TEST_IS_REGULAR)) {
            DesktopItem *item = desktop_item_new(path, filename);
            g_ptr_array_add(a->items, item);
        }
        g_free(path);
    }
    g_dir_close(dir);

    g_ptr_array_sort(a->items, compare_items);

    for (guint i = 0; i < a->items->len; i++) {
        DesktopItem *item = g_ptr_array_index(a->items, i);
        GtkWidget *cell = create_item_widget(a, item);
        gtk_fixed_put(GTK_FIXED(a->fixed), cell, 0, 0);
        gtk_widget_show_all(cell);
    }

    gtk_widget_queue_resize(a->fixed);
    gtk_widget_queue_resize(a->window);
    layout_items(a);
    gtk_container_check_resize(GTK_CONTAINER(a->window));
    gtk_widget_show_all(a->fixed);
    schedule_layout(a);
}

static gboolean on_reload_timeout(gpointer data) {
    App *a = data;
    a->reload_source = 0;
    load_items(a);
    return G_SOURCE_REMOVE;
}

static void schedule_reload(App *a) {
    if (a->reload_source)
        return;
    a->reload_source = g_timeout_add(250, on_reload_timeout, a);
}

static void on_desktop_changed(GFileMonitor *monitor, GFile *file, GFile *other_file,
                               GFileMonitorEvent event_type, gpointer data) {
    (void)monitor;
    App *a = data;
    if (!a)
        return;

    if (event_type == G_FILE_MONITOR_EVENT_RENAMED && file && other_file) {
        char *old_filename = g_file_get_basename(file);
        char *new_filename = g_file_get_basename(other_file);
        migrate_position(a, old_filename, new_filename);
        g_free(old_filename);
        g_free(new_filename);
    }
    schedule_reload(a);
}

static void start_desktop_monitor(App *a) {
    GFile *dir = g_file_new_for_path(a->desktop_path);
    GError *error = NULL;
    a->desktop_monitor = g_file_monitor_directory(dir, G_FILE_MONITOR_WATCH_MOVES, NULL, &error);
    if (!a->desktop_monitor) {
        g_printerr("%s: no se pudo monitorear %s: %s\n", APP_NAME, a->desktop_path,
                   error ? error->message : "error desconocido");
        g_clear_error(&error);
    } else {
        g_signal_connect(a->desktop_monitor, "changed", G_CALLBACK(on_desktop_changed), a);
    }
    g_object_unref(dir);
}

static void build_ui(App *a) {
    a->window = gtk_window_new(GTK_WINDOW_TOPLEVEL);
    gtk_window_set_title(GTK_WINDOW(a->window), APP_NAME);
    gtk_window_set_decorated(GTK_WINDOW(a->window), FALSE);
    gtk_window_set_resizable(GTK_WINDOW(a->window), FALSE);
    gtk_window_set_skip_taskbar_hint(GTK_WINDOW(a->window), TRUE);
    gtk_window_set_skip_pager_hint(GTK_WINDOW(a->window), TRUE);
    gtk_window_set_focus_on_map(GTK_WINDOW(a->window), FALSE);
    gtk_window_set_accept_focus(GTK_WINDOW(a->window), FALSE);

    GdkScreen *screen = gtk_widget_get_screen(a->window);
    GdkVisual *visual = gdk_screen_get_rgba_visual(screen);
    if (visual)
        gtk_widget_set_visual(a->window, visual);
    gtk_widget_set_app_paintable(a->window, TRUE);

    gtk_layer_init_for_window(GTK_WINDOW(a->window));
    gtk_layer_set_namespace(GTK_WINDOW(a->window), APP_NAMESPACE);
    gtk_layer_set_layer(GTK_WINDOW(a->window), GTK_LAYER_SHELL_LAYER_BOTTOM);
    gtk_layer_set_anchor(GTK_WINDOW(a->window), GTK_LAYER_SHELL_EDGE_TOP, TRUE);
    gtk_layer_set_anchor(GTK_WINDOW(a->window), GTK_LAYER_SHELL_EDGE_BOTTOM, TRUE);
    gtk_layer_set_anchor(GTK_WINDOW(a->window), GTK_LAYER_SHELL_EDGE_LEFT, TRUE);
    gtk_layer_set_anchor(GTK_WINDOW(a->window), GTK_LAYER_SHELL_EDGE_RIGHT, TRUE);
    gtk_layer_set_exclusive_zone(GTK_WINDOW(a->window), 0);
    gtk_layer_set_keyboard_mode(GTK_WINDOW(a->window), GTK_LAYER_SHELL_KEYBOARD_MODE_NONE);

    a->fixed = gtk_fixed_new();
    gtk_widget_set_name(a->fixed, "desktop-icons-root");
    gtk_widget_set_hexpand(a->fixed, TRUE);
    gtk_widget_set_vexpand(a->fixed, TRUE);
    gtk_widget_add_events(a->window, GDK_BUTTON_PRESS_MASK);
    gtk_widget_add_events(a->fixed, GDK_BUTTON_PRESS_MASK);
    g_signal_connect(a->window, "button-press-event", G_CALLBACK(on_desktop_button_press), a);
    g_signal_connect(a->fixed, "button-press-event", G_CALLBACK(on_desktop_button_press), a);
    g_signal_connect(a->window, "map-event", G_CALLBACK(on_window_map), a);
    gtk_container_add(GTK_CONTAINER(a->window), a->fixed);
    g_signal_connect(a->fixed, "size-allocate", G_CALLBACK(on_fixed_size_allocate), a);
    g_signal_connect(a->window, "size-allocate", G_CALLBACK(on_window_size_allocate), a);

    a->css = gtk_css_provider_new();
    gtk_css_provider_load_from_data(a->css,
        "window, #desktop-icons-root { background-color: transparent; }\n"
        "window { box-shadow: none; }\n"
        ".icon-cell {\n"
        "  background-color: transparent;\n"
        "  border-radius: 10px;\n"
        "  padding: 4px;\n"
        "}\n"
        ".icon-cell.hovered {\n"
        "  background-color: rgba(49,50,68,0.91);\n"
        "}\n"
        ".icon-cell.selected {\n"
        "  background-color: rgba(69,71,90,0.91);\n"
        "  border: 1px solid rgba(137,180,250,0.65);\n"
        "}\n"
        ".icon-label {\n"
        "  color: #cdd6f4;\n"
        "  font-size: 11px;\n"
        "  text-shadow: 0 1px 2px rgba(0,0,0,0.90);\n"
        "}\n"
        "#desktop-icons-root.profile-small .icon-label { font-size: 10px; }\n"
        "#desktop-icons-root.profile-large .icon-label { font-size: 12px; }\n"
        "menu#desktop-context-menu {\n"
        "  background-color: rgba(30,30,46,0.91);\n"
        "  border: none; border-radius: 12px; padding: 4px;\n"
        "}\n"
        "menu#desktop-context-submenu {\n"
        "  color: #cdd6f4; background-color: rgba(30,30,46,0.91); background-image: none;\n"
        "  border: none; border-radius: 12px; padding: 4px;\n"
        "}\n"
        "menu#desktop-context-menu menuitem, menu#desktop-context-submenu menuitem {\n"
        "  color: #cdd6f4; font-size: 11.7px; padding: 5px 9px; border: none; border-radius: 8px;\n"
        "}\n"
        "menu#desktop-context-menu menuitem:hover, menu#desktop-context-submenu menuitem:hover {\n"
        "  background-color: rgba(49,50,68,0.91); color: #cdd6f4; border: none;\n"
        "}\n",
        -1, NULL);
    gtk_style_context_add_provider_for_screen(screen, GTK_STYLE_PROVIDER(a->css),
                                              GTK_STYLE_PROVIDER_PRIORITY_APPLICATION);
    if (a->profile == PROFILE_SMALL)
        gtk_style_context_add_class(gtk_widget_get_style_context(a->fixed), "profile-small");
    else if (a->profile == PROFILE_LARGE)
        gtk_style_context_add_class(gtk_widget_get_style_context(a->fixed), "profile-large");

    g_signal_connect(a->window, "destroy", G_CALLBACK(gtk_main_quit), NULL);
}

static char *resolve_desktop_path(void) {
    const char *special = g_get_user_special_dir(G_USER_DIRECTORY_DESKTOP);
    if (special && *special)
        return g_strdup(special);
    return g_build_filename(g_get_home_dir(), "Desktop", NULL);
}

static void app_cleanup(App *a) {
    if (!a)
        return;
    if (a->reload_source) {
        g_source_remove(a->reload_source);
        a->reload_source = 0;
    }
    if (a->layout_source) {
        g_source_remove(a->layout_source);
        a->layout_source = 0;
    }
    if (a->submenu_delay_source) {
        g_source_remove(a->submenu_delay_source);
        a->submenu_delay_source = 0;
    }
    if (a->submenu_anim_source) {
        g_source_remove(a->submenu_anim_source);
        a->submenu_anim_source = 0;
    }
    g_clear_pointer(&a->view_trigger_event, gdk_event_free);
    a->active_menu = NULL;
    a->view_item = NULL;
    a->hover_item = NULL;
    a->manual_hover_item = NULL;
    a->active_submenu = NULL;
    if (a->items) {
        clear_items(a);
        g_ptr_array_free(a->items, TRUE);
        a->items = NULL;
    }
    if (a->hypr_check_source) {
        g_source_remove(a->hypr_check_source);
        a->hypr_check_source = 0;
    }
    if (a->hypr_monitor) {
        g_file_monitor_cancel(a->hypr_monitor);
        g_clear_object(&a->hypr_monitor);
    }
    if (a->desktop_monitor) {
        g_file_monitor_cancel(a->desktop_monitor);
        g_clear_object(&a->desktop_monitor);
    }
    release_instance(a);
    g_clear_pointer(&a->desktop_path, g_free);
    g_clear_pointer(&a->runtime_dir, g_free);
    g_clear_pointer(&a->lock_path, g_free);
    g_clear_pointer(&a->pid_path, g_free);
    g_clear_pointer(&a->startup_lock_path, g_free);
    g_clear_pointer(&a->hypr_socket_path, g_free);
    if (a->positions) {
        g_hash_table_destroy(a->positions);
        a->positions = NULL;
    }
    g_clear_pointer(&a->positions_path, g_free);
    g_clear_pointer(&a->profile_path, g_free);
    if (a->css) {
        g_object_unref(a->css);
        a->css = NULL;
    }
}

int main(int argc, char **argv) {
    if (argc > 1 &&
        (g_strcmp0(argv[1], "--help") == 0 || g_strcmp0(argv[1], "-h") == 0)) {
        g_print("Uso: %s\n\nIconos de escritorio para Hyprland/Wayland.\n", APP_NAME);
        g_print("Requiere HYPRLAND_INSTANCE_SIGNATURE y una sesión Wayland activa.\n");
        return 0;
    }
    if (argc > 1 && (g_strcmp0(argv[1], "--version") == 0 || g_strcmp0(argv[1], "-V") == 0)) {
        g_print("%s 0.2.2\n", APP_NAME);
        return 0;
    }

    gtk_init(&argc, &argv);

    app = g_new0(App, 1);
    app->lock_fd = -1;
    app->profile = PROFILE_MEDIUM;
    app->items = g_ptr_array_new_with_free_func(free_item);
    app->positions = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, g_free);

    const char *signature = g_getenv("HYPRLAND_INSTANCE_SIGNATURE");
    if (!signature || !*signature) {
        g_printerr("%s: falta HYPRLAND_INSTANCE_SIGNATURE; no se inicia\n", APP_NAME);
        app_cleanup(app);
        g_free(app);
        app = NULL;
        return 1;
    }
    app->hypr_socket_path = hypr_socket_path_for_signature(signature);
    if (!g_file_test(app->hypr_socket_path, G_FILE_TEST_EXISTS)) {
        g_printerr("%s: no existe el socket de Hyprland: %s\n", APP_NAME, app->hypr_socket_path);
        app_cleanup(app);
        g_free(app);
        app = NULL;
        return 1;
    }

    if (!ensure_single_instance(app)) {
        app_cleanup(app);
        g_free(app);
        app = NULL;
        return 1;
    }

    app->desktop_path = resolve_desktop_path();
    if (!app->desktop_path || !g_file_test(app->desktop_path, G_FILE_TEST_IS_DIR)) {
        g_printerr("%s: no existe la carpeta de escritorio: %s\n", APP_NAME,
                   app->desktop_path ? app->desktop_path : "(sin ruta)");
        g_printerr("%s: no se crea automáticamente; indicá una carpeta válida con xdg-user-dir.\n", APP_NAME);
        app_cleanup(app);
        g_free(app);
        app = NULL;
        return 1;
    }

    char *state_dir = g_build_filename(g_get_user_state_dir(), APP_NAME, NULL);
    if (g_mkdir_with_parents(state_dir, 0700) != 0) {
        g_printerr("%s: no se pudo crear %s: %s; no se guardarán posiciones\n",
                   APP_NAME, state_dir, g_strerror(errno));
    } else {
        app->positions_path = g_build_filename(state_dir, "positions", NULL);
        app->profile_path = g_build_filename(state_dir, "size-profile", NULL);
        load_positions(app);
        load_profile(app);
    }
    g_free(state_dir);

    build_ui(app);
    load_items(app);
    start_desktop_monitor(app);
    start_hypr_monitor(app);
    gtk_widget_show_all(app->window);
    /* GtkFixed solo encola relayout al mover hijos si ya es visible. */
    layout_items(app);
    gtk_widget_queue_resize(app->fixed);

    g_unix_signal_add(SIGTERM, on_signal, app);
    g_unix_signal_add(SIGINT, on_signal, app);

    gtk_main();

    app_cleanup(app);
    g_free(app);
    app = NULL;
    return 0;
}
