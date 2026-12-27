# Hardware

> **Status:** Partly shipped. On `main`: one image for computers with and without NVIDIA graphics, driver sets carried on the stick, safe graphics, the laptop's keys, lid and power button, the lock screen, idle and sleep, Bluetooth, power profiles, and "this computer". Designed only: Secure Boot, a fingerprint for the lock, and hibernation. No part of this has run on a real computer ([what only a real laptop can prove](#what-only-a-real-laptop-can-prove)).  
> **Code:** `src/bombadil/hardware.py`, `src/bombadil/awake.py`, `src/bombadil/lid_grace.py`, `bin/bombadil-lid-grace`, `src/bombadil/lowbattery.py`, `packaging/bombadil/root/usr/share/bombadil/enable.system`, `scripts/driver-sets.sh`, `packaging/bombadil/root/usr/bin/` (`bombadil-key`, `bombadil-lock`, `bombadil-sleep`, and `add_drivers` in `bombadil-install`), `share/hypr/bombadil.lua`, `share/lock/`, `shell/LevelState.qml`, `packaging/bombadil/root/etc/grub.d/11_bombadil_safe_graphics`, `packaging/bombadil/root/usr/share/bombadil/greetd/wait-for-graphics`, `packaging/bombadil/root/usr/lib/systemd/`, `packaging/bombadil/root/usr/lib/udev/rules.d/`, `iso/airootfs/usr/lib/bombadil-live/drivers`, `iso/packages.x86_64`  
> **Design:** [Bombadil, installed](../design/installed-os-brief.md), piece 5, and ["The machine" and the lid in the passenger brief](../design/passenger-brief.md)  
> **Verified:** 2026-12-25, against the branch that adds this page, by reading the code. Run in containers: the lock, the idle steps and what keeps the computer awake, under sway or against a real `logind`; whole installs with both driver sets on a disk file, with a stand-in for `grub-install`; and the live build of Broadcom's driver. Run in a virtual machine, on the live image: the lock with a wrong password, with `hyprlock` killed and with Hyprland killed, a volume key, the idle watch and "this computer"; and the desktop from the stick's safe graphics entry. Read in the source of other projects and not run: which screens Hyprland draws at 2, how long GRUB waits and which keys it knows, what NetworkManager asks of Broadcom's driver, when an NVIDIA chip turns itself off, and when logind looks at a closed lid. What the page says of a closed lid and the charger was read again on 2026-12-26, after the change that keeps a plugged-in laptop awake, against `50-bombadil.conf`, `80-bombadil-lid-power.rules`, `bombadil-key` and `awake.py`. Nothing ran on a real computer. On 2026-12-26 the lines on the screen scale, the idle time and the lid choice were added from the change that adds [quick settings](quick-settings.md), with its tests; nothing was run on a computer. The lines on the minute a closed lid waits after the charger goes and on what the card writes for the lid were read the same day in the code that fixed that change, with no test run, and nothing run on a computer or against a real `logind`.

This piece is what makes one image work on a computer nobody has seen before. Bombadil starts on what Linux itself drives, adds the two drivers that Linux does not have only to the computers that need them, and gives the person one place to see what works. It also owns what a laptop has and a virtual machine does not: brightness and sound keys, a lid, a power button, a battery, and a screen that has to lock when its owner walks away. The rule behind all of it is that a missing driver, key or tool never stops the start, the install or the desktop.

## What is built and what is designed

| State | What it holds |
|---|---|
| **On `main`** | Everything on this page unless it says otherwise. |
| **Designed only** | Secure Boot (piece 12 of the installed-OS brief: until then it has to be off), a fingerprint reader for the lock screen, hibernation, and a picture of the battery's day. |

## How it works

### One image, two kinds of computer

Intel and AMD graphics, most Wi-Fi chips, sound and touchpads are driven by the kernel, Mesa and `linux-firmware`, which every image has. Two drivers cannot simply be added to that list, because each one switches off a driver that other computers need: `nvidia-utils` keeps `nouveau` from loading, which older NVIDIA cards and the live stick run on, and `broadcom-wl-dkms` blacklists the drivers in Linux that most Broadcom chips use. So they are not installed in the image. They ride on it as package files, one folder for each set, and are put in only where the hardware asks for them.

```mermaid
flowchart TB
    subgraph build["Building the image"]
        B["scripts/build-iso.sh"] --> DS["scripts/driver-sets.sh: the packages of each set, and what they pull in"]
        DS --> V["verify_drivers: made for the image's own kernel, and installable with no network"]
    end
    V --> F["On the stick: /var/lib/bombadil/drivers/nvidia and /broadcom"]
    subgraph live["The live stick"]
        LD["bombadil-live-drivers.service"]
        NV["NVIDIA stays on nouveau"]
    end
    subgraph install["bombadil-install"]
        HW["python3 -m bombadil.hardware --drivers"] -->|"nvidia, broadcom, or nothing"| AD["add_drivers: pacman, inside the new system"]
        AD --> CK{"Is the module there for the new kernel?"}
        CK -->|"yes"| IN["The set stays, and install.json names it"]
        CK -->|"no"| OUT["The set comes out again; the install goes on with what Linux has"]
    end
    F --> LD
    F --> AD
```

