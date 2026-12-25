# AI Linux distro: foundation choices

> **Status:** Partly shipped. All seven choices are in force and each has code behind it, and the first milestone at the end of this brief is built.  
> Shipped: choices 4, 5 and 6, where the reading note below lists what the code does differently; and the parts of the other choices that are built: Arch with btrfs and snapper, a restore point before every turn (the newest 30 are kept) and undo at the next boot (choice 1); Hyprland and the Quickshell bar, which also owns the desktop's notification name in place of `mako` (2); the `archiso` image, the QEMU scripts, the VM smoke test and the installer `bombadil-install`, which copies the image to a disk, with an encrypted or a plain btrfs layout and the ESP at `/efi`, through a guided flow at a terminal, a plan file or a disk name, and which refreshes an installed system from a newer image and keeps the home folder, with a GRUB screen for the password (3); Chromium in its own profile with the debugging port, and a browser service (`bombadil-browserd`) that reads a page and points at an element for the Slack setup, run only against pages that imitate Slack's, and that is the agent's hands in the page while the person watches, tested in a headless Chromium and not yet on live sites (7).  
> Designed, not built: booting an old snapshot from the bootloader menu (1; the installed OS brief designs a menu for failed starts only, and nothing on `main` reads a boot counter). Idea: the custom compositor (2, "later"). A boot on real hardware (3) is not recorded anywhere in the repository.  
> **Code:** `iso/packages.x86_64`, `iso/profiledef.sh`, `packaging/bombadil/root/usr/bin/bombadil-install`, `packaging/bombadil/root/usr/bin/bombadil-rollback`, `packaging/bombadil/root/usr/bin/bombadil-grub-config`, `packaging/bombadil/root/etc/grub.d/000_bombadil_screen`, `install/carry.list`, `src/bombadil/installplan.py`, `src/bombadil/snapshots.py` (1); `share/hypr/bombadil.lua`, `src/bombadil/hypr.py`, `shell/shell.qml`, `shell/Notifications.qml`, `src/bombadil/notifications.py` (2); `scripts/build-iso.sh`, `scripts/run-vm.sh`, `scripts/test-vm.sh` (3); `src/bombadil/agentd.py`, `src/bombadil/providers.py` (4); `src/bombadil/apps.py`, `src/bombadil/appkit/runtime.py`, `share/qml/Bombadil/` (5); `src/bombadil/mcp_server.py`, `src/bombadil/config.py` (6); `src/bombadil/browser.py`, `bin/bombadil-browser`, `src/bombadil/browserd/`, `bin/bombadil-browserd`, `packaging/bombadil/root/etc/chromium/policies/managed/bombadil.json` (7)  
> **Design:** this brief is the design and has no page. Where each choice is built: [architecture overview](../ARCHITECTURE.md), [ISO and install](../architecture/iso-and-install.md), [restore points](../architecture/restore-points.md), [shell](../architecture/shell.md), [agentd](../architecture/agentd.md), [app kit](../architecture/app-kit.md), [os-mcp](../architecture/os-mcp.md), [browser and sign-in](../architecture/browser-and-signin.md), [browser hands](../architecture/browser-hands.md). The choices are in the [decision log](../decisions/README.md).  
> **Verified:** 2026-12-25 against the browser hands' branch at `cc595b0`, for what the status and the reading note say of choice 7. The rest: 2026-11-12 against `main` at `7d37bc5`: the installer's account in the status above, read in `iso/airootfs/usr/local/bin/bombadil-install` (the guided, plan, disk and refresh ways to run it, the layout and the LUKS2 layer, `grub_theme`) and in `scripts/test-vm.sh`, and that `main` has no boot counter or `boot_ok` anywhere under `iso/`, `src/`, `bin/`, `share/` and `scripts/`. The rest of the status and the reading note were checked on 2026-11-11 against `main` at `7d17600`, by reading the code behind each claim, and the merges since do not touch them. No test was run for either check, and neither was the VM smoke test (`scripts/test-vm.sh`). Sizes, timings and what the options tables say about other distros, toolkits and browsers were not re-checked.

