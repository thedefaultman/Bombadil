-- Bombadil's part of the Hyprland config. It lives in the package and follows its updates, so a change made here
-- is replaced at the next one. ~/.config/hypr/hyprland.lua loads this file and holds your own lines after it.
-- The shell is the Quickshell bar; the agent daemon starts with it.
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1 })
-- A QEMU or virtio guest reports the size of the host window it started in (often 640x480) as
-- the preferred mode and never moves off it. 1920x1080 is always in the virtual display's list.
hl.monitor({ output = "Virtual-1", mode = "1920x1080@60", position = "auto", scale = 1 })

-- The agent daemon and the bar run as user services, so systemd starts either again if it dies (Restart=always).
-- They need the session's environment first.
hl.on("hyprland.start", function()
    hl.exec_cmd("systemctl --user import-environment && systemctl --user restart bombadil-agentd bombadil-shell")
    -- No notification daemon is started: the bar's NotificationServer owns org.freedesktop.Notifications on the
    -- session bus, and a second owner (mako, dunst) would take web pages' notifications away from the line.
    -- One foot server for the coding sessions' windows, so a session's window rises at once.
    hl.exec_cmd("foot --server")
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
    },
    input = { kb_layout = "us", follow_mouse = 1 },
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
-- Stop from anywhere: ends the running turn and everything it started, sudo'd commands too.
hl.bind("SUPER + Escape", hl.dsp.exec_cmd("bombadil stop"))
-- If the bar itself hangs: start it again.
hl.bind("SUPER + CTRL + Escape", hl.dsp.exec_cmd("systemctl --user restart bombadil-shell"))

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
