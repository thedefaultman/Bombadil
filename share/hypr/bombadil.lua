-- Bombadil's part of the Hyprland config. It lives in the package and follows its updates, so a change made here
-- is replaced at the next one. ~/.config/hypr/hyprland.lua loads this file and holds your own lines after it.
-- The shell is the Quickshell bar; the agent daemon starts with it.
-- "auto" goes by the size of the panel: Hyprland draws at 1, 1.5 or 2 (or the nearest that fits the pixels), so words
-- are not tiny on a laptop's dense screen. For another scale put a line like this in your file, with the number.
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = "auto" })
-- A QEMU or virtio guest reports the size of the host window it started in (often 640x480) as
-- the preferred mode and never moves off it. 1920x1080 is always in the virtual display's list.
hl.monitor({ output = "Virtual-1", mode = "1920x1080@60", position = "auto", scale = 1 })
-- The size of the words a person chose for a screen, on the quick settings card (~/.config/bombadil/screens.lua, a table of
-- a screen's name and its scale). Its scale wins over the rules above, and the mode and place a screen has from them stay;
-- a line in your own file wins over it. A file that cannot be read, or says something else, changes nothing.
local chosen = {}
pcall(function()
    local base = os.getenv("BOMBADIL_CONFIG")
        or (os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")) .. "/bombadil"
    local read = loadfile(base .. "/screens.lua", "t", {})   -- (no names to call: it can only be a table)
    for name, scale in pairs(read and read() or {}) do
        if type(name) == "string" and name:match("^[%w_.-]+$") and type(scale) == "number" and scale >= 1 and scale <= 3 then
            chosen[name] = scale
            hl.monitor({ output = name, scale = scale })
        end
    end
end)
-- A projector says no size, and some televisions say the shape of the picture (160 by 90 mm) for it. "auto" takes both
-- for a very dense screen and draws at 2: 960 by 540 of a 1080p one. They get 1. A 4K one keeps its 2.
local function without_a_size(m)
    local w, h = m.physical_width, m.physical_height
    if chosen[m.name] then return end
    if m.scale == 2 and m.height <= 1440 and (w == 0 or h == 0 or (w == 160 and (h == 90 or h == 100))) then
        hl.monitor({ output = m.name, scale = 1 })
    end
end
-- (Reading the config again forgets that line, so it is looked at again then.)
hl.on("config.reloaded", function()
    pcall(function() for _, m in ipairs(hl.get_monitors()) do without_a_size(m) end end)
end)

-- The graphics card, read from /sys. The kernel's own drivers need nothing from here; NVIDIA's asks for two lines when
-- it is the only card (https://wiki.hypr.land/nvidia/). Beside an Intel or AMD chip it gets neither: the desktop runs on
-- that chip, and the two would send video and OpenGL to the other card.
local function graphics()
    local sys = os.getenv("BOMBADIL_SYS") or "/sys"    -- (a test reads a made-up machine)
    local function read(path)
        local file = io.open(sys .. "/class/drm/" .. path, "r")
        if not file then return "" end
        local text = file:read("*a")
        file:close()
        return text or ""
    end
    -- How many built-in screens a card has connected.
    local function panels(card)
        local count = 0
        for _, kind in ipairs({ "eDP", "LVDS", "DSI" }) do
            for n = 1, 8 do
                if read(card .. "-" .. kind .. "-" .. n .. "/status"):find("^connected") then count = count + 1 end
            end
        end
        return count
    end
    local nvidia, others = {}, {}
    for n = 0, 15 do
        local card = "card" .. n
        local device = read(card .. "/device/uevent")
        -- (a virtual screen, or one on a USB adapter, is no graphics card: it is not on the PCI bus)
        if device:find("PCI_ID=", 1, true) then
            table.insert(device:find("DRIVER=nvidia\n", 1, true) and nvidia or others, card)
        end
    end
    if #nvidia == 0 then return end
    if #others == 0 then
        hl.env("LIBVA_DRIVER_NAME", "nvidia")
        hl.env("__GLX_VENDOR_LIBRARY_NAME", "nvidia")
        return
    end
    -- Hyprland (aquamarine) draws on the card with the most built-in screens, else on the one the firmware started
    -- with. That is right except when both cards say they have the laptop's screen, as some that can hand it from one
    -- to the other do: it then takes the first on the bus, which is usually the NVIDIA one. Only then, name the order.
    local on_nvidia, on_others = 0, 0
    for _, card in ipairs(nvidia) do on_nvidia = math.max(on_nvidia, panels(card)) end
    for _, card in ipairs(others) do on_others = math.max(on_others, panels(card)) end
    if on_others > 0 and on_others == on_nvidia and not os.getenv("AQ_DRM_DEVICES") then
        table.sort(others, function(a, b) return panels(a) > panels(b) end)
        local order = {}
        for _, card in ipairs(others) do table.insert(order, "/dev/dri/" .. card) end
        for _, card in ipairs(nvidia) do table.insert(order, "/dev/dri/" .. card) end
        hl.env("AQ_DRM_DEVICES", table.concat(order, ":"))
    end
end
pcall(graphics)   -- whatever goes wrong here, the desktop starts as if it had not been asked

-- foot (the terminal and the drawer) copies what the mouse selects and pastes on a right-click: its settings are
-- share/xdg/foot/foot.ini, read unless there is a ~/.config/foot/foot.ini of your own.
local function settings_of_ours()
    local own = "/usr/share/bombadil/share/xdg"
    local dirs = os.getenv("XDG_CONFIG_DIRS")
    if not dirs or dirs == "" then dirs = "/etc/xdg" end
    if not (":" .. dirs .. ":"):find(":" .. own .. ":", 1, true) then hl.env("XDG_CONFIG_DIRS", own .. ":" .. dirs) end
end
pcall(settings_of_ours)   -- (like the graphics above: the desktop starts whatever goes wrong here)

-- The agent daemon and the bar run as user services, so systemd starts either again if it dies (Restart=always).
-- They need the session's environment first.
hl.on("hyprland.start", function()
    -- One after the other, each whatever became of the one before (";", not "&&"). The lock comes before the bar: a
    -- desktop that comes back in the same boot (a crash, a log out) must not show what is on the desk to whoever is
    -- there. It does nothing on the first start of a boot or without a password, and it never gets more than 9 seconds.
    -- The bar is stopped first: after a log out systemd tries to start it again every second, and it would be up as soon
    -- as there is a screen, before the lock.
    -- After a crash of Hyprland (run-hyprland left the mark) the daemon is still there, maybe in the middle of an ask:
    -- it is started only if it is gone, and finds the new desktop by itself (hypr.py). The mark is taken first, so
    -- that a hook of a desktop that has crashed again cannot take the next one's. Getting here is also what
    -- run-hyprland counts as having come up.
    hl.exec_cmd("c=; rm $XDG_RUNTIME_DIR/bombadil/after-crash 2>/dev/null && c=1; rm -f $XDG_RUNTIME_DIR/bombadil/starts; systemctl --user --no-block stop bombadil-shell; systemctl --user import-environment; timeout 9 bombadil-lock --again; if [ $c ]; then systemctl --user start bombadil-agentd; systemctl --user restart bombadil-shell; else systemctl --user restart bombadil-agentd bombadil-shell; fi")
    -- Dims, locks and turns the screen off when nobody is there. On its own, so nothing waits for it.
    hl.exec_cmd("systemctl --user import-environment && systemctl --user restart bombadil-idle.service")
    -- A lid that was closed before the desktop started fires no switch: with no other screen the session locks here,
    -- since a plugged-in laptop now stays awake that way.
    hl.exec_cmd("bombadil-key lid-check")
    -- What was copied stays when the window it was copied from closes (wl-clip-persist; secrets are left alone).
    hl.exec_cmd("systemctl --user import-environment && systemctl --user restart bombadil-clipboard.service")
    -- No notification daemon is started: the bar's NotificationServer owns org.freedesktop.Notifications on the
    -- session bus, and a second owner (mako, dunst) would take web pages' notifications away from the line.
    -- One foot server for the coding sessions' windows, so a session's window rises at once.
    hl.exec_cmd("foot --server")
    -- The desktop's portals (screen sharing, the file chooser) pick which of them to use once, from what they see when
    -- they start. Something that starts before this hook can bring xdg-desktop-portal up with no XDG_CURRENT_DESKTOP,
    -- and then the one for Hyprland is never started: screen sharing is not there until it starts again. So with the
    -- session's environment in, the ones that run start again, and one that gave up may try again. One unit a call:
    -- systemd does nothing for any of a list when one of them is not installed.
    hl.exec_cmd("systemctl --user import-environment; systemctl --user reset-failed 'xdg-desktop-portal*'; systemctl --user try-restart xdg-desktop-portal-gtk.service; systemctl --user try-restart xdg-desktop-portal-hyprland.service; systemctl --user try-restart xdg-desktop-portal.service")
    -- Mail's service is a user unit that starts at login, before this session has a screen, and
    -- Thunderbird, which it keeps unseen, needs one: hand the unit this session's and start it again.
    hl.exec_cmd("systemctl --user import-environment WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE XDG_CURRENT_DESKTOP"
        .. " && systemctl --user restart bombadil-mail.service")
    -- The browser service starts at login too, and opening a page for it needs the same: this session's
    -- Wayland display to start Chromium on, and its Hyprland instance to slide the panel in.
    hl.exec_cmd("systemctl --user import-environment WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE XDG_CURRENT_DESKTOP"
        .. " && systemctl --user restart bombadil-browserd.service")
    -- First boot happens in the pill: agentd asks which AI and signs in through the browser panel.
end)

hl.config({
    general = {
        gaps_in = 6,
        gaps_out = 12,
        border_size = 1,
        col = {
            active_border = "rgba(d97757ee)",
            inactive_border = "rgba(2a2f36ee)",
        },
        layout = "dwindle",
    },
    decoration = {
        rounding = 12,
        blur = { enabled = true, size = 6, passes = 2 },
    },
    animations = { enabled = true },
    misc = {
        disable_hyprland_logo = true,
        disable_splash_rendering = true,
        -- The ground, until the bar's wallpaper (shell/Wallpaper.qml) is up and wherever it does not
        -- reach. 0xAARRGGBB: without the alpha byte the colour is clear and Hyprland draws black.
        background_color = 0xff101214,
        -- A lock screen that crashed can be started again. Without this the only way back in is another console.
        allow_session_lock_restore = true,
        -- A dark screen lights at a key, even if whatever turned it off (the lid, the idle timer) is not there to undo it.
        key_press_enables_dpms = true,
    },
    -- Hyprland opens windows of its own: news after an update of it, and twice a year a request for a donation. What an
    -- update changed is on Bombadil's line, and nothing pops up by itself.
    ecosystem = { no_update_news = true, no_donation_nag = true },
    input = {
        kb_layout = "us",
        follow_mouse = 1,
        -- A laptop's touchpad: the page follows the fingers, a tap is a click, and a palm does nothing while you type.
        touchpad = { natural_scroll = true, tap_to_click = true, disable_while_typing = true },
    },
})

hl.curve("ease", { type = "bezier", points = { {0.16, 1}, {0.3, 1} } })
hl.animation({ leaf = "windows", enabled = true, speed = 4, bezier = "ease", style = "slide" })
hl.animation({ leaf = "specialWorkspace", enabled = true, speed = 5, bezier = "ease", style = "slidevert" })
hl.animation({ leaf = "fade", enabled = true, speed = 4, bezier = "ease" })
-- The bar is a layer, and Hyprland slides a layer to its new place whenever it is resized, which
-- is every time a picture appears or grows: the pill dipped and swung back for half a second each
-- time. Layers (the bar) just take their new size.
hl.animation({ leaf = "layers", enabled = false })

-- Panels are special workspaces; os-mcp toggles them. They also have keys.
hl.bind("SUPER + B", hl.dsp.workspace.toggle_special("browser"))
hl.bind("SUPER + T", hl.dsp.workspace.toggle_special("terminal"))
hl.bind("SUPER + F", hl.dsp.workspace.toggle_special("files"))
hl.bind("SUPER + Q", hl.dsp.window.close())
hl.bind("ALT + F4", hl.dsp.window.close())   -- what it means everywhere else
-- A terminal on the desktop: plain `foot` opens inside the drawer that shows and goes with it.
hl.bind("SUPER + Return", hl.dsp.exec_cmd("bombadil terminal"))
-- Tap Super alone: the pill takes the keyboard (a second tap gives it back). It fires on
-- release, and Hyprland drops it when another key, a click or a drag happened meanwhile.
-- The bar registers these as global shortcuts (shell/PillKeys.qml), so the key reaches the pill at
-- once: `bombadil pill` is a Python start and a round trip through agentd, and on a busy machine
-- the first letters typed after the tap went to the window underneath. The shortcut's name says
-- which edge the bar listens to ("release" for a tap, "press" for Alt+Space), and Hyprland does
-- nothing, silently, for a name the bar has not registered: change the two together.
hl.bind("SUPER + SUPER_L", hl.dsp.global("bombadil:pill-release"), { release = true })
hl.bind("SUPER + SUPER_R", hl.dsp.global("bombadil:pill-release"), { release = true })
-- Alt+Space does the same where Super never arrives: a VM window on Windows keeps the Windows key
-- for its Start menu.
hl.bind("ALT + space", hl.dsp.global("bombadil:pill-press"))
-- Hold Super+Space and talk (talk.py): let go to send. A global shortcut hears both the press and the release.
hl.bind("SUPER + space", hl.dsp.global("bombadil:talk"))
-- Stop from anywhere: ends the running turn and everything it started, sudo'd commands too.
hl.bind("SUPER + Escape", hl.dsp.exec_cmd("bombadil stop"))
-- If the bar itself hangs: start it again.
hl.bind("SUPER + CTRL + Escape", hl.dsp.exec_cmd("systemctl --user restart bombadil-shell"))

-- The laptop's own keys. bombadil-key makes the change itself, so they work with the bar down, and then the bar shows
-- the level. locked: they work on the lock screen too. repeating: holding the key goes on.
hl.bind("XF86AudioRaiseVolume", hl.dsp.exec_cmd("bombadil-key volume-up"), { locked = true, repeating = true })
hl.bind("XF86AudioLowerVolume", hl.dsp.exec_cmd("bombadil-key volume-down"), { locked = true, repeating = true })
hl.bind("XF86AudioMute", hl.dsp.exec_cmd("bombadil-key mute"), { locked = true })
hl.bind("XF86AudioMicMute", hl.dsp.exec_cmd("bombadil-key mic-mute"), { locked = true })
hl.bind("XF86MonBrightnessUp", hl.dsp.exec_cmd("bombadil-key brightness-up"), { locked = true, repeating = true })
hl.bind("XF86MonBrightnessDown", hl.dsp.exec_cmd("bombadil-key brightness-down"), { locked = true, repeating = true })
-- (some keyboards send Play for their one key, some Pause: both play and pause)
hl.bind("XF86AudioPlay", hl.dsp.exec_cmd("bombadil-key play"), { locked = true })
hl.bind("XF86AudioPause", hl.dsp.exec_cmd("bombadil-key play"), { locked = true })
hl.bind("XF86AudioNext", hl.dsp.exec_cmd("bombadil-key next"), { locked = true })
hl.bind("XF86AudioPrev", hl.dsp.exec_cmd("bombadil-key previous"), { locked = true })
-- A picture of the screen, in Pictures/Screenshots and on the clipboard. Not on the lock screen.
hl.bind("Print", hl.dsp.exec_cmd("bombadil-key screenshot"))
-- Lock now. (bombadil-key runs bombadil-lock and has the bar say why when it cannot: no password yet.)
hl.bind("SUPER + L", hl.dsp.exec_cmd("bombadil-key lock"))
-- The lid. logind decides about sleep; this is what the screens do: with another one connected the inner one goes off,
-- without one the session locks and the screen goes dark. "Lid Switch" is the kernel's name for it.
hl.bind("switch:on:Lid Switch", hl.dsp.exec_cmd("bombadil-key lid-close"), { locked = true })
hl.bind("switch:off:Lid Switch", hl.dsp.exec_cmd("bombadil-key lid-open"), { locked = true })
-- A screen that is plugged in or out while the lid is closed (a dock): the same. With the lid open this does nothing.
hl.on("monitor.added", function(m)
    pcall(without_a_size, m)
    hl.exec_cmd("bombadil-key screens-changed")
end)
hl.on("monitor.removed", function() hl.exec_cmd("bombadil-key screens-changed") end)

-- Generated apps float, centered, so they appear as a card over the desktop.
hl.window_rule({
    name = "bombadil-apps",
    match = { class = "^(bombadil-app-.*)$" },
    float = true,
    center = true,
    size = "540 660",
})

-- A coding session's window (foot on its zellij session, dev.py) rises large in the middle, clear
-- of the pill. It is only a viewer: closing it leaves the session running.
hl.window_rule({
    name = "bombadil-sessions",
    match = { class = "^(bombadil-session-.*)$" },
    float = true,
    center = true,
    size = "(monitor_w*0.86) (monitor_h*0.8)",
})

-- A video call's window (calls.py: the panel's Chromium, started with --app) opens on the desktop the same way.
-- Chromium names it after the page's address, never bombadil-browser, so the panel's rule below leaves it alone.
hl.window_rule({
    name = "bombadil-calls",
    match = { class = "^(chrome-.*-Default)$" },
    float = true,
    center = true,
    size = "(monitor_w*0.86) (monitor_h*0.8)",
})

-- Panel apps open straight into their panel; os-mcp (hypr.py) only launches and toggles.
-- A window of the browser itself has Chromium's name at the end of its title, in every language and from before it
-- opens. What is left of the class is a small window a page opened, a call's picture-in-picture: it has the page's
-- title, and stays on the desktop above the others, where the call is (hypr.BROWSER_TITLE is the same pattern).
hl.window_rule({ name = "panel-browser", match = { class = "^(bombadil-browser)$", title = "^(.*Chromium.?)$" }, workspace = "special:browser silent" })
hl.window_rule({ name = "page-floats", match = { class = "^(bombadil-browser)$", title = "negative:^(.*Chromium.?)$" }, float = true, pin = true })
hl.window_rule({ name = "panel-terminal", match = { class = "^(bombadil-terminal)$" }, workspace = "special:terminal silent" })
hl.window_rule({ name = "panel-files", match = { class = "^(org.gnome.Nautilus)$" }, workspace = "special:files silent" })
-- The details drawer: a turn's commands and output (click the line above the pill), history, Wi-Fi.
hl.window_rule({ name = "panel-details", match = { class = "^(bombadil-details)$" }, workspace = "special:details silent" })

-- Thunderbird is Mail's engine and is never seen: every window it opens (the main one, a compose window
-- the add-on makes for a reply) goes to a special workspace nobody opens, and never takes focus. The class
-- is matched without case, and as the Flatpak and the distribution's own names ("org.mozilla.thunderbird",
-- "net.thunderbird.Thunderbird"). The workspace is not one of hypr.PANELS, so nothing offers or toggles it.
hl.window_rule({ name = "mail-engine", match = { class = "(?i)^(.*\\.)?thunderbird.*$" }, workspace = "special:mail-engine silent" })