Each section leads with the recommendation, then the alternatives. Answer with one word per choice (the **bold** word).

> **Reading note.** This brief was written as a question, so its prompts to answer and to pick belong to the round in which the choices were made. The recommended option of each section is the choice in force. The text describes the design, and as of 2026-11-11 the code on `main` differs from it in three places. A restore point is taken before every turn, not only before turns that touch the system, and undo takes effect at the next boot through `bombadil-rollback`; the bootloader has no menu of old snapshots (section 1). The provider is asked at first boot in the pill, or by `bombadil-setup`, not by the installer (section 6). The agent acts in the browser page through a DevTools client of Bombadil's own and not through a Playwright-style MCP (section 7; since 2026-12-25, see [browser hands](../architecture/browser-hands.md#the-parts) for why).

---

## 1. Base distro → **Arch**

**Why:** the agent works best with a plain, imperative system (`pacman -S`, edit a file, restart a service), which is exactly what Claude and Codex have seen the most of. Rolling release keeps Mesa, Wayland and kernel drivers current, which matters for a graphics-heavy shell. `archiso` makes building our own ISO simple.

The "no guards" goal needs an undo button instead of a permission wall, so pair Arch with **btrfs + snapper**: take a snapshot before every agent turn that touches the system, and boot into any old snapshot from the bootloader.

| Option | Pros | Cons |
|---|---|---|
| **Arch** (recommended) | Agents know it well; fresh packages; AUR covers almost everything; easy custom ISO | Rolling updates can break things (snapshots cover this); you own more of the maintenance |
| **NixOS** | Whole OS is one config file; perfect rollback; reproducible images for free | Agents stumble on Nix errors; "install this and try it" becomes "edit the flake and rebuild", which is slow and breaks the natural feel; generated apps have to be packaged |
| **Debian** | Very stable; huge docs | Old graphics stack and toolkits; slower to get the latest Wayland features |
| **Fedora Atomic / bootc** | Image-based updates with rollback; modern stack | Read-only root fights an agent that should be able to change anything |

---

## 2. Display stack → **Hyprland** now, custom compositor later

**Why:** the browser requirement rules out a raw framebuffer shell, because Chromium and every real app need a Wayland (or X) server. Hyprland already does smooth slide-in animations, "special workspaces" that act like drawers, and has a socket the agent can drive (`hyprctl dispatch ...`) to move, open and animate windows. That gets a working "browser slides in" demo in days. Once the UX is proven, a custom compositor built on **Smithay** (Rust) or **wlroots** gives full control over how panels behave.

The shell itself (agent bar, panels, notifications) would be **Quickshell**, a toolkit for writing Wayland desktop shells in QML, so the shell and generated apps share one UI language (see section 5).

| Option | Pros | Cons |
|---|---|---|
| **Hyprland** (recommended start) | Animations and drawers built in; agent control via IPC; mature | Its window model is tiling-first; some UX ideas will hit its limits |
| **Custom** compositor (Smithay/wlroots) | Total control over every panel and transition; truly "our OS" | Months of work before anything else is usable; you maintain input, multi-monitor, HiDPI, etc. |
| **Niri** / **Sway** | Stable, simple | Fewer animation hooks than Hyprland |
| **Framebuffer** custom shell | Minimal, true bare-metal | No browser, no GPU apps, no third-party apps; dead end for this goal |

---

## 3. First target → **VM**, with an ISO that also boots real hardware

**Why:** a VM (QEMU with virtio-gpu) gives fast rebuild and test loops and cheap snapshots while the core is changing daily. Build it with `archiso` so the same ISO boots on a laptop whenever you want to try it.

| Option | Pros | Cons |
|---|---|---|
| **VM** (recommended) | Fast iteration; nothing to break; easy to share with others | GPU acceleration in VMs is weaker, so animations won't feel as smooth as bare metal |
| **Hardware** | True bare-metal feel; real GPU, Wi-Fi, suspend | Slow loop; driver issues distract from the actual product early on |

