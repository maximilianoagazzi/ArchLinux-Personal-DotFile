-- Preferencias de modo al abrir aplicaciones (Hyprland 0.56.2 / Lua).
--
-- Editá esta lista: class debe coincidir exactamente con initial_class que
-- Hyprland publica para la ventana. Modos válidos: tile, float, fullscreen,
-- maximize. persistent = true solo está permitido para ventanas float y
-- restaura su tamaño flotante por clase+título (no su posición).
-- Las entradas que no estén acá conservan el comportamiento normal.
--
-- Nota de alcance: Htop y btop se lanzan desde Wofi como `foot -e htop/btop`.
-- Comparten initial_class `foot` con la entrada Console y con otros terminales;
-- una regla solo por clase no puede flotar esos dos sin flotar todos los foot.
-- Por eso no se agrega una regla amplia para `foot`; las tres ventanas quedan
-- con el comportamiento predeterminado hasta confirmar un identificador propio.

local app_modes = {
    -- Calculadora: ventana flotante; recordar tamaño flotante.
    { app = "Calculator", class = "org.kde.kcalc", mode = "float", persistent = true },

    -- Estas tres entradas comparten initial_class `foot` y no se pueden
    -- aplicar independientemente con un match solo por clase. Quedan visibles
    -- en la tabla como preferencias pendientes, pero enabled=false evita que
    -- se genere una regla demasiado amplia hasta resolver esa colisión.
    { app = "Console",    class = "foot", mode = "tile", enabled = false },
    { app = "Htop",       class = "foot", mode = "float", persistent = true, enabled = false },
    { app = "Task Manager", class = "foot", mode = "float", persistent = true, enabled = false },

    -- Las demás apps de Wofi elegibles se fuerzan a mosaico.
    { app = "Archives",      class = "org.kde.ark",                    mode = "tile" },
    { app = "Clock",         class = "org.kde.kclock",         mode = "tile" },
    { app = "CMake",         class = "cmake-gui",              mode = "tile" },
    { app = "Code - OSS",    class = "code-oss",               mode = "tile" },
    { app = "Explorer",      class = "org.kde.dolphin",                mode = "tile" },
    { app = "Firefox",       class = "firefox",                mode = "tile" },
    { app = "Images",        class = "org.kde.gwenview",       mode = "tile" },
    { app = "Media Player",  class = "mpv",                    mode = "tile" },
    { app = "Network",       class = "nm-connection-editor",   mode = "tile" },
    { app = "Notes",         class = "org.kde.kate",                   mode = "tile" },
    { app = "Paint",         class = "org.kde.kolourpaint",            mode = "tile" },
    { app = "PDF Viewer",    class = "org.kde.okular",                 mode = "tile" },
    { app = "Settings",      class = "nwg-look",               mode = "tile" },
    { app = "Spotify",       class = "spotify",                mode = "tile" },
    { app = "Weather",       class = "org.kde.kweather",       mode = "tile" },
}

local effects = {
    tile       = "tile",
    float      = "float",
    fullscreen = "fullscreen",
    maximize   = "maximize",
}

local seen_classes = {}
for _, app in ipairs(app_modes) do
    assert(effects[app.mode], "Modo desconocido para " .. app.app .. ": " .. tostring(app.mode))
    assert(not app.persistent or app.mode == "float", "persistent solo corresponde a float: " .. app.app)

    if app.enabled ~= false then
        assert(not seen_classes[app.class], "Clase duplicada en app_modes: " .. app.class)
        seen_classes[app.class] = true

        -- RE2: escapar puntos de app-id (p. ej. org.kde.kcalc) y anclar ambos lados.
        local class_pattern = "^(" .. app.class:gsub("%.", "\\.") .. ")$"
        local rule = {
            name  = "app-mode-" .. app.class:gsub("[^%w]+", "-"),
            match = { initial_class = class_pattern },
            [effects[app.mode]] = true,
        }

        if app.persistent then
            rule.persistent_size = true
        end

        hl.window_rule(rule)
    end
end