| Set | Holds | Who needs it | On the live stick | On the installed system |
|---|---|---|---|---|
| `nvidia` | `nvidia-open`, `nvidia-utils`, `libva-nvidia-driver` and what they pull in (347 MB of files) | an NVIDIA chip from Turing on (PCI device `0x1e00` and up). Older ones stay on `nouveau`, which NVIDIA's open modules do not replace | never added: the picture on the screen is running on `nouveau` | added by the installer |
| `broadcom` | `broadcom-wl-dkms`, `linux-headers`, and with them `dkms`, `gcc` and `make` (142 MB) | the chips in the table `WL` of `hardware.py`, and only when no driver in Linux gives them a Wi-Fi interface | built for the session by `bombadil-live-drivers.service`, in a copy of the system that is thrown away, because without it there is no network to sign in with | added by the installer. The compiler stays (about 630 MB), because each new kernel needs the module built again |

`bombadil.hardware --drivers` decides by the hardware and not by what runs at the moment, since the stick asks on behalf of the system that is about to be installed. `BOMBADIL_DRIVERS="nvidia broadcom"` or `BOMBADIL_DRIVERS=none` overrides it, which is how the VM test installs the NVIDIA set on a machine without the chip.

A half-installed set is worse than none, so `add_driver` in the installer looks for the module the way the kernel will (`modinfo` for the new system's kernel release), and `drop_driver` removes every package the set brought and its blacklist file when the module is not there. The install goes on either way and says one line. A set also needs room: five times its files and 1 GB more, or it is not begun.

The driver and the kernel have to stay together afterwards too. Programs that were installed on the stick come along to the new disk, and a newer `linux` among them would leave the driver behind. So when a set was added, `linux`, `linux-headers`, `nvidia-open` and `nvidia-utils` stay at the image's version, and the next system update moves them all at once.

### The way to a picture on the screen

```mermaid
flowchart TB
    M["The boot menu"] -->|"Bombadil"| K["The kernel, with its graphics drivers"]
    M -->|"Bombadil (safe graphics)"| N["The kernel with nomodeset: no graphics driver at all"]
    K --> W["wait-for-graphics: greetd waits for the driver, 8 seconds at most"]
    N --> S["simpledrm: the picture the firmware set up"]
    W --> G["greetd starts Hyprland"]
    S --> G
    G --> L["bombadil.lua: scale auto, and two NVIDIA settings when that is the only card"]
```

- **Safe graphics** is for a screen that stays black. On the stick it is the second line of the menu. On the installed system it is the third line of GRUB's menu. `Esc`, tapped again and again, shows that menu. It also shows by itself at the start after one that did not reach the desktop, once the system has started far enough to count its starts, which a new install has not ([recovery](recovery.md#counting-the-starts)). On an encrypted disk GRUB asks for the password before its one second wait for that key, because the part of `grub.cfg` that counts starts opens the disk at the top level ([recovery](recovery.md#counting-the-starts)). So `Esc` is tapped after the password and Enter, when the firmware no longer reads the keys, and no line asks for the password again. `Esc` at the question itself cancels it, and the next tap shows the menu too, but the disk is then still locked: the line that is taken asks for the password, and the ways back have no words. With no password the tapping starts at the maker's logo, where some laptops, ASUS and HP among them, open their own menu with `Esc`. No page tells anyone to use `F4`, although GRUB answers it too: at power-on Samsung laptops give it to Samsung Recovery, which can erase Windows. Shift does nothing on a computer that starts in UEFI mode, which Bombadil needs. The keys and their order were tried in GRUB 2.16's emulator with an encrypted test disk and a `grub.cfg` laid out as an installed one, not yet on a laptop's own firmware. It is made from the normal entry each time `grub.cfg` is written, so it starts the same disk, kernel and initramfs. It uses no graphics driver, so it is slower, has one resolution, and cannot change the brightness or use a second screen. The files, the network, the agent and undo are the same. Both were picked from their menus and started in a virtual machine, the installed one on an encrypted disk, and the desktop came up.
- **The first start from the stick is slow.** From the USB stick, the first thing the computer does is copy the system into its memory. The screen says `Copying rootfs image to RAM...` and can stay like that for up to three minutes with a slow stick. Wait that long before you switch it off. archiso says so only when the word `quiet` is not on the kernel's line, so the two entries of the stick do without it. On a computer with less than about 5 GB of free memory nothing is copied, and the stick has to stay in until the computer goes dark.
- **The wait before greetd** is there because the kernel draws on the firmware's picture until a driver takes over. Hyprland started a moment too early would lose its screen. The wait ends as soon as a real driver has the screen, and does not begin when there is nothing to wait for.
- **Two chips.** A laptop with an Intel or AMD chip and an NVIDIA one runs its desktop on the first. `80-bombadil-nvidia-power.rules` lets the kernel turn the NVIDIA chip off while no program uses it; NVIDIA's driver does that from Ampere on, and not on Turing ([Known gaps](#known-gaps)). `bombadil.lua` names an order (`AQ_DRM_DEVICES`) only when both cards claim the built-in screen. With NVIDIA alone it sets `LIBVA_DRIVER_NAME` and `__GLX_VENDOR_LIBRARY_NAME`. All of this reads `/sys` inside a `pcall`: when it fails, the desktop starts as if it had not been asked.
- **Scale.** Every screen is `auto`: Hyprland draws at 1, 1.5 or 2 by the size and the pixels the screen reports (1.5 above 140 pixels to the inch, 2 above 200). Two exceptions: `Virtual-1`, the screen of a virtual machine, stays at 1920 by 1080 and scale 1, and a screen of up to 1440 lines that reports no size, or the shape of the picture for one (many projectors, some televisions), is drawn at 1 and not at 2. A size the person chose on the [quick settings](quick-settings.md) card is read from `screens.lua` in the config folder and wins over these rules. A line of the person's own in `~/.config/hypr/hyprland.lua` wins over both.

### The keys, the lid and the power button

`bombadil-key` makes a change itself, with `wpctl` or `brightnessctl`, and then tells the bar how things stand through the IPC target `level`. So the keys work with the bar down and on the lock screen, and the line above the pill shows the level for a second and a half ([the shell](shell.md)). What each key does is in [keys and timings](../ux/keys-and-timings.md).

The lid has two owners. logind decides about sleep: on battery a closed lid sleeps, and on external power it never does, so a laptop left plugged in locks, turns its screen off, keeps running and stays reachable ([D-1948](../decisions/everyday-work.md#d-1948)). Hyprland's switch runs `bombadil-key lid-close`, which does what the screens do: with another screen connected the inner one is turned off, and without one the session locks and the picture goes dark. A dock that is plugged in or pulled out under a closed lid does the same: `bombadil-key screens-changed` runs whenever a screen comes or goes, asks logind whether the lid is closed, and turns the inner screen off or locks. The switch does not fire for a lid that was closed already, so a start of the desktop, and the reload after an update, look once with `bombadil-key lid-check`: the same rule, but the screen stays lit, since a lid that says closed while it is open would never open to light it ([D-1949](../decisions/everyday-work.md#d-1949)). A lid that opens gets its screen back by a reload of Hyprland's config, so with the scale and the place the person's own lines give it; where that file has a mistake, which makes Hyprland keep the rules it had, the screen is asked for by name. The one screen of safe graphics (`Unknown-1`) is the laptop's own and never counts as another.

| | On battery | Plugged in | With another screen |
|---|---|---|---|
| The lid closes, whether or not a turn, a job or a coding session works | sleeps | stays awake, locked and dark | stays awake, the inner screen goes off |
| Nobody is there for 20 minutes, nothing works or plays | sleeps | stays awake, locked and dark | the same as without one |
| The power button, a short press | sleeps | sleeps | sleeps |
| The power button for five seconds | powers off | powers off | powers off |

"Another screen" is one that is on, or one that is connected together with an external keyboard: that is how systemd 263 decides. So on battery a closed laptop on a screen alone goes to sleep soon after that screen goes dark, ten and a half minutes after the last touch, and sleeps locked. On external power it stays awake.

Pulling the charger out of a closed laptop puts it to sleep a minute later, unless another screen keeps it awake. The minute is for a loose plug or a charger that blinks, which would otherwise end every connection to the machine. `bombadil-lid-grace`, a system service, holds logind's `handle-lid-switch` inhibitor while the computer is on external power and logind would ignore a closed lid there: `HandleLidSwitchExternalPower` (or `HandleLidSwitch` where that is not set) is `ignore`, and while the computer is docked `HandleLidSwitchDocked` is too. The inhibitor holds off every rule for the lid, so where one says sleep or `lock` it is not taken, and that lid gets no minute. It lets go only when the power has been gone for 60 seconds (`BOMBADIL_LID_GRACE`), and letting go makes logind look at the lid again. So a charger that is back within the minute changes nothing, a lid closed within it sleeps when it is up, and a start on battery holds nothing. While the charger is gone it holds `sleep` as well: `hypridle` asks `bombadil-sleep --due` every minute whether an unused computer on battery may sleep, a closed laptop on its charger may have been waiting at that question for hours, and one ask that fell into a blink would put it to sleep. A person can still put the computer to sleep in that minute. It runs only on a computer with a battery of its own (a start that sees none waits for the drivers with `udevadm settle`, 30 seconds at most, and looks again) and polls nothing: `udevadm monitor` says when the power supply or a screen changes, a reload of logind reaches it (`ReloadPropagatedFrom=`), a restart of logind restarts it (`PartOf=`), because a restarted logind keeps the holds it had, and its one timer runs only while the charger is gone. If it ends, the holds end with it, and systemd starts it again. logind does not watch the power supply: it looks at a closed lid again after anything it handles, the reading of one of its properties over D-Bus included. So `80-bombadil-lid-power.rules` reads the property `OnExternalPower` with `busctl` at each change of a `power_supply` device, a battery's changes too, because a charger is often reported gone before the battery says that it is discharging. For logind the computer is on external power while any supply that is not a battery is online. When none is, it is on battery only if a system battery says that it is discharging. After an update of the package `bombadil-desktop-reload` has logind read its settings again and starts `bombadil-lid-grace` again, so the lid's setting holds without a restart of the computer ([what an update does](installed-os.md#what-an-update-does-to-running-programs)). A person who wants another rule chooses it on the [quick settings](quick-settings.md) card (**Stay awake** or **Sleep**, plugged in and on battery), which writes the side they chose, and no other, into `70-bombadil-lid.conf`, or sets `HandleLidSwitchExternalPower=suspend` in a file in `/etc/systemd/logind.conf.d` with a later name. The table above is what Bombadil ships.

A computer without a battery never goes to sleep by itself, and neither does the live stick when nobody is there. While Bombadil is being installed nothing sleeps at all: `bombadil-install` holds the lid, the power button, the sleep key and shutdown itself, and `bombadil-sleep` says that something is at work that must not stop halfway. An update holds the same while it installs its packages ([updates](updates.md#stop-cannot-reach-the-install)), so for those minutes a laptop closed on battery stays awake too, and sleeps when they are in. In a virtual machine the power button powers off, since there it is the host's "shut down".

`src/bombadil/awake.py` is what says that something works. While it does, agentd keeps a `systemd-inhibit` child that holds `sleep`, and `handle-lid-switch` too on external power. Bombadil's own setting already leaves a plugged-in lid alone, so the second hold counts only where the person's own settings say that such a lid sleeps: then a closed laptop works to the end, and sleeps as soon as the hold goes. The child ends with agentd, however agentd ends, so a crash never keeps a laptop awake in a bag. Nothing runs at rest.

### Bluetooth, power and printing

These are services of other packages. Arch leaves them off, and Bombadil's package turns each on once (`enable.system`): `bluetooth.service`, `power-profiles-daemon.service`, and `cups.socket`, which starts CUPS only when something prints. The word `bluetooth` opens `bluetui` in the drawer, and `turn bluetooth on` runs `rfkill unblock bluetooth`. `power saver`, `balanced` and `full power` run `powerprofilesctl set`, and `battery` says which one is set ([the words](agentd.md#words-for-this-computer)). Printing has no word of its own: the agent adds a printer and prints with `bombadil-print` ([printing and scanning](printing.md)). None of this has met a real radio, battery or printer.

### The battery and the disks

The package turns on three things of other packages that look after the hardware ([the units](session-services.md#units-of-other-packages-and-logind)).

**The battery.** `upower.service` shuts a laptop down when its battery is nearly empty, at upower's own levels (critical at 5%, the action at 2%). On Arch only a program that asks upower something starts it, so without this a laptop can run flat and lose power. upower would sooner suspend to disk (`HybridSleep`), which needs swap, and Bombadil sets none up, so it turns the computer off. Because nothing on the screen said this was coming, agentd says it: it reads `/sys` every 30 seconds (as `bombadil battery` does) and on battery posts one line above the pill at 10%, `Battery at 10%. Plug in the charger soon.`, and again at 5%, `Battery at 5%. Plug in now: the computer turns off when it is nearly empty.` It is said over a turn that runs (for a few seconds, and it stays for when the turn is over) and over the line that asks to sign in. Plugging in takes the line down, and so does a battery found charged above 15% (it was charged while the computer slept). A level is said once, and again only after the battery has been charged back above 15%, so a loose plug does not repeat it. A computer without a battery is looked at every ten minutes and never told anything (`src/bombadil/lowbattery.py`, `AgentD._battery_watch`).

**The disks.** `smartd` watches what the disks say about their own health and writes what it finds to the journal; nothing puts it on the screen yet. `btrfs-scrub@-.timer` reads every block of the system's file system once a month (with up to a week's delay, and as idle work), so damage is found early, while a copy from elsewhere can still replace the file. It cannot repair a file itself, and a restore point shares the damaged blocks. Both are in the machine's care on the [Autopilot](autopilot.md) list, where they can be paused.

Wi-Fi power saving is left as the drivers set it. A firmware crash on one computer is not a reason to turn it off on all of them, where it would cost battery.

### The lock

```mermaid
sequenceDiagram
    participant W as Super+L, "lock", the lid, 10 minutes, or sleep
    participant L as bombadil-lock
    participant U as bombadil-lock.service
    participant H as Hyprland
    W->>L: lock
    L->>L: does the account have a password?
    alt it has none, or that cannot be told
        L-->>W: one line that says why, and nothing locks
    else it has one
        L->>U: start
        U->>H: hyprlock takes the session lock
        H-->>L: locked
        L-->>W: 0, once the screen is locked
    end
    Note over U,H: If hyprlock crashes the screen stays locked, and systemd starts it again
```

- **Without a password nothing locks.** A lock that nobody can open is worse than an open desk. The bar says `Set a password first: type "set a password".` An install with a disk password has one from the start, because the two are the same word at the install.
- **The lock is the compositor's.** Hyprland shows nothing of the desk while the session is locked, also when `hyprlock` is not running. The exception is up to a second when a crashed `hyprlock` starts again: a window that draws in that moment can be seen, and the keys and the pointer stay blocked (read in Hyprland's source, not seen). `allow_session_lock_restore` lets a second `hyprlock` take over. Bombadil's config sets it. After a third crash in ten minutes Hyprland comes back in safe mode, without that config ([after a crash](session-services.md#after-a-crash-of-hyprland)), where the setting is off and a second lock screen is refused: a lock that no password opens. So `bombadil-lock --screen` switches it on at every start.
- **A wrong password costs two seconds and no more.** `etc/pam.d/bombadil-lock` is Bombadil's own, because the file `hyprlock` comes with shuts the account out for ten minutes after three slips, the right password included.
- **A desktop that crashed comes back locked.** `bombadil-lock --again` runs before the bar at every start of the desktop but the first of a boot, and when systemd restarts the idle service, that one locks too if the desktop it knew (`desktop-started`) is gone. An idle service that ends by itself never locks. Between the crash and the lock the new desktop can be open for a few seconds.
- **It looks like Bombadil.** The ground, the mark, the clock, and the field in the pill's shape at the pill's place. `bombadil-lock --screen` multiplies the measures by the scale of each screen, because `hyprlock` counts in the screen's own pixels.
- **The unit runs as a batch job of the processor** (`CPUSchedulingPolicy=batch`). `hyprlock` 0.9.8 makes the mark and every new minute of the clock on a second thread and starts it before it listens for the answer. In a container under sway, on a busy machine, the answer was lost in 10 of 30 locks at scale 1: no mark, or a clock that stands still, and `hyprlock` drew without a pause until the screen was opened. A batch thread does not push another one aside: with it 60 locks of 60 were whole at scale 1. At scale 2 it was 7 of 25 lost without it, and 2 of 65 with it. It has not been counted under Hyprland or on a laptop.

`hypridle` runs the steps when nobody is there: the screen dims after 5 minutes, locks after 10, goes off half a minute later, and the computer sleeps after 20 if the table above says so. The last step is the person's to choose on the quick settings card (10, 20 or 60 minutes, or never): `bombadil-idle` hands `hypridle` a copy of the config with that one step changed or left out. A film holds all of it off. A screen that is already locked goes off after a minute, also when a film plays behind it.

### This computer

`src/bombadil/hardware.py` reads `/sys` and says what the computer is made of. A part is a row: a name in plain words, a state, and one plain sentence.

| State | Means | Example |
|---|---|---|
| `works` | a driver has the device and shows it to programs | "Works." |
| `limited` | it works, with less than it could | a GeForce GTX 1060 on the open driver, at a low speed |
| `needs` | a driver exists and is not here: somebody can do something | "Needs Broadcom's own driver, which the installer adds: say install." |
| `missing` | nothing on Linux drives it, and the sentence names the way around | a Wi-Fi chip with no driver: a USB adapter, or the phone's USB sharing |

The person asks with "this computer", "will my wifi work" or "does the camera work". The launcher answers without a model, with one line and a picture that has a box for each part that needs something and one box for everything that works ([cards and pictures](cards-and-pictures.md)). The agent reads the same rows through `system_map` with the kind `computer`. On the live stick the same question says what the installer will add, so a person knows before they install: a newer NVIDIA chip is no fault there, and the answer is "Everything works, and the GeForce RTX 3060 gets NVIDIA's open driver when you install." While the stick builds Broadcom's driver the Wi-Fi row says so. On an installed system a missing driver ends in words for the agent, such as “install the Wi-Fi driver”. A radio that is switched off has a row too, also on laptops that unplug the chip while it is off, and names the words that switch it on: "turn Wi-Fi on" and "turn Bluetooth on" are answered by the machine itself, since the agent cannot be reached without a network.

The names come from systemd's hardware database (`systemd-hwdb`), and the answer waits 0.15 seconds for them. After that a row shows the maker and the number, because an answer in time is worth more than a name.

A row says what the kernel shows. "Works" for the speakers means that a sound card is there, and not that anybody has heard it, so "do my speakers work" is answered with "The sound has its driver here. Play something to hear whether the speakers do too." Only a camera that gives a picture (`videoN`) counts as one: the sensor behind Intel's image chip has a driver and an entry of its own and still gives no program a picture. A Wi-Fi chip without a driver is no fault any more once an adapter does its work.

## Interfaces other pieces depend on

| Name | What it is |
|---|---|
| `python3 -m bombadil.hardware --drivers` | a line for each set the computer needs, with tabs: set, device, what. Exit 0 with nothing printed: none. The installer and the live stick read it |
| `python3 -m bombadil.hardware [--json]` | the rows, for a person or a program. On a Bombadil system it needs `PYTHONPATH=/usr/share/bombadil/src` |
| `system_map` with kind `computer` | the picture and the rows, for the agent; `target` is one of the parts (`graphics`, `wifi`, `bluetooth`, `sound`, `brightness`, `touchpad`, `battery`, `wired`, `camera`, `fingerprint`, `disk`) |
| `/var/lib/bombadil/drivers/SET/` on the image | the package files of a set, and `packages`, which names the ones that were asked for |
| `drivers` in `/var/lib/bombadil/install.json` | the sets the installer added, for example `["nvidia"]` |
| `BOMBADIL_DRIVERS` | the sets to add whatever the hardware says: `nvidia`, `broadcom`, both with a space or a comma between them, or `none` |
| `BOMBADIL_NO_DRIVERS=1` | builds an image without the sets |
| `BOMBADIL_SYS` | another folder in place of `/sys`, for the tests. Every reader of `/sys` on this page takes it |
| `bombadil-key ACTION` | what a key, the lid, or a screen that comes or goes does ([the actions](../ux/keys-and-timings.md)). 0 done, 1 it could not be done and the bar says why, 2 no such action |
| `bombadil-lock` | lock now. 0 locked, 1 the lock screen did not start, 2 no such option, 3 there is no password, 4 `hyprlock` is missing, 5 it cannot be told whether there is a password. `--again`, `--came-back` and `--screen` are for the desktop's start and the units, and `--has-password` answers with its exit code ([reference](../reference.md)) |
| `bombadil-sleep` | sleep now, also while something works. 0 slept, 1 did not, 2 no such option. `--idle` sleeps only if it is time to, and `--due` answers whether it is |
| `quickshell ipc ... call -- level show KIND VALUE MUTED` | shows a level on the line. `KIND` is from a fixed list, so no program can put words there |
| `bombadil-lock.service`, `bombadil-idle.service` | user units, started by `bombadil-lock` and by the desktop. The second runs `bombadil-idle`, which runs `hypridle` |
| `bombadil-lid-grace.service` | a system unit, turned on by the package, that holds the lid while a charger blinks. It ends once the drivers have loaded on a computer with no battery of its own. `BOMBADIL_LID_GRACE` is the seconds a charger may be gone (60) |

## Where state lives

| Path | Holds |
|---|---|
| `/sys` | everything `hardware.py` knows; nothing is cached |
| `/var/lib/bombadil/drivers/` | the driver sets, on the stick only. The installer does not copy them |
| `/var/lib/bombadil/install.json` | `drivers`, the sets that were added |
| `/run/bombadil-live-drivers.log` | what building Broadcom's driver said, on the stick |
| `$XDG_RUNTIME_DIR/bombadil/desktop-started` | the desktop has started once in this boot, so the next start locks; in it the name of the Hyprland that was last seen |
| `$XDG_RUNTIME_DIR/bombadil/dimmed`, `light.lock` | how bright each screen was before it was dimmed, and the file that makes dimming and undimming take turns |
| `$XDG_RUNTIME_DIR/bombadil/hyprlock.conf` | the lock screen's settings at the scale of this computer's screens |
| `/etc/pam.d/bombadil-lock` | what the lock screen asks |
| `/usr/share/polkit-1/rules.d/50-bombadil.rules` | lets root and the person at the computer sleep although something holds `sleep` off. Without it `bombadil-sleep` is refused while something works |
| `/run/systemd/logind.conf.d/60-bombadil-vm.conf` | in a virtual machine only: the power button powers off. A drop-in of `systemd-logind.service` writes it at each start |
| `/usr/lib/udev/rules.d/80-bombadil-nvidia-power.rules`, `/usr/share/bombadil/nvidia-power` | let the kernel turn an NVIDIA chip off |
| `/usr/lib/NetworkManager/conf.d/31-bombadil-broadcom-wl.conf` | what NetworkManager does not ask of Broadcom's own driver; no other chip is matched |
| `/usr/lib/systemd/logind.conf.d/50-bombadil.conf` | the lid and the power button. A file in `/etc/systemd/logind.conf.d` with a later name wins |
| `/etc/systemd/logind.conf.d/70-bombadil-lid.conf` | the sides of the lid the person chose on the quick settings card, and no others. A refresh keeps it |
| `~/.config/bombadil/screens.lua`, `idle.conf` | the screen sizes and the minutes to sleep chosen on that card ([quick settings](quick-settings.md#what-is-kept-and-who-reads-it)) |
| `/usr/lib/udev/rules.d/80-bombadil-lid-power.rules` | has logind look at a closed lid again at each change of a power supply, so that an unplugged laptop sleeps, after the minute of `bombadil-lid-grace` |
| `/usr/lib/systemd/system/bombadil-lid-grace.service` | the unit that holds the lid over a charger that drops |

## Principles it keeps

- [The machine keeps working](../principles.md). Every reader of hardware fails soft: a part that cannot be read has no row, a set that does not fit is taken out again, and a step before the desktop has a time limit. The trap is a `set -e` or an unguarded read in something that runs before the screen is up.
- The screen says what is true and what to do next. A row ends in something the person can say or do, never in a chip number alone. The trap is the word "unsupported", which leaves them with nothing.
- Nothing runs at rest ([idle cost](idle-cost.md)). The keys are a process for each press, the level is one timer that runs only while it shows, and agentd looks at the power only while something works. The lid's udev rule is one `busctl` call at each change of a power supply, which is an event and not a timer. `bombadil-lid-grace` waits for such an event too, holds one `systemd-inhibit` child while on a charger, and runs a timer only while the charger is gone.
- What the person set wins. The logind file is a drop-in, `AQ_DRM_DEVICES` is never set over a value that is there, and Bombadil's Hyprland file is read before the person's own.
- The model is not asked what the machine can say. "This computer" is read from the kernel, in the same words with every provider and with no network.

## Extending it

### Another driver set

1. Add its name to `SETS` and its packages to `SET_PACKAGES` in `scripts/driver-sets.sh`.
2. Say which hardware needs it in `drivers()` in `src/bombadil/hardware.py`, and give it words in `WHAT` and `UNNAMED`. Add the rows a person sees for it.
3. In `bombadil-install`, let `add_drivers` accept the name, teach `driver_is_there` how to tell that it works, and name its blacklist file in `drop_driver`. When its module is made for one kernel, add its packages to `fixed` in `replay_stick_packages`, or a newer Linux from the stick leaves the driver behind.
4. Check it in `verify_drivers` in `scripts/build-iso.sh` (two loops name the sets): a set that was made for another kernel must stop the build and not the laptop. Add a `drivers-` check and a line in `drivers_are_whole` to `bombadil-smoke`.
5. Add a made-up computer with the chip to `tests/fake_sys.py`, and cases to `tests/test_hardware.py`, `tests/test_installer.py` and `tests/test_driver_sets.py`.

### Another part in "this computer"

1. Add its short name to `KEYS` in `hardware.py`, write a function that returns its rows, and add that to `PARTS`.
2. Give it an icon in `_PART_ICONS` in `sysmap.py`, and the words people use for it in `PART_WORDS` in `launcher.py`.
3. Return no row for a part the computer does not have. A laptop without a fingerprint reader has nothing wrong with it. Wi-Fi in a laptop is the one exception: every laptop has it, so "Everything works here." would be untrue where none can be seen, and the row says that it was not found.

### Another key

1. Add the action to `bombadil-key`, and the bind to `share/hypr/bombadil.lua` with `locked = true` when it should work on the lock screen.
2. If it shows a level or a few words, add the kind to `shell/LevelState.qml`.
3. Run `scripts/hypr-old-versions.py`, which keeps the version of the file that homes may still have.

## Tests

| What | Where |
|---|---|
| the rows, the sentences and the driver decision, on made-up computers | `tests/test_hardware.py`, with the trees in `tests/fake_sys.py` |
| building the sets | `tests/test_driver_sets.py` |
| adding a set, taking it out again, the safe graphics entry and the wait before greetd | `tests/test_installer.py`, `tests/test_iso_profile.py`, `tests/test_boot_console.py` |
| the keys, the lid and the graphics settings in the Hyprland file | `tests/test_key.py` |
| the level on the line | `tests/test_level_qml.py` |
| the lock, idle, sleep, the units, the lid's settings and the rule for a charger that is pulled out | `tests/test_lock.py` |
| what keeps the computer awake | `tests/test_awake.py` |
| the low battery warning | `tests/test_lowbattery.py` |
| the minute a closed lid waits after the charger goes, and its unit | `tests/test_lid_grace.py` |
| the lock with a password, a wrong one and a crash; a volume key; an install with the NVIDIA set; the text of the safe graphics entry in GRUB's menu (no test starts it) | the `laptop-`, `lock-`, `drivers-` and `layout-` checks of `bombadil-smoke` in a virtual machine ([VM testing](../contributing/vm-testing.md)) |

```bash
python3 -m pytest -q -n 4 tests/test_hardware.py tests/test_driver_sets.py tests/test_key.py tests/test_lock.py tests/test_awake.py tests/test_lid_grace.py tests/test_lowbattery.py
PYTHONPATH=src python3 -m bombadil.hardware                        # in a checkout: what this computer is made of
PYTHONPATH=/usr/share/bombadil/src python3 -m bombadil.hardware    # the same on the stick or an installed system
```

## What only a real laptop can prove

The tests run on made-up `/sys` trees, in containers, and in a virtual machine that has no battery, no lid, no backlight, no Wi-Fi and one virtual screen. These are the first things to look at on a real one, each with how to tell.

| Question | How to tell |
|---|---|
| Does the stick start at all? | Secure Boot has to be off and the computer has to start in UEFI mode. The menu shows "Bombadil" |
| Is there a picture on Intel and AMD graphics? | The desktop comes up, up to three minutes after the menu while the stick is copied into memory. If the screen stays black, start again with "Bombadil (safe graphics)" |
| Does NVIDIA's driver give a picture after the install, and is the 8 second wait enough? | Type `does my graphics card work`: its box says `Works with NVIDIA's own driver`. (`this computer` says only `Everything works here.`, because it folds what works.) `journalctl -b -u greetd` has a line of `wait-for-graphics` when it had to wait: `The graphics driver was ready after N s`, or `No graphics driver took the screen in 8 s; starting without one` when 8 seconds were not enough. No line means that the driver was there already |
| Does the NVIDIA chip turn itself off? | `grep -H . /sys/bus/pci/drivers/nvidia/*/power/runtime_status` with nothing using it says `suspended`. A chip of the Turing generation (GTX 16, RTX 20) stays `active` ([Known gaps](#known-gaps)) |
| Does a Broadcom chip get its network on the stick? | Wi-Fi appears within a minute or two, or `/run/bombadil-live-drivers.log` says why not |
| Do the brightness and microphone keys arrive, and does the light change? | The line shows the level. If nothing shows, `sudo pacman -S wev`, run `wev` in the terminal, press the key, and look for a name that begins with `XF86`. The microphone key shows words and no level |
| Does the lid lock and sleep, and does the computer wake with its picture and its network? | Close it on battery and open it: the lock screen, and the light as it was. With a dock, close it and pull the dock out: it locks. Open it then: the built-in screen is back |
| Does a closed laptop keep running on its charger, and sleep off it? | Plugged in, say `remote`, close the lid and steer the session from another device a few minutes later: it answers. Then pull the charger out with the lid still closed: about a minute later it stops answering, and `journalctl -b -u systemd-logind` shows that it went to sleep. Pulled out and put back within a few seconds, it goes on answering |
| How much does it use overnight, asleep? | The battery in the evening and in the morning. Some laptops only have the light kind of sleep (`s2idle`) |
| Are the words the right size? | A dense screen is drawn at 1.5 or 2. `hyprctl monitors` says which |
| Is there sound from the speakers and the headphones, and does the microphone hear? | Only by listening |

## Known gaps

- **Secure Boot has to be off.** GRUB, the kernel and the drivers are not signed. Signing is piece 12 of [the installed OS brief](../design/installed-os-brief.md), and it is designed only. With Windows on the disk, have the BitLocker recovery key at hand before you turn Secure Boot off.
- **An NVIDIA chip from the Turing generation in a laptop does not turn itself off.** The driver does that by default from Ampere on. `NVreg_DynamicPowerManagement=0x02` would ask for it, and Bombadil does not set it.
- **The keyboard is a US one, whatever is printed on the keys.** `share/hypr/bombadil.lua` says `kb_layout = "us"`, nothing asks for another, and the keymap of an install plan reaches the console only. On another keyboard a password with symbols comes out wrong, for the Wi-Fi first of all. Until there is a word for it ([passenger brief](../design/passenger-brief.md)): on the stick, open a terminal (Super+Return) and run `hyprctl eval 'hl.config({ input = { kb_layout = "de" } })'` with your own layout (it holds until Hyprland reads its config again, for example when the lid of a docked laptop is opened); on the installed system put that `hl.config` line in `~/.config/hypr/hyprland.lua`, and then set the password again, because the lock screen reads the keys by the same layout. The lock screen names the layout after a wrong password. The disk's password at the start stays US, and so does Hyprland's safe mode, which a third crash in ten minutes brings ([after a crash](session-services.md#after-a-crash-of-hyprland)).
- **A laptop folded into a tablet has no way to type.** Its own keyboard is off then, the picture does not turn, and there is no keyboard on the screen. Fold it back, or plug one in.
- **An update can leave a Broadcom chip without its driver.** `wl` is built on the computer again for each new Linux. When the build fails, pacman says so in one line (`WARNING: dkms install ... exited`) and still ends well, and Wi-Fi is gone after the restart. `update` counts that as a failed setup step, says so and offers `Restart and go back`; after a `pacman -Syu` by hand only the line in its output tells. Say `undo` and restart: that needs no network, and brings the Linux back that has the driver.
- **Broadcom's own Wi-Fi driver does not know WPA3.** A network that is WPA3 only cannot be joined with it. What else it cannot do, NetworkManager is told not to ask of it (`31-bombadil-broadcom-wl.conf`): a random address while it looks for networks, and protected management frames.
- **NVIDIA before Turing runs on `nouveau`, at a low speed.** The driver for those cards is no longer in Arch's repositories.
- **A new screen while the lock is up keeps the sizes the lock started with.** Typing the password still works.
- **A screen can stay dim** when a program that holds the idle steps off ends while the screen is dimmed. The next pause and the next touch bring the light back. It is in `hypridle`'s source and was not seen.
- **After a crash the desktop can be open for a few seconds** before it is locked again.
- **`hypridle` wakes every five seconds** by its own design, which cannot be set.
- **Fingerprint readers are named and not used.**
- **Some parts read better or worse than they are.** A sound chip with a driver and no sound, as in some Macs, reads as working. A camera on Intel's image chip reads as not fully working, also where a program can get a picture from it.