If you already have a spare machine, testing on it every week or two catches hardware problems early.

---

## 4. How the agent runs as the OS → **CLIs**: official agent CLIs as the engine, our own daemon around them

**Why:** run each vendor's official agent (Claude Code headless / Agent SDK, and Codex CLI) under a small daemon of ours (`agentd`) that starts at login as the session's core. The daemon owns the conversation, the UI connection and snapshots; the vendor CLI does the thinking and tool use. Your normal Claude or ChatGPT login then works as is, and we get vendor improvements for free.

The agent runs as your user with passwordless sudo and the CLIs in their full-auto mode (Claude Code `bypassPermissions`, Codex full access), matching "no guards". The safety net is the btrfs snapshot per turn, plus a visible activity log.

| Option | Pros | Cons |
|---|---|---|
| **CLIs** wrapped by our daemon (recommended) | Subscriptions and logins just work; best tool use each vendor offers; less code for us | Two different CLIs to adapt; bound to their release cycles |
| **API** direct (own agent loop on raw model APIs) | One loop, full control, easiest to add more providers | We rebuild tool use, context management and file editing that the CLIs already do well; API billing only, no subscription login |
| **Terminal** (just autostart the CLI in a full-screen terminal) | Working in an hour | Feels like a terminal, not an OS; no panels or native UI |

---

## 5. How generated apps are built and shown → **QML** (Qt Quick, via PySide6)

**Why:** QML is declarative and interpreted, so the agent writes a file and the window appears in about a second, with no compile step. It has fluid animations built in, runs as a real native Wayland window (no ports, no browser), and hot reloads while the agent edits it. Python behind it gives the agent easy access to files, sqlite, D-Bus and system APIs. Apps live in `~/Apps/<name>/` and get a launcher entry automatically.

| Option | Pros | Cons |
|---|---|---|
| **QML** + Python (recommended) | Instant, no build; animations; hot reload; same language as the Quickshell shell | Qt adds roughly 200 MB to the image |
| **GTK4** + Python (libadwaita) | Native GNOME look; also no build step | Custom animations and unusual layouts are harder; different language from the shell |
| **Rust** (egui / iced / Slint) | Fast, small binaries | Compiles take 30 s to minutes and fail often, which breaks the "created on the spot" feel |
| **Tauri / webview** | Agents are great at HTML | It is still a web app inside a window, which the project rules out (see [real native apps](../principles.md#real-native-apps)) |

---

## 6. Provider switching (Claude, Codex, ...) → **MCP** as the shared tool layer

**Why:** everything the OS lets the agent do (open or slide in a panel, launch or show a generated app, take a screenshot, control the browser, notify, snapshot/rollback) is exposed as one **MCP server** (`os-mcp`). Claude Code and Codex both speak MCP, so switching providers means pointing `agentd` at a different CLI; the OS abilities stay the same. The installer asks which provider, runs its login, and writes one config line.

| Option | Pros | Cons |
|---|---|---|
| **MCP** shared tools (recommended) | Same OS abilities for every provider; new providers are cheap | Each provider's quirks still need a small adapter in `agentd` |
| **Per-provider** integrations | Can use each vendor's unique features deeply | Every OS feature built twice; providers drift apart |

---

## 7. The browser → **Chromium**, driven over CDP

**Why:** Chromium exposes the DevTools Protocol, so the agent can see and act in the page (via a Playwright-style MCP) while you watch it in the slide-in panel. Firefox automation support is weaker.

| Option | Pros | Cons |
|---|---|---|
| **Chromium** (recommended) | Best agent automation; runs natively on Wayland | Google-flavored; heavier |
| **Firefox** | Independent engine, privacy | Automation is less complete for agents |

---

## Suggested first milestone (once you pick)

A VM ISO that boots straight into Hyprland + a Quickshell agent bar, `agentd` running Claude Code with `os-mcp`, and three demos: "open the browser" (slides in), "make me a password manager" (QML app appears in seconds), and "undo that" (snapshot rollback).
