# Boot and the wallpaper

> **Status:** Partly shipped. Shipped, on `main`: the quiet console (the live entry and the installed system's GRUB drop-in), the greetd line that keeps Hyprland's start-up text off the console, Hyprland's opaque ground colour, the wallpaper and the user's own picture. With reduced motion on (`Theme.reducedMotion`, [Motion](../MOTION.md)) the picture appears at once and does not fade in as "How the bar shows it" says. The stone in the wallpaper is an open taste choice (see the end of the page). Shipped, on `main`, with the installed OS and not by the change this page records: the GRUB password screen on the mark and in Inter, and the removal of GRUB's two `Loading` lines, both listed under "Not here". `bombadil-install` puts the picture and a font made from the system's Inter on the EFI partition, `packaging/bombadil/root/etc/grub.d/000_bombadil_screen` shows them before GRUB asks for the password, and `bombadil-grub-config` writes `grub.cfg` without the `Loading` lines. `theme.txt` is not wired, and the disk asks for a password only when the person gave one. Designed: lock and login screens as the pill, which nothing on `main` draws.
> **Code:** `shell/Wallpaper.qml`, `share/wallpaper/bombadil.png`, `scripts/make-wallpaper.py`, `scripts/console-palette.py`, `iso/efiboot/loader/entries/01-bombadil.conf`, `packaging/bombadil/root/etc/default/grub.d/zz-bombadil-console.cfg`, `packaging/bombadil/root/etc/grub.d/000_bombadil_screen`, `packaging/bombadil/root/usr/bin/bombadil-grub-config`, `packaging/bombadil/root/usr/bin/bombadil-install`, `share/grub/bombadil/`, `packaging/bombadil/root/usr/share/bombadil/greetd/config.toml`, `tests/test_wallpaper.py`, `tests/test_boot_console.py`
> **Design:** [The Bombadil mark](identity-brief.md) and the [design system](../design-system/README.md) set the colours; [Shell](../architecture/shell.md) and [ISO and install](../architecture/iso-and-install.md) describe the parts this page touches
> **Verified:** 2026-11-12 against `main` at `7d37bc5`: the status above, the paths above, and the statements about GRUB in the stages table, under "The quiet console" and under "Not here", read in `iso/airootfs/usr/local/bin/bombadil-install` (`grub_theme`, `grub_defaults`, `boot` and `copy_system`), `iso/airootfs/usr/local/bin/bombadil-grub-config`, `iso/airootfs/etc/grub.d/000_bombadil_screen`, `share/grub/bombadil/README.md` and `iso/efiboot/loader/entries/`. The tests were read, not run, and no screen was looked at. The rest of the page is the note that shipped with the change and was not re-checked on this date; the status statements on the wallpaper, the lock and login screens and the stone were last checked on 2026-11-11 against `main` at `7d17600`.
> **Note, 2026-11-13:** Bombadil is the pacman package `bombadil` (`packaging/bombadil/`), so the files that the "Verified" line above names under `iso/airootfs/` are in `packaging/bombadil/root/` at the path they have on the machine: the installer and `bombadil-grub-config` in `usr/bin/` and the GRUB screen script in `etc/grub.d/`. The paths in that line are as they were when it was written and were not moved. [The installed OS page](../architecture/installed-os.md#packages-and-updates) says what is built.

From the moment the computer powers on to the desk at rest, every screen is in the design system:
the dark ground (`#101214`), the text colour (`#e6e8eb`), and the orange (`#d97757`) only on the
working stone and the dot of the i. This page says what each stage shows, how it is made, and how to
change it. The colours themselves are in [`share/qml/Bombadil/Theme.qml`](../../share/qml/Bombadil/Theme.qml);
the mark is in [`brand/`](../brand/).

## The stages

| Stage | What is on the screen | Made by |
| --- | --- | --- |
| Firmware | The maker's own logo, or nothing. Not ours to change. | the machine |
| Boot loader, live stick | systemd-boot's text menu for three seconds. It has no pictures; the first entry boots by itself. | `iso/efiboot/loader/` |
| Boot loader, installed | GRUB, hidden unless Esc is tapped or a start before did not work; with the disk encrypted it first asks for the password on the mark in the ground colour. | `share/grub/bombadil/`, `packaging/bombadil/root/etc/grub.d/000_bombadil_screen`, wired by `bombadil-install` (on `main` the menu is hidden, the disk is encrypted when a password was given, and the password screen is on the mark) |
| Kernel and start-up | An empty console in the ground colour. Nothing is printed unless a start fails; no cursor, no kernel logo, no Hyprland banner. | the kernel parameters in this page, `packaging/bombadil/root/usr/share/bombadil/greetd/config.toml` |
| The desk | The wallpaper under the cards, the pill and every window. | `share/hypr/bombadil.lua`, `shell/Wallpaper.qml` |

Each stage changes the screen once, to the next one's ground, so nothing flashes from black to dark
grey on the way. The desk's ground is the console's ground is the GRUB theme's ground.

### Before and after

Booted in a VM, the live ISO from before this change and from after it. The first row is the kernel's
console, the second what greetd printed once Hyprland started, the third the desk.

| Before | After |
| --- | --- |
| ![The console on black with grey text](../screens/boot-and-wallpaper/before-console-in-black.png) | ![The console on the ground colour with the system's text colour](../screens/boot-and-wallpaper/after-console-in-the-ground-colour.png) |
| ![Hyprland's logo and debug lines on the console](../screens/boot-and-wallpaper/before-greetd-prints-hyprland-log.png) | ![Hyprland's first frame: the ground colour and the pointer](../screens/boot-and-wallpaper/after-hyprland-first-frame.png) |
| ![A black desk with the pill](../screens/boot-and-wallpaper/before-black-desk.png) | ![The desk on the wallpaper with the pill](../screens/boot-and-wallpaper/after-desk-in-hyprland.png) |

The console frames show the initramfs shell (the kernel was started with `break=premount` so there
is text to see; a normal boot prints nothing there). The "after" console is `#101214` with `#e6e8eb`
text; the "before" one is `#000000` with the console's default grey.

There is no Plymouth (a boot splash). It would be one more package and one more picture that has to
be kept in step with the ground and the mark, for a start that takes seconds. The quiet console does
the same job: the screen stays the ground colour from the loader to the desk.

## Why the desk was black

The Hyprland config (now `share/hypr/bombadil.lua`) set `misc.background_color = 0x101214`. Hyprland reads that as `0xAARRGGBB`, so
`0x101214` is alpha `00`, red `10`, green `12`, blue `14`, and it draws a colour with no alpha as pure
black. Every boot, and every screenshot of the desk, showed `(0, 0, 0)` behind the cards. The value
is `0xff101214` now. `tests/test_boot_console.py` fails if it loses its alpha again.

## The wallpaper

`share/wallpaper/bombadil.png` is 2560 by 1440, drawn by `scripts/make-wallpaper.py` from the colour
tokens, never by hand. The rules it follows:

- **Only the dark surfaces.** The ground (`bg`) is lifted by a soft light above the middle toward
  `panel` and falls toward `sunken` at the corners. Nothing in the picture is lighter than `raised`
  except a one-pixel rim of `border` on the stone, so the desk's cards (`panel` at 96%), the pill
  and every window stay the lightest things on the screen.
- **No orange, no white, nothing that moves.** The orange is the working stone's. A wallpaper that
  moved would keep the screen busy at rest, and the desk is calm when nothing is going on.
- **The stone lies in the middle, very quietly.** The mark is drawn once, as a stone between `panel`
  and `raised` at its top, most of the way back down to `bg` at its foot, with the b cut through it so
  the ground shows in the b. The middle of the screen is the part the desk leaves empty at rest (its
  cards sit in two rails at the sides and the pill at the bottom). It is a ghost of the logo, not
  a logo: the working stone in the pill stays the only bright mark on the screen.
- **Dithered.** A gradient this dark has about a dozen steps from its darkest to its brightest
  pixel. Without noise each step shows as a band; the generator adds one step of triangular noise.

![The desk at rest on the wallpaper](../screens/boot-and-wallpaper/headless-desk-at-rest.png)

![Cards and the pill over the wallpaper](../screens/boot-and-wallpaper/headless-desk-rails-over-the-wallpaper.png)

Both are from the headless desktop test (`tests/desktop/run.sh`): the desk at rest, and the rails and
the pill with something to say.

`tests/test_wallpaper.py` measures the picture: corners between `sunken` and `bg`, the rails no
lighter than `bg`, the pill's row at least six steps darker than a card, nothing warm, nothing above
`overlay`, the b cut through the stone. It also draws the picture again and fails when the committed
file differs, so a colour changed in `Theme.qml` means running the script again.

### How the bar shows it

`shell/Wallpaper.qml` opens one window per screen on the Background layer (under every other window,
card and the pill). The only presses that do anything there are a right-click and a long press, which
ask the bar for the [desktop menu](right-click-and-copy.md). It has an `ExclusionMode.Ignore`, so it
reaches the screen's edge under the bar's zone. The window is the ground colour with the picture fading
in over it once, so a picture that is slow, missing or broken leaves the plain ground, never black or
white. `shell/shell.qml` instantiates it.

It is drawn by the bar and not by `hyprpaper` or `swaybg` because the bar is already running, takes
its colours from the same `Theme.qml` (so a theme change reaches the wallpaper's fallback with
no further work), and works the same in the headless sway test and in Hyprland.

One trap, for whoever edits it: the picture's path is made with
`"file://" + Quickshell.shellPath("../share/wallpaper/bombadil.png")`. `Qt.resolvedUrl("../share/…")`
from `shell/` gives `qrc:/qs-blackhole`, because Quickshell hides everything outside the shell's own
folder from QML. `share/` sits beside `shell/` in the repository and in the installed tree
(`/usr/share/bombadil`), so the same line works in both. `tests/test_wallpaper.py` guards it.

### The user's own picture

`~/.config/bombadil/wallpaper` names the picture: the last line that is not a `#` comment is the path
of any image (so adding a line changes it) (`~/` and `file://` work). New systems ship the file with only comments in it (from
`packaging/bombadil/root/etc/skel`), because a file that does not exist cannot be watched; with the comments
there the bar notices a first path, and every change after it, at once, with no restart. A system installed before the file was shipped gets it from homefix the first time agentd starts after an
update. The bar may have started a moment before, and a file that was not there when the bar started is not
watched, so the first picture is noticed after the bar's next start (the next sign-in). Emptying the
file or deleting it brings the standard picture back. A picture that will not load falls back to the
standard one, and so does a line that is not a path: an image written into the file itself (the usual
mistake) logs one line, `wallpaper: ... holds the path of an image, on one line, not the image itself`,
and never what was in the file.

The folder is `BOMBADIL_CONFIG` or `$XDG_CONFIG_HOME/bombadil`, the one agentd and the CLI already
use, so the agent can set it when asked ("use the mountains photo as my wallpaper") by writing that
one line, with no new tool and no restart. See
[`share/wallpaper/README.md`](../../share/wallpaper/README.md).

**A picture of the user's own is dimmed toward the ground** (`dim`, 0.6, in `shell/Wallpaper.qml`; a
ground-coloured layer over the picture). The standard picture is drawn dark and is not dimmed. The
reason is the first check on a real VM with the worst picture we could make (saturated bands, a white
ellipse and white and yellow stripes across the bottom third, where the pill and the cards sit): it
loaded within seconds and the pill, line and cards read, but the glass lets about 15 to 20 per cent of
the picture through on the quietest layers, and the muted text (clocks, "from this machine") lost
contrast over the bright stripes. At `dim` 0.6 the muted text keeps a contrast of 4.5 on the quietest
glass (the chips, 85%) over a pure white stripe, and a picture still shows at 40% of its light.
`tests/test_wallpaper.py` works this out from the tokens, so a lighter glass or a lighter muted
colour fails it.

![The pill over the worst-case picture, dimmed, in the headless desktop test](../screens/boot-and-wallpaper/headless-worst-case-picture-dimmed.png)

## The quiet console

The live system's boot entry (`iso/efiboot/loader/entries/01-bombadil.conf`) and an installed
system's GRUB drop-in (`packaging/bombadil/root/etc/default/grub.d/zz-bombadil-console.cfg`) carry the same
kernel parameters, but for the word `quiet`, which the live entry lost again on 2026-12-25: from a USB stick the
system is copied into memory first, which takes a minute or more, and only without that word does the screen
say so.

| Parameter | What it does |
| --- | --- |
| `quiet loglevel=3` | The kernel prints only errors. (`loglevel=3` is what makes it errors only.) |
| `systemd.show_status=error` | systemd lists a unit on the console only when it fails. |
| `rd.udev.log_level=3` | The same for udev in the initramfs. |
| `vt.global_cursor_default=0` | No blinking cursor on an empty screen. |
| `logo.nologo` | No penguins. |
| `vt.default_red`, `_grn`, `_blu` | The console's 16 colours, from `scripts/console-palette.py`. Colour 0, the console's background, is `#101214`; colour 7, its text, is `#e6e8eb`; red, green, yellow and blue are the system's `bad`, `good`, `warn` and `info`. A failure that does print is in the same colours as the rest of the system. |

`scripts/console-palette.py --table` lists the palette; `tests/test_boot_console.py` fails if either
file differs from its output.

The GRUB drop-in adds to `GRUB_CMDLINE_LINUX_DEFAULT` and never replaces it, and its `zz-` name makes
`grub-mkconfig` read it after `/etc/default/grub` and every other drop-in, so whatever else sets
parameters keeps working. The installer copies the image's `/etc` (the stick's read-only image, or the running system when
none is mounted), so an installed system gets the file with no installer change. The other live
entries, which are only in an image built for the VM tests (the serial smoke and the three that
install or refresh a disk), keep their kernel output: the VM tests read them on the serial console.

Between the kernel and Hyprland, greetd runs `start-hyprland`, and greetd's standard output is the
console. Hyprland writes a banner and a screenful of start-up debugging there until its config is
read. greetd's config (`packaging/bombadil/root/usr/share/bombadil/greetd/config.toml`) now runs it as `systemd-cat -t hyprland start-hyprland`, which sends that
text to the journal (`journalctl -t hyprland`) instead. Nothing is lost; it is not on the screen.

## Not here

- **The GRUB theme** (`share/grub/bombadil/`) is the identity work's picture and is wired into the
  installed system by the installer. Its README says how. It shows when GRUB asks for the
  disk password. Status: Shipped, on `main`. `grub_theme` in `bombadil-install` puts the picture and the
  Inter font on the EFI partition and `/etc/grub.d/000_bombadil_screen` sets the picture as GRUB's
  background, and `theme.txt` stays unwired, because GRUB applies a theme only when its menu shows,
  which is never unless Esc is tapped or a start before did not work.
- **GRUB's own two lines** on an installed system, `Loading Linux linux ...` and `Loading initial
  ramdisk ...`, would show for a moment after the firmware logo. They are `echo` lines that `grub-mkconfig`'s
  `10_linux` writes into `grub.cfg`, and Arch's grub (2.16) has no switch for them, so no kernel or
  GRUB variable here can hide them. Whoever writes `grub.cfg` can delete them from the generated file,
  with `grub-mkconfig` run in the C locale so the text is the English one:
  `sed -i "/^[[:space:]]*echo[[:space:]]*'Loading /d" /efi/grub/grub.cfg`. Status: Shipped, on `main`.
  `bombadil-grub-config` runs `grub-mkconfig` in the C locale and then this `sed`, and the installer
  runs it (`boot`). A `grub.cfg` written by `grub-mkconfig` itself has the lines back.
- **The live stick's loader** is systemd-boot, which draws text only. A graphical menu would mean
  moving the live image to GRUB too; the live menu is three seconds and two entries, `Bombadil` and
  `Bombadil (safe graphics)`, so it stays.
- **The firmware's logo** before any of this. Some machines let the person turn it off.
- **Lock and login screens** become the pill (a separate piece of the installed-system design). Since 2026-12-25 there is a lock screen, drawn by `hyprlock` with the ground, the mark and a field in the pill's shape at the pill's place ([hardware](../architecture/hardware.md#the-lock)); the pill itself does not ask for the password, and there is no login screen.
  Status: the pill as lock and login screen is Designed. `hyprlock` draws the lock screen; there is no login screen, and greetd signs the user in on its own.

## Checking it

- `tests/test_wallpaper.py` and `tests/test_boot_console.py`: the picture, the parameters, the
  greetd line, the Hyprland colour.
- `tests/desktop/run.sh` samples the rendered desk: the corners are the wallpaper's ground and not
  sway's own colour, the middle is lit, the stone is lighter than its ground, nothing is orange, and
  it takes the user's picture from the config file with no restart, dims it, falls back from a broken
  path or an image written into the file to the standard picture, and goes back to the standard
  picture when the file is removed.
- The live ISO in a VM: the screen between the loader and the desk is `#101214` with no text, and the
  desk has the wallpaper under the cards. The pictures in
  [`../screens/boot-and-wallpaper/`](../screens/boot-and-wallpaper/) are from that. Under emulation
  without KVM a whole boot takes minutes and its early framebuffer does not show in a QMP screendump,
  so the console frames come from starting the ISO's kernel and initramfs directly, which reaches
  the console in seconds: `qemu-system-x86_64 -kernel vmlinuz-linux -initrd initramfs-linux.img
  -append "<the entry's options> break=premount" -cdrom bombadil.iso ...` (with OVMF, `-device
  virtio-vga`, and `scripts/qmp.py` for the screendump).
- An installed system on a real VM, with these changes applied by hand: from about 22 s the whole
  screen is flat `#101214` with no text and no cursor, and about 4 s later the wallpaper and the pill
  come up. Hyprland's start-up output is in the journal (`journalctl -t hyprland`), not on the console.
  The kernel command line kept its serial console and gained the quiet parameters and the palette.
  What still showed before the flat colour was the firmware's logo and GRUB's two `Loading ...` lines
  (see "Not here"). Cards over the standard picture read cleanly; the worst-case picture above is what
  led to the dimming.

## Open choice

The stone in the wallpaper is a taste call. The default is the ghost stone above. The alternatives,
each one run of the script away: only the soft light on the ground
(`scripts/make-wallpaper.py --no-stone`), or a flat ground (replace the PNG with a solid `#101214`).
