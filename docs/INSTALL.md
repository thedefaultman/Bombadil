# Installing Bombadil

> **Status:** Partly shipped. Built: the install image as a signed GitHub release (the first, `image-2026.12.25-828`, was published on 2026-12-25), the installer (a fresh install and a refresh), updates from a signed channel (the word "update" in the pill, or `pacman -Syu` typed by hand), and the Windows laptop VM. Not built: the install card in the pill (the word "install" opens the installer's own questions in a terminal drawer, and this page describes those), a download page, and a check of the image's signature by the installer itself. [Not built yet](#not-built-yet) has the rest.  
> **Code:** `packaging/bombadil/root/usr/bin/bombadil-install`, `packaging/bombadil/root/usr/bin/bombadil-rollback`, `packaging/bombadil/root/usr/bin/bombadil-channel`, `packaging/bombadil/root/etc/pacman.d/bombadil.conf`, `packaging/bombadil/root/etc/pacman.d/bombadil-channel`, `packaging/bombadil-keyring/`, `src/bombadil/installplan.py`, `src/bombadil/launcher.py` (the words `install`, `wifi`, `remote`), `src/bombadil/remote.py`, `src/bombadil/homefix.py`, `src/bombadil/hardware.py`, `packaging/bombadil/root/usr/bin/bombadil-lock`, `install/carry.list`, `share/hypr/bombadil.lua`, `iso/profiledef.sh`, `iso/efiboot/loader/`, `.github/workflows/image.yml`, `scripts/build-in-container.sh`, `scripts/build-iso.sh`, `scripts/build-package.sh`, `scripts/release/`, `scripts/run-vm.sh`, `scripts/wsl-vm.sh`, `scripts/bombadil-vm.cmd`  
> **Design:** [Releases](architecture/releases.md) (the key, the channels and the image's release), [Installed OS](architecture/installed-os.md) (the principles, the disk and why it is laid out so, Bombadil as a package), [ISO and install](architecture/iso-and-install.md) (the image and the installer's steps), [Hardware](architecture/hardware.md) (the drivers, safe graphics, the lock, sleep, and what only a real laptop can prove), [Session services](architecture/session-services.md) (the Super tap and updating a running system), [VM testing](contributing/vm-testing.md) (what the installer and the update were tested with)  
> **Verified:** 2026-12-25 against the first published image, `image-2026.12.25-828`. The page was written from the code and the documents, not from a run on a computer. **Nothing on it has been run on a real computer.** What was run, as [Releases](architecture/releases.md) records it, is the image in virtual machines on GitHub's runners: the five modes `live`, `install`, `install-encrypted`, `update` and `recover` booted with a signed repository, and the signed update was taken by the real `pacman` inside the guest. That image was then downloaded over HTTPS and joined, and the Linux commands of step 2 were run on its real files (GnuPG 2.4): `sha256sum -c SHA256SUMS` printed three `OK` lines, the master key's fingerprint in the release is the one in `packaging/bombadil-keyring/signing-key.asc`, and `gpg --verify` reported a good signature of the subkey with the warning shown below. The file names in step 1 are the ones the release has. The `shasum` and PowerShell lines, and the descriptions of a bad result, were tried only on a small file and a throwaway key of the same shape. `python3 docs/tools/check_docs.py` passes with no errors, and the two diagrams parse with Mermaid's parser (they were not rendered). Not run: the PowerShell and macOS lines, writing a stick, the firmware settings, the installer on a real disk, a refresh, the update on an installed computer, the keyboard-layout line, and the Windows launcher (the documents say its `update` and `refresh` have been run only against stand-ins). What the page says about safe graphics, the drivers the installer adds and the lock was written from the code of the same day; [Hardware](architecture/hardware.md) says which of it ran in a virtual machine. An NVIDIA chip, and real hardware at all, are unchecked. On 2026-12-26 the Wi-Fi step, the line on the clock and the line on the lid were changed from the code of [quick settings](architecture/quick-settings.md), and the minute a closed lid waits after the charger goes was added from the code; nothing was run.

This page puts Bombadil on a computer, keeps it up to date, and says what to do when a step goes wrong. It is written to be followed from another device, because the computer you install on is the one you cannot read it on.

## Which path

```mermaid
flowchart TB
    start{"What do you have?"}
    start -->|"A computer to put Bombadil on"| A["Path A<br/>install from a USB stick<br/>(erases the whole disk)"]
    start -->|"A computer that already has Bombadil"| B["Path B<br/>update with pacman -Syu,<br/>or refresh from a newer image<br/>(your files and sign-in kept)"]
    start -->|"A Windows 11 laptop that must keep Windows"| C["Path C<br/>Bombadil in a VM window<br/>(scripts\bombadil-vm.cmd)"]
    start -->|"Only want to look around"| L["Start the stick and do not install:<br/>the disk is not touched"]
    A --> F["First start:<br/>password once, desk signed in"]
    C --> G["Its own window: no disk password,<br/>sign in at step 7"]
```

| I want to... | Go to |
|---|---|
| Install Bombadil on a computer for the first time | [Path A](#path-a-install-on-a-computer) |
| Check that a download is the owner's and not damaged | [Path A, step 2](#2-join-the-parts-and-check-them) |
| Keep Windows, and try Bombadil in a window | [Path C](#path-c-the-windows-laptop-vm) |
| Look at Bombadil without erasing anything | Do [Path A](#path-a-install-on-a-computer) steps 1 to 5 (and 6 and 7 to try the AI) and stop before step 8. The disk is not touched, and nothing from the visit is kept after power-off. Step 4 changes firmware settings, though (Secure Boot off), so read [Before you start](#before-you-start) first. To go back to the old system: hold the power button until the screen goes dark, take out the stick, put back any firmware setting you changed, and start the computer. |
| Update a computer that already runs Bombadil | [Path B](#path-b-update-an-installed-computer) |
| Fix a problem | [When something goes wrong](#when-something-goes-wrong) |

## Before you start

**Bombadil has been installed only in virtual machines so far, never on a real computer.** The stick may not start on your laptop, or start without a part of it (NVIDIA graphics and unusual Wi-Fi chips are the likely trouble). Do not install it on a computer you cannot afford to lose or cannot get Windows back on.

The install **erases the whole disk you pick**. There is no dual boot: if Windows or another system is on that disk, it goes, with everything on it, including the recovery partition the maker put there, so "Reset this PC" will not bring Windows back. To go back to Windows later you need Windows installation media made on another computer. If you want to keep Windows, use [Path C](#path-c-the-windows-laptop-vm).

**Do these two things now, while Windows (or the old system) still starts, and before step 4 turns Secure Boot off:**

1. Copy everything you want to keep to another drive or a cloud folder (not the Bombadil stick, which is erased), and open a few files from the copy on another device to check it.
2. On a Windows laptop, find the BitLocker recovery key. On another device, sign in at aka.ms/myrecoverykey with the Microsoft account that is on the laptop, and write the key down. Turning Secure Boot off may make Windows ask for that key at its next start, and without it you cannot open Windows or your files, even to copy them. (A work or school laptop: ask whoever manages it.)

| You need | Detail |
|---|---|
| A computer that starts in UEFI mode, x86_64 | The image has no legacy BIOS boot and no ARM build. The installer stops with "This computer did not start in UEFI mode" if it was started the old way. |
| Secure Boot off, and kept off | The boot loaders on the stick and on the installed disk are not signed. Turning it on again later stops the installed system from starting. (The signatures in step 2 and in [Path B](#path-b-update-an-installed-computer) are another thing: GnuPG signatures on files, which Secure Boot does not look at.) |
| A disk of 16 GiB or more that may be erased | 16 GiB is about 17.2 GB as drive makers count, so a drive sold as "16 GB" is too small: use 32 GB or more. A smaller disk is listed as "not offered, it is smaller than 16 GB". |
| A USB stick of 8 GB or more | The image is about 3.7 GB; the release lists the size of each part. Everything on the stick is erased. |
| The charger | Keep the laptop plugged in, with the lid open, while the image is written and the whole install runs. A computer that sleeps or loses power in the middle of an install may not start afterwards. |
| A network | Wi-Fi or a cable. Signing in to the AI needs it, and so does every update. |
| An account that can use Claude Code or Codex | Claude Code needs a plan that includes it, and Codex a ChatGPT plan that includes it (a free chat account may not). The install does not check the plan: if the sign-in page says the plan does not include it, the AI will not run. Remote control, if you want it, needs a claude.ai account; an API key does not do. |
| A second device | This page is open on it, since the computer you install on will be wiped. |
| Intel, AMD or NVIDIA graphics | One image for all three. The stick runs on the drivers Linux has, and the installer adds NVIDIA's open driver to a computer with a chip that can use it (GTX 16, RTX 20 and newer; older ones stay on Linux's own, at a low speed). What the tests used is a virtual display, so no real graphics chip has been tried. |
| 8 GB of memory | The install tests ran with 5 to 8 GB, and the live system with 4 GB. Installing on 4 GB, or on a smaller machine, is untested. With less than about 5 GB free the stick is not copied into memory, so it has to stay in until the computer goes dark. |

## Path A: install on a computer

### 1. Download the image

The image is a release of the project's repository on GitHub. Open `https://github.com/OWNER/REPO/releases` (OWNER/REPO is the repository you were given Bombadil from) and take the release named `image-YYYY.MM.DD-N`, titled "Bombadil install image YYYY.MM.DD-N". The newest one is marked Latest. The releases called `stable` and `testing` beside it are not images: they are the channels an installed computer takes its updates from ([Path B](#path-b-update-an-installed-computer)).

A release file can be at most 2 GiB, and the image is larger, so it is cut into parts of 1900 MiB. Download **every file** of the release into one folder on the second device:

| File | What it is |
|---|---|
| `bombadil-YYYY.MM.DD-x86_64.iso.001`, `.002` and any part after them | The image, in order. A part is not a usable file on its own. |
| `SHA256SUMS` | The checksum of each part and of the whole image once joined. |
| `SHA256SUMS.asc` | A signature of `SHA256SUMS` by the owner's release key. |
| `bombadil-signing-key.asc` | The public half of that key. |

Keep about 8 GB free on the second device: the parts, and then the joined image beside them. The release's notes list the Linux form of the commands of step 2 and the key's fingerprint. (A fork that makes its own image gets one `.iso` and no parts: see [Build the image yourself](#build-the-image-yourself).)

**Never use an image dated 2026.11.11 or earlier, wherever it came from.** Those could have damaged kernel modules: an option of the image builder wrote zeros over the end of some files, and nothing complained until a driver (a Wi-Fi card, the crypto engine) failed to load. The installer also reads every kernel module back, and stops with "write it again, or try another stick" if one is damaged.

### 2. Join the parts and check them

Two questions, and the checks answer them separately. Is the file whole and as published? The checksums say. Is it the owner's? Only the signature says. The installer does not check the signature for you.

**Join the parts** into the image, in the same folder, under the name `SHA256SUMS` lists for the whole image (the parts' name without `.001`). Order matters: `.001` first. Join before you check, because `SHA256SUMS` lists the joined image too.

On Linux and macOS:

```sh
cat bombadil-YYYY.MM.DD-x86_64.iso.0* > bombadil-YYYY.MM.DD-x86_64.iso
```

On Windows, in PowerShell, in that folder (three lines; paste them together):

```powershell
$out = [IO.File]::Create("$PWD\bombadil-YYYY.MM.DD-x86_64.iso")
foreach ($p in Get-ChildItem .\bombadil-YYYY.MM.DD-x86_64.iso.0* | Sort-Object Name) { $in = [IO.File]::OpenRead($p.FullName); $in.CopyTo($out); $in.Close() }
$out.Close()
```

**Check the checksums.** In the folder that holds every file:

| System | Command | Right answer |
|---|---|---|
| Linux | `sha256sum -c SHA256SUMS` | One `...: OK` line for each part and one for the joined image, and exit status 0 |
| macOS | `shasum -a 256 -c SHA256SUMS` | The same |
| Windows (PowerShell) | the lines below | The same lines |

```powershell
Get-Content .\SHA256SUMS | ForEach-Object {
    $hash, $name = $_ -split '  ', 2
    if (-not (Test-Path -LiteralPath $name)) { "${name}: MISSING"; return }
    if ((Get-FileHash -LiteralPath $name -Algorithm SHA256).Hash -eq $hash) { "${name}: OK" } else { "${name}: FAILED" }
}
```

The check is strict on purpose: a file that `SHA256SUMS` lists and that is not there is a failure, not a skipped line (do not add `--ignore-missing`). A part you did not download, or a join under another name, shows up as `FAILED open or read` (MISSING in PowerShell) and a nonzero exit status. A `FAILED` on one part: download that part again. A `FAILED` on the joined image with every part `OK`: join again. A checksum that matches proves the file, not the stick: if the installer later says "a copied kernel module is damaged", write the stick again or use another one.

**Check the signature.** The signature is made by a key in two parts: a master key, which an installed Bombadil computer trusts, and a signing subkey that does the signing. The master key's fingerprint is the one you compare.

1. Read the fingerprint of the key you downloaded, without importing it:

   ```sh
   gpg --show-keys --fingerprint bombadil-signing-key.asc
   gpg --show-keys --with-colons bombadil-signing-key.asc | awk -F: '/^fpr:/ { print $10; exit }'   # Linux, macOS and WSL
   ```

   The first command shows, under the line that starts with `pub`, 40 letters and digits in groups of four: the master key's fingerprint. The line that starts with `sub` is the signing subkey; it shows no fingerprint here, and the only one to compare is the `pub` one. The second command prints the master key's 40 characters on one line (in the machine form, the first `fpr:` line is the master key's). `awk` is not in Windows PowerShell: with Gpg4win run only `gpg --show-keys --with-colons bombadil-signing-key.asc` and read the 40 characters of the first `fpr:` line (the tenth field).
2. **Compare it with the repository's own copy of the key.** Get `packaging/bombadil-keyring/signing-key.asc` from the repository at a commit you trust (on GitHub, open the file and press Raw, or take it from a clone), read its fingerprint with the same command, and check that **all 40 characters** are the same. Spaces and capitals do not matter; matching only the first or last few characters is not a check. The release's copy is a copy of that file. Both sit on GitHub, so this catches a release whose files were swapped, not a change of the repository itself: a fingerprint the owner told you by another route is the stronger anchor.
3. Import the key and verify the signature:

   ```sh
   gpg --import bombadil-signing-key.asc
   gpg --verify SHA256SUMS.asc SHA256SUMS
   ```

**A good result** looks like this (GnuPG 2.4; the words differ a little between versions):

```text
gpg: Signature made <the date>
gpg:                using EDDSA key <the signing subkey's fingerprint>
gpg: Good signature from "Bombadil package signing" [unknown]
gpg: WARNING: This key is not certified with a trusted signature!
gpg:          There is no indication that the signature belongs to the owner.
Primary key fingerprint: the 40 characters you compared
     Subkey fingerprint: the signing subkey's, which differs
```

The warning is normal: GnuPG warns about every key you have not marked trusted yourself, and your comparison in step 2 is what stands in for that. What counts is `Good signature`, a primary key fingerprint that is the one you compared, exit status 0, and no other line of `gpg` about the key: see the next paragraph.

**A bad result** is anything else, and then the image does not go on a stick: `BAD signature` (`SHA256SUMS` or its signature is not what the key signed; download both again, and if it stays, tell the owner), `Can't check signature: No public key` (the key was not imported, or you imported another file), a primary key fingerprint that is not the one you compared, or **any line about the key itself**. `gpg` still says `Good signature` and ends with status 0 when the signature was made by a key that has since expired (it adds `gpg: Note: This key has expired!`) or been revoked (it adds `gpg: WARNING: This subkey has been revoked by its owner!`), so a result with either line, or any other `WARNING` besides the "not certified with a trusted signature" one above, is a bad result even though the first line is good and the status is 0. Do not go on; tell the owner.

| System | How to run the `gpg` lines |
|---|---|
| Linux | `gpg` is usually installed. |
| macOS | Install GnuPG first (for example `brew install gnupg` with Homebrew, or GPG Suite), then the same commands. |
| Windows | Through WSL: open the folder with `cd "$(wslpath 'C:\path\to\the\folder')"` and run the same commands (install `gnupg` there if `gpg` is missing). Or install Gpg4win and run `gpg` in PowerShell (open a new window after installing; if `gpg` is not found, use the full path to `gpg.exe` in Gpg4win's `GnuPG\bin` folder). |

**If you cannot check the signature, say so to yourself plainly.** The checksums alone prove only that the download was not damaged on the way. `SHA256SUMS` comes from the same place as the image, so whoever could change the image could write checksums that match it. The signature is what ties the files to the owner's key. Without it you are trusting the GitHub page you opened, your network and whoever can publish there. That may be a fair risk for a look at the live stick; for a computer that holds your files, check from another computer that has `gpg` first.

### 3. Write the USB stick

Write the joined `.iso` to the stick as it is, not the parts. Do not unpack it, and do not copy it onto a stick as a file. Whatever you use must write the image byte for byte. **First take out every other USB drive and SD card** (above all the one holding your backup), so that the stick is the only one connected and nothing else can be picked by mistake.

**On Linux**

```sh
lsblk -o NAME,SIZE,MODEL,TRAN,MOUNTPOINTS      # the stick: TRAN says usb, SIZE is what you expect
sudo umount /dev/sdX?* 2>/dev/null             # unmount whatever the desktop mounted
sudo dd if=bombadil-YYYY.MM.DD-x86_64.iso of=/dev/sdX bs=4M status=progress conv=fsync
sync
```

`/dev/sdX` is the whole stick (`/dev/sdb`, not `/dev/sdb1`). A wrong letter erases that disk instead, so read the `lsblk` line twice. GNOME Disks ("Restore Disk Image") and balenaEtcher do the same job with a picture.

**On macOS**

```sh
diskutil list                                   # the stick: "external, physical" and the right size; note /dev/diskN
diskutil unmountDisk /dev/diskN
sudo dd if=bombadil-YYYY.MM.DD-x86_64.iso of=/dev/rdiskN bs=4m
diskutil eject /dev/diskN
```

macOS prints nothing while `dd` runs (Control+T shows how far it is). When it says "The disk you attached was not readable by this computer", click **Eject**, never Initialize. balenaEtcher works too.

**On Windows**

1. Install [Rufus](https://rufus.ie) (or balenaEtcher, which has no options to get wrong).
2. In Rufus: **Boot selection** is the `.iso` file. **Device** is the stick: check that its size and drive letter are the stick's before you press **Start**, because Rufus erases whatever is selected. Press **Start**.
3. When Rufus asks how to write the image, choose **Write in DD Image mode**, not ISO Image mode. DD mode is the one that matches how the image is written on Linux and macOS. If Rufus never asks and starts writing at once, press **Cancel** and use balenaEtcher instead.
4. Confirm that the stick will be erased and wait for **READY**.
5. Windows may say "You need to format the disk in drive E: before you can use it". Press **Cancel** (never Format). The stick now holds the image's own layout, a disc filesystem and a small boot partition, which Windows does not treat as a normal drive. Use **Safely remove** before unplugging it.

### 4. Set the firmware up

Plug the stick in first, so that the firmware lists it. Then restart the computer and open its firmware settings (the setup screen). The key to press while it starts is usually F2, F10, F12, Del or Esc. On a Samsung laptop it is F2; leave F4 alone there, because it opens Samsung Recovery, which can erase Windows. On a Windows computer you can also hold Shift while clicking Restart, then Troubleshoot, Advanced options, **UEFI Firmware Settings**. Write down each value before you change it.

| Setting | Value | Why |
|---|---|---|
| Secure Boot | Off (Disabled) | Bombadil's boot loaders are not signed. It has to stay off after the install. |
| Boot mode | UEFI only. Turn Legacy or CSM off. | The image has no legacy boot, and the installer refuses a legacy start. |
| Boot order (the boot sequence) | The USB stick first, above the internal disk. It may be called "USB HDD", "Removable device" or "UEFI: " followed by the stick's name. Turn USB boot on if the firmware has such a switch. | So the computer starts from the stick. If you would rather not change the order, leave it and use the one-time boot menu in step 5. |
| Storage mode | AHCI, if the installer later shows no internal disk | On some Intel laptops "RAID" or "Intel RST/VMD" mode hides the disk from Linux. While it is set to AHCI an installed Windows may not start, so put the old value back if you stop without installing. |

Save the changes and exit. With the boot order set, the computer starts from the stick by itself (step 5). If you left the order alone, shut it down and start it again with the stick plugged in.

### 5. Start from the stick and see the desk

If the boot order is not set, open the **one-time boot menu** while the computer starts (usually F12, Esc or F9, and F10 on a Samsung laptop) and choose the stick. If the stick appears twice, choose the entry marked UEFI. (Some computers list the stick only if it was already plugged in when they were switched on.) You should see:

1. A boot menu with two lines of Bombadil's: **Bombadil**, which is chosen by itself after 3 seconds, and **Bombadil (safe graphics)**, for a screen that stays black. (Your firmware may add a line of its own, such as "Reboot Into Firmware Interface"; leave it alone.) If a line says **smoke test**, this is a test image: choose none of them, turn the computer off, take out the stick and write a release image (step 1) instead.
2. `Copying rootfs image to RAM...` on a dark screen: the computer copies the system into its memory first. With a slow stick this takes **up to three minutes**, so do not switch it off. Then the screen is quiet, in a dark ground colour.
3. The desk: a wallpaper and a **pill** (a single input line) at the bottom. There is no login screen and no password on the stick; it signs `user` in by itself.

**If the screen stays black** for longer than that, hold the power button until the computer is off, start it again, and in the menu take the second line, `Bombadil (safe graphics)`, with the arrow keys and Enter. It uses no graphics driver, so it is slower and has one resolution, and everything else is the same ([the whole way](ux/flows.md#33-a-black-screen-and-safe-graphics)).

This is the live system: it starts from the stick, what you change while it runs is held in memory, and the computer's disk is not touched. Nothing you do here survives power-off, except what the installer carries to the installed system (step 8).

**Keys.** Tap **Super** (the key with the Windows logo) to type into the pill, or press **Alt+Space**. Tap again to give the keyboard back. **Super+Return** opens a terminal. **Super+Esc** stops whatever the AI is doing. When this page says "say `wifi`" (or `install`, `undo`, `remote`), it means: tap Super, type that word, press Enter. A **drawer** is the panel that slides up over the desk to show a text screen; Esc closes it (after a tap on Super).

**What works on this computer?** Say `this computer`. The pill answers from what Linux finds, with no AI and no network, and draws a picture with a box for each part that needs something. On the stick it also says which driver the installer will add. Ask it before you erase anything. You can ask about one part, too: `will my wifi work`, `does the camera work`. "Works" means that a driver has the part, so play something to hear the speakers.

**The keyboard is a US layout.** On a laptop with another layout, some keys print other characters than their caps show (for example Z and Y, A and Q, or @ and "). Look at what you type in the Wi-Fi password in step 6 and the e-mail address in step 7, and do not change the layout on the stick: the password you set in step 8 has to be typed the same way at the boot screen, which reads a US keyboard too. To change the layout, do it on the installed system (see [Another keyboard layout](#another-keyboard-layout)).

### 6. Join Wi-Fi (skip it with a cable)

A cable connects by itself. For Wi-Fi: tap Super, type `wifi`, press Enter. A card opens above the pill with the networks it can see. Press your network, type its password in the row, press Enter. When the row says **Connected**, press Esc and carry on with step 7. **Wi-Fi settings…** at the foot of the card is for a network that hides its name or asks for a name as well as a password. (An image built before 26 December 2026 opens NetworkManager's own list in a drawer instead: move with the arrow keys, press Enter, type the password, press Enter, then tap Super and press Esc.) When the Wi-Fi cannot work, the word `wifi` says why instead of showing an empty list. Some Broadcom chips need Broadcom's own driver, which the stick builds for itself in the first minute or two: wait and say `wifi` again. For a chip with no driver, use a network cable, a USB Wi-Fi adapter or your phone's USB sharing. The install itself needs no network.

If you skip this and pick an AI in step 7 with no network, the pill says "No internet. Connect to a network to sign in to Claude." (Codex, if you picked Codex) and offers **Wi-Fi** and **Try again** buttons. Connect, and the sign-in starts by itself a few seconds later; **Try again** starts it at once.

The networks you join on the stick come along to the installed system.

### 7. Sign in to the AI

The pill asks **Which AI should run this computer?** and shows two big buttons, Claude and Codex (typing a name works too). Pick one:

1. The provider's sign-in page opens in the browser panel, which slides in over the desk.
2. Sign in there as you would anywhere. Bombadil does not see your password or token: the AI's own command-line program does the login, and the page is only shown in the panel.
3. The panel slides away and the pill says you are signed in. If the panel was put away, the pill's **Show sign-in** button slides it back; if the page was closed, **Open it again** reopens it. To give up, press the pill's **Cancel** button, or Super+Esc, or tap Super and press **Esc**. A sign-in that nobody finishes gives up after 10 minutes.
4. A small card asks for **Your name** and offers three voices (Merry, Plain, Quiet). Type a name, press Enter. That is the whole setup.

Do this **before** installing if you can: the sign-in, the chosen AI and what the stick learned of your desk are carried to the installed system, so it starts signed in. If you cannot (no network yet, no account yet), you can still say `install`: the installed computer asks the same question at its first start, and needs a network then. A quick check that the AI works: type `hello` in the pill and an answer appears above it.

### 8. Install

Keep the charger in and the lid open, and **take out every USB drive except the Bombadil stick**: the installer lists external drives too, and the disk you pick is erased.

Say `install` in the pill. (Or press Super+Return and run `sudo bombadil-install`; it is the same program.) The installer opens in a terminal drawer and asks one question at a time. The prompts are these, in order:

```text
Bombadil installer

These are the disks in this computer:
  1)  /dev/nvme0n1  512 GB <maker and model>: Windows is on it
      /dev/sda  32 GB <maker and model> (USB): not offered, it is the USB stick Bombadil started from

Which disk? (1-1)
```

- **Which disk?** Type its number. With only one disk offered, Enter picks it. The stick is listed but never offered. A disk that holds Windows says so on its line. A disk that is too small, or in use, is listed with the reason it is not offered. If the installer says "There is no disk here that Bombadil can be put on", the firmware's storage mode is probably hiding the disk (it says so when it can tell): see [When something goes wrong](#when-something-goes-wrong).
- **If Bombadil is already on that disk,** the installer next asks "Which? (1-2)": 1 is a refresh (see [Path B](#a-refresh-from-a-newer-image)), 2 carries on with the questions below and erases the disk.

```text
Choose a password for this computer. It opens the disk when the computer starts, and it unlocks the screen.
Use letters, numbers and ordinary symbols: the boot screen reads a US keyboard.
Password (empty for none):
Again:
```

- **Password.** **Nothing appears on the screen as you type it, not even dots. That is normal.** Type it, press Enter, then type the same thing again at "Again:". It encrypts everything on the disk except the small EFI partition that holds the boot loader. It is asked **once**, at the boot screen, every time the computer starts, and it is also the account's password. Use letters, numbers, symbols and spaces from a US keyboard, at most 254 characters: the boot screen cannot type an accented letter, so the installer refuses one rather than lock you out. If keys on your laptop print different characters than their caps show (for example Y and Z, or @ and "), pick a password made of letters and digits. It unlocks the screen as well ([the lock](#the-lock-the-lid-and-sleep)).
- **An empty password** means **no encryption** and an account with no password. The installer asks "Without a password the disk is not encrypted and anyone holding this computer can read it. Install without one? (yes/no)". Only the full word `yes` goes on; anything else asks for the password again. Without a password the screen never locks, because nobody could open it.

```text
Time zone, for example Europe/Lisbon [UTC]:
Name for this computer [<a suggested name>]:
```

- **Time zone.** Type it as `Region/City` with capital letters, for example `Europe/London`, `America/New_York`, `America/Chicago`, `Asia/Kolkata` or `Australia/Sydney` (pick the big city in your zone; the full list is on Wikipedia, "List of tz database time zones"). If it says "That is not a time zone this computer knows." it asks again; nothing is lost. The default in brackets is the stick's own. If you leave it on UTC, Bombadil's greetings leave out "good morning" and the like until a zone is set.
- **Name for this computer.** Lowercase letters, digits and hyphens, starting and ending with a letter or digit, up to 63 characters. The suggestion is the first word of the maker's model name (for example `thinkpad`), or `bombadil-` and four characters when the computer gives no usable model. Press Enter to take it.

The installer does not ask for a keyboard layout. Bombadil starts with a US layout; see [Another keyboard layout](#another-keyboard-layout).

```text
This ERASES everything on /dev/nvme0n1 (512 GB <maker and model>: Windows is on it) and puts Bombadil there, encrypted.
To go on, type the disk's name (/dev/nvme0n1):
```

- **The last question.** Nothing has been changed until you type the disk's name in full (`/dev/nvme0n1`). Anything else stops with "nothing was changed". The checks for UEFI mode, a disk that is too small and a disk in use run when you have answered everything, and each stops with an `Error:` line before anything on the disk is touched (the one for a disk in use also says "nothing was changed").

Then it works, printing a line that starts with `==>` for each stage: checking the disk, partitioning, locking the disk with your password (only if you set one), creating the filesystem, copying the system ("a few minutes"), setting up the system, preparing the home folder, bringing your things along, adding the drivers this computer needs (only where it needs one), setting up undo, making it start, checking the result and keeping a record. If you installed programs on the stick, one more stage brings them in after that. **Do not turn the computer off, and leave the stick in until the installer says "Installed. Take out the USB stick":** it copies the system from the stick. Under a virtual machine without hardware acceleration this takes much longer than on real hardware; on real hardware it has not been timed.

**Drivers.** The stick carries two sets of drivers that Linux does not have: NVIDIA's open graphics driver, and Broadcom's own Wi-Fi driver. The installer adds a set only to a computer whose hardware needs it, with no network, and asks nothing. It says one line, for example "GeForce RTX 3060, so NVIDIA's open driver". If the driver does not fit, it comes out again, the installer says so in a line that starts with a warning, and the install goes on with what Linux has.

**What comes along from the stick:** the sign-in and the chosen AI, the places on your desk and what Tips has taught, the apps made on the stick, the browser's own settings (`~/.config/chromium`; the browser panel's profile, with the sites you signed in to, stays behind), the Wi-Fi networks you joined, and any program you installed on the stick (put in from the packages the stick already downloaded, so no network is needed). **What stays behind:** Bombadil's own log of turns and the pill's conversation. The AI's own folders (`~/.claude`, `~/.codex`) are copied whole, so anything the stick's AI saved there comes along. The home-folder part of this is `install/carry.list`, one line per path; the Wi-Fi networks and the programs are brought by the installer itself.

**The recovery key.** When it is done, if you set a password, the installer prints a **recovery key**, eight groups of eight letters (an install with no password has none):

```text
Your recovery key. If you ever forget the password, this opens the disk. Write it down or take a photo of it now:

    abcdefgh-abcdefgh-abcdefgh-abcdefgh-abcdefgh-abcdefgh-abcdefgh-abcdefgh
```

**Do not press Enter yet. Write the key on paper, or take a photo of the screen, and read it back to check it.** It is shown here once, and it is not in the install log. A copy is also kept in `/var/log/bombadil/recovery-key` on the new disk (root only) until you say you saved it: the installed system shows it again on a card ([first start](#9-first-start-of-the-installed-system)). That copy sits inside the encrypted disk, so it cannot help if you have lost the password. Keep the paper away from the computer. Without the password and without this key, the disk cannot be opened by anyone, you included.

Last it says "Installed. Take out the USB stick, then Restart." and, in the terminal, "Take out the USB stick, then press Enter to restart." Pressing Enter restarts the computer at once. Take the stick out and press Enter.

### 9. First start of the installed system

1. At power-on the boot screen shows the mark and **one password line**. Type the password and press Enter. You type it **once**: the system opens the disk a second time by itself. (A disk installed with no password shows no prompt.)
2. The screen goes quiet, then the desk comes up **already signed in**, with a short welcome line from the voice you chose. On an encrypted disk, a card then shows the recovery key with a QR code of it. Press **I saved it** once you have it on paper or in a photo, which deletes the copy on the computer, or **Later** to see it again at the next start. Say `new recovery key` in the pill to make a fresh one at any time.
3. **If the screen stays black,** or you need GRUB's menu for another reason: restart (on a black screen, hold the power button until the computer is off and switch it on again). Type the disk password, press Enter, and then tap **Esc** again and again until the menu shows. With no disk password, tap Esc from the maker's logo on; ASUS and HP laptops, among others, open their own menu with Esc at power-on, so go on to Bombadil from there and keep tapping. The third line of the menu is **Bombadil (safe graphics)**: the same system, files and undo, with no graphics driver. Take it with the arrow keys and Enter.

   **Do not use F4.** At power-on a Samsung laptop gives F4 to Samsung Recovery, which can erase Windows. If a recovery screen appears, choose nothing and hold the power button until the computer is off.

   Without a key the menu stays hidden, and Bombadil starts after one second. Once Bombadil has reached the desktop, the menu also shows by itself for ten seconds at the start after one that did not. A new install does not do that yet, so after a black first start, tap Esc.
4. **Leave Secure Boot off.** The installed disk's boot loader is not signed, so turning Secure Boot on again (a firmware update may do it) stops the system from starting. If that happens, open the firmware settings (step 4), turn it off again and restart.

**Check that it is what you installed.** Press Super+Return for a terminal and type these three lines:

```sh
bombadil version                      # Bombadil, the build's date and commit, and when it was installed
bombadil-channel                      # stable: where this computer takes its updates from (Path B)
sudo snapper -c root list             # the first restore point: "Bombadil <version>, as installed"
```

Then say `this computer` in the pill, as on the stick: every part that still needs something has a box of its own, which says what to do.

#### The lock, the lid and sleep

The screen locks with **Super+L**, with the word `lock`, when you close the lid, before the computer sleeps, and after 10 minutes with nobody there. Type the password of step 8 to open it. On an install without a password nothing locks until you set one: say `set a password` (that one is the account's; the disk stays as it is).

On battery the computer sleeps when you close the lid, and after 20 minutes with nobody there. A short press of the power button puts it to sleep too. Plugged in, closing the lid never puts it to sleep: it locks, the screen goes off, and it keeps running, so it can still be reached. Pull the charger out of a closed laptop and it goes to sleep a minute later, so a loose plug does not end your connection to it. With another screen connected, closing the lid does not put it to sleep either. Hold the power button for five seconds to power it off. [Hardware](architecture/hardware.md#the-keys-the-lid-and-the-power-button) has the whole table. None of it has met a real lid or battery. The lid and the 20 minutes are choices on the quick settings card: say `power`.

**Undo.** From now on every turn of the AI starts with a restore point of the whole system, kernel included. Say `undo` in the pill: the files the turn changed in your home folder go back at once, and the system is taken back when you restart the computer. Say `redo` to take the undo back. The newest 30 restore points of the system and 60 of the home folder are kept ([Undo for your own files](architecture/home-undo.md)).

### 10. Optional: control it from another device

`bombadil remote` (or the word `remote` in the pill) starts Claude Code's remote control, so claude.ai/code or the Claude app on another device can steer a session on this computer. It needs a signed-in claude.ai account.

```sh
bombadil remote            # starts it (up to about 25 seconds), or says it is already on, and prints the link
bombadil remote url        # just the link
bombadil remote status     # is it on, and the link
bombadil remote show       # look at it (Ctrl-b then d leaves it running)
bombadil remote stop
```

If `bombadil remote` only says it is starting, run `bombadil remote url` a little later. In claude.ai/code or the Claude app, pick the session named "Bombadil on" and the computer's name.

The session works in `~/Projects/remote`, asks no permission questions, and takes a restore point before every prompt, so `undo` in the pill takes back, at the next restart, what a remote session changed in the system; what it changed in your home folder stays. It does not start by itself at boot: say `remote` again after a restart.

## Path B: update an installed computer

There are two ways. An **update** takes a newer Bombadil the way the computer takes any program, with `pacman`; it is the normal way and needs no stick. A **refresh** replaces the whole system from a newer image and keeps what is yours.

### An update

Bombadil is a pacman package, `bombadil`, so it updates with everything else:

```sh
sudo pacman -Syu
```

Or type `update` in the pill. It looks for what is new, reads Arch's news, downloads, installs, and ends with one line that says what changed and whether to restart. The whole of it is one turn with one restore point, so `undo` takes the update back at the next restart. A click on the clock shows how many updates are waiting, and **Show** there, or `check for updates`, lists them without installing anything ([Updates](architecture/updates.md) has the rules). A `pacman -Syu` you type yourself has no restore point: run `bombadil snapshot` first if you want one to `undo` to. Use `-Syu` and never `-Sy` alone, because Arch does not support a partial upgrade.

**Where updates come from.** From the **stable channel** of the repository's releases: the release named `stable`, at `https://github.com/OWNER/REPO/releases/download/stable`, with OWNER/REPO the repository the image was built from. That address is the one line in `/etc/pacman.d/bombadil-channel`. Every merge to the repository's main branch that passes its tests is built, signed and put in the `testing` channel; a build moves to `stable` when it has been in `testing` for three days with nothing reverted since, or when the owner says so.

**Why to believe an update.** Every package and every database of the repository carries a signature, and the computer requires it: `/etc/pacman.d/bombadil.conf` says `SigLevel = Required DatabaseRequired`, so pacman refuses a package or a database that has no good signature from a key in this computer's keyring. What GitHub serves is not trusted; the signature is. The key arrives in the package `bombadil-keyring`, which `bombadil` depends on and the image installs, so the computer has it before it asks the internet for anything. The computer trusts the owner's master key, and the owner signs with a subkey of it that expires after two years and can be replaced without telling each computer by hand ([Releases](architecture/releases.md#the-key) says how).

**The channel.** `bombadil-channel` prints which channel this computer takes: `stable`, `testing`, or `custom (ADDRESS)` for an address that is not one of those two. A build made with no address for releases says "This computer takes no releases from the internet: this build of Bombadil was made with no address for them." (a self-built image and the Windows VM, [below](#build-the-image-yourself)).

```sh
bombadil-channel                  # stable
sudo bombadil-channel testing     # every merge that passed its tests, as soon as it is signed
sudo bombadil-channel stable      # a merge three days after it was signed, when nothing has reverted it since
```

It installs nothing: the next `sudo pacman -Syu` takes what the channel has. If the installed Bombadil is newer than `stable` after a switch back, pacman keeps the installed one until `stable` catches up; it does not go back. `testing` can hold a build that does not boot, because a build reaches it after the tests and before any virtual machine has booted it; follow it only if you want that, and take a restore point first.

**What an update does to what is running.** Nothing restarts. The new Bombadil starts at the next sign-in for the agent, the bar, Mail and the browser service, and at the next boot for the rest. If the update replaced the kernel, restart to use the new one; until then the old one goes on and can still load its modules. [Installed OS](architecture/installed-os.md#what-an-update-does-to-running-programs) says what old and new code can do to each other until then.

### When the server cannot be reached

`/etc/pacman.d/bombadil.conf` lists two servers for Bombadil's repository: the channel, then `file:///var/lib/bombadil/repo`, a signed copy of the repository the image was built from, on the disk. pacman reads the internet first. **Only when the first server cannot be reached** (no network, no route, a refused connection) does it use the copy, and that update installs nothing newer than the copy holds. The copy is as old as the image, and pacman does not downgrade, so it never replaces a newer Bombadil. It answers for Bombadil's repository only: Arch's own repositories still need their own servers. And it is not a second chance after an error from the server: see the third row below.

### When an update is refused

pacman refuses what it cannot verify, and installs nothing from that transaction: the Bombadil that is installed stays as it was. What you see is pacman's own error, which talks about a signature, a key or a file it could not retrieve (its words are pacman's and vary).

| What you see | Why | What to do |
|---|---|---|
| An error about the signature of the `bombadil` package or of its database | The files were changed on the way, or the database was read in the seconds a publish takes, or a publish stopped between its two uploads | Run `sudo pacman -Syu` again a little later. If it stays, tell the owner. |
| An error about a key that is unknown, expired or revoked | The signing subkey ended or was replaced, and the keyring that would fix it cannot be installed through the update that is failing | This is the owner's to fix. A computer that was off past the key's end needs the new keyring by hand or a newer image ([a refresh](#a-refresh-from-a-newer-image)). |
| The errors of both servers, and `pacman -Syu` stops for every repository, Arch's included | The channel answers with an error (404, 403 or 5xx), and the copy on the disk is not newer than what the computer already has | Wait until the channel answers again. It is the same as one Arch mirror being down. |

Do not get round a refusal. Do not lower `SigLevel` or edit `/etc/pacman.d/bombadil.conf` (the file says not to): the signature is the only thing that tells the computer an update is Bombadil's. [Releases](architecture/releases.md#when-the-key-changes) says how each key change reaches a computer.

### A refresh from a newer image

A **refresh** gives the computer a new system and keeps what is yours. Use it when a disk was installed before Bombadil was a package (pacman cannot take over files that no package owns: that disk moves onto the package by one refresh), when a computer was off so long that the signing key's end passed, or when you want the whole system replaced.

| Kept | Replaced |
|---|---|
| Your home folder: files, projects, apps the AI made, the sites you signed in to in the browser panel | The whole system outside home: programs, the kernel, the settings under `/etc`. The drivers this computer needs are added again from the stick. |
| The sign-in and the chosen AI | The boot loader and the EFI partition's contents (the partition itself is emptied, not formatted again) |
| The computer's name, time zone, language and console keyboard layout | The system's restore points: the new system starts with one, "Bombadil <version>, as installed". Undo cannot go back past the refresh; use the rollback below for that. |
| The Wi-Fi networks, the SSH host keys, the machine id, the account's password | |
| The list of programs the old system had and the new image does not (`/var/lib/bombadil/refresh-<time>.txt`; nothing reads it yet, so ask the AI to look at it) | |
| The old system itself, kept aside on the disk. The installer says "kept for 14 days", but nothing removes it yet (the 14 days is not enforced): it stays, and uses disk space, until you delete the subvolumes `@.before-refresh-<time>` and `@snapshots.@.before-refresh-<time>` yourself. | |

The Bombadil filesystem needs about 10 GiB (roughly 10.7 GB) free: the old system is kept beside the new one, and stays there until you remove it, so each refresh needs that room again. A disk that is not a Bombadil disk, or that has Windows on it, is left exactly as it was.

1. **Get, check and write the newer image** (Path A, steps 1 to 3, with the signature check). Back up what you cannot lose: a refresh is built so that stopping at any point loses nothing, because your files and the old system stay on the disk, but if it stops late, or the power goes, the computer may not start until you run the refresh again from the stick, and disks fail.
2. **Start from the stick** (Path A, step 5; the firmware settings from step 4 are already in place). You do not need to sign in on the stick: your sign-in is in your home folder, and what the stick brings never replaces what the home folder already has.
3. **Say `install`.** The list shows your disk as "Bombadil is on it" (and ", encrypted"). Pick it. Then:

   ```text
   Bombadil is already on /dev/nvme0n1.
     1)  Replace the system, keep my files and settings
     2)  Erase the disk and start over
   Which? (1-2)
   ```

   Choose **1**. If the disk is encrypted it asks "The disk's password:". Then it says "This replaces the system on /dev/... with a new one. Your files and settings stay, and the old system is kept for 14 days." Type the disk's name to go on. (Choosing 2 is a fresh install: it erases everything.)
4. Wait for "Installed.", take out the stick, press Enter, and start the computer as in [step 9](#9-first-start-of-the-installed-system).
5. **Look at your Hyprland file** if the disk was installed before Bombadil was a package: the first start moves it aside and writes a short one, and a line above the pill says if some of your own lines could not be carried over ([Your Hyprland file](#your-hyprland-file)).

**If a refresh stops partway.** If it fails before the installer replaces the old boot files (during "Making it start"), it puts the old system straight back and says so. After that point it leaves a marker, and running the refresh again starts over from the old system that is still aside.

**To go back to the old system** while it is still on the disk, start from the stick again and open a terminal (Super+Return). `lsblk -f` shows the disks; the Bombadil partition is the big second one (for example `/dev/nvme0n1p2`). If the disk is not encrypted, run `sudo bombadil-rollback --device /dev/nvme0n1p2 refresh`. If it is encrypted, first run `sudo cryptsetup open /dev/nvme0n1p2 root` and type the disk's password, then `sudo bombadil-rollback --device /dev/mapper/root refresh`. It prints "the system from before the refresh starts next time; the refreshed one is kept as @.after-refresh-<time>". Take out the stick and restart. Your home folder stays as it is; only the system goes back. [Installed OS](architecture/installed-os.md#the-three-operations) says more about what it does.

## Path C: the Windows laptop VM

On Windows 11, `scripts\bombadil-vm.cmd` builds Bombadil, installs it into a virtual disk and opens it in a window, so Windows stays as it is. It uses QEMU with hardware acceleration inside a WSL 2 distro of its own named `bombadil`, so WSL 2 and CPU virtualization (turned on in the firmware) are needed. The VM disk is a 40 GB file that grows as it fills, and the install on it has no disk password and no account password.

**It is a test setup, and builds with a development key.** Everything the launcher builds is signed with one development key that it makes on the first run and keeps in `out/dev-signing` of its clone in the distro (`/root/Bombadil/out/dev-signing`). The image trusts that key and no other, and the VM requires a signature as any Bombadil computer does, but that key is not the owner's release key, so what is built here cannot pass for a release, and the VM does not take updates from the `stable` channel. Its updates are the package the launcher builds from your checkout and signs with the same key (`update`, below).

Install WSL 2 first (in PowerShell as administrator, `wsl --install`, restart when it asks) and run `wsl --update`: the launcher makes its distro with `wsl --install archlinux --name bombadil --no-launch`, which an older WSL may not support. If anything fails, the launcher says only "Bombadil VM failed; the messages above say where." and waits for a key.

**First run.** Open the repository on Windows (a clone, with Git for Windows), run `scripts\bombadil-vm.cmd`, and wait. It sets up the distro once (it installs the build and VM tools inside it, so it needs the network), makes the development key, builds the image for the commit you have checked out (15 to 30 minutes; changes you have not committed are not built), installs it into the disk without a window, then opens the VM's window. Then sign in as in [step 7](#7-sign-in-to-the-ai).

In the window:

| Key | Does |
|---|---|
| **Alt+Space** | Opens the pill. The Windows key goes to the Windows Start menu, not to the VM. |
| **Ctrl+Alt+F** | Full screen on and off. |

Keys that use Super do not reach the VM for the same reason; say what you want in the pill instead (`terminal` opens the terminal panel).

Do not resize or minimise the window from a script; it can go black. If the window never appears and WSLg's own log, `stderr.log` in the distro's WSLg folder (`wsl -d bombadil -u root -- sh -c "tail -n 20 /mnt/w[s]lg/stderr.log"`), shows `msrdc.exe ... exited` every 31 seconds (the launcher also prints "WSLg's window connection looks stuck"), WSLg's window link is stuck: stop the VM, run `wsl --shutdown` in Windows, start it again.

**Commands** (run from Windows in the repository folder):

| Command | Does |
|---|---|
| `scripts\bombadil-vm.cmd` | Boots the installed VM. The first time, builds and installs it. Says when the checkout is newer than the VM, and when the VM cannot take an update and needs `refresh`. |
| `scripts\bombadil-vm.cmd update` | **Update it, keeping everything** (below). |
| `scripts\bombadil-vm.cmd refresh` | Replace the system with this checkout's image and keep the home folder (below). |
| `scripts\bombadil-vm.cmd stop` | Shuts the VM down cleanly. |
| `scripts\bombadil-vm.cmd live` | Boots the live image; the disk is not touched. |
| `scripts\bombadil-vm.cmd reinstall` | Wipes the disk and installs again. It asks first (type `wipe`). The old disk is kept as `/root/Bombadil/out/bombadil.qcow2.before-reinstall` in the distro until the next reinstall, which replaces it. |
| `scripts\bombadil-vm.cmd build` | Only builds the image. |

To remove everything the launcher made: `wsl --unregister bombadil`. This deletes the VM's disk, the saved copy `bombadil.qcow2.before-reinstall` and any image still in `/root/release`, with no question and no undo. Copy out what you want first (for example an image you built, see [Build the image yourself](#build-the-image-yourself)).

### Updating the VM

1. In the Windows checkout, get the Bombadil you want in the VM (`git pull`, or commit your own change). The launcher builds and serves the commit that is checked out.
2. Stop the VM (`scripts\bombadil-vm.cmd stop`; `update` refuses a running one), then run `scripts\bombadil-vm.cmd update`. It builds the package of this commit, signs it with the development key, serves it to the VM from the host for as long as the window is open, and boots the installed disk.
3. In the VM, type `update` in the pill. pacman installs the package like any update, in a turn that starts with a restore point, and everything on the disk stays. Nothing restarts by itself: the new Bombadil starts at the next sign-in.

`update` needs a disk that was installed or refreshed after Bombadil became a package and its repository was signed, with the key folder still the one the disk's image was built with. When it is not so, it says why in one line and the answer is always `refresh`.

`refresh` is the installer's own refresh ([Path B](#a-refresh-from-a-newer-image)) run in the VM on a disk it keeps. It stops the VM, takes a **restore point of the whole disk** with `qemu-img` (named `before-refresh-<time>-<commit>`, the time as `YYYYMMDD-HHMMSS`), builds the image if the checkout changed it, replaces the system on the disk with the checkout's and keeps the home folder (the login, apps and files), then boots the disk. The old system is kept aside on the disk as in Path B.

To put the disk back to a restore point, with the VM off, list them first:

```text
wsl -d bombadil -u root -- qemu-img snapshot -l /root/Bombadil/out/bombadil.qcow2
```

Then put one back, using a name from that list:

```text
wsl -d bombadil -u root -- qemu-img snapshot -a before-refresh-<time>-<commit> /root/Bombadil/out/bombadil.qcow2
```

This puts the whole disk back to that moment: everything you did in the VM since (files, apps, sign-in) is gone too.

## Your Hyprland file

Hyprland's settings are two files. **Bombadil's part**, `/usr/share/bombadil/share/hypr/bombadil.lua`, holds the start hook, the keys, the window rules and the look. It belongs to the package and follows every update, so a change made inside it is replaced by the next one. **Your file**, `~/.config/hypr/hyprland.lua`, starts with a short stub that loads Bombadil's part, and whatever you write below the stub runs after Bombadil's. `hyprctl reload` reads both again.

A home made before Bombadil was a package has the whole old file instead. At the first start after the package arrives (by a refresh), Bombadil keeps that file whole as `hyprland.lua.before-split` (`.2`, `.3` and so on if the name is taken), writes the stub, and carries your own lines over under it. What it could not carry over is written as comments under "lines I could not carry over", and one line above the pill says how many. If a change you made to the desk seems gone, read that file. [Installed OS](architecture/installed-os.md#the-hyprland-config) has the rules.

## Another keyboard layout

The installer does not ask for a keyboard layout, and the boot screen reads a US keyboard whatever you choose. Do this on the installed system, after the first start, never on the stick before step 8: a layout changed on the stick does not come along, and the password you type in the installer has to be typed the same way at the boot screen. Bombadil's part sets `kb_layout = "us"`; set yours in your own file, after the stub, where an update leaves it alone. The image has no text editor, so append the line in a terminal (replace `de` with your layout), or ask the AI in the pill to do it:

```sh
echo 'hl.config({ input = { kb_layout = "de" } })' >> ~/.config/hypr/hyprland.lua && hyprctl reload
```

A second `hl.config` call sets only the values it names, so the rest stays Bombadil's. The password you set is typed on a US layout at the boot screen, so choose one whose characters you can find on yours. The lock screen is the other way round: it reads the layout you set, so after a change of layout a password with symbols (or with Y and Z, or A and Q) may be on other keys there. It names the layout after a wrong password. If it no longer fits, say `set a password` right after you change the layout and before the screen locks; that changes the account's password and not the disk's.

## When something goes wrong

| What you see | Why | What to do |
|---|---|---|
| The computer does not offer the stick | The stick was written in a mode the firmware does not boot, or the firmware is in legacy mode | Write it again in DD mode (Rufus) or with `dd`; check the firmware settings in step 4; try another USB port. |
| `gpg --verify` does not say `Good signature`, or `sha256sum -c` says `FAILED` | A damaged download, a part missing, or files that are not the owner's | [Step 2](#2-join-the-parts-and-check-them): download again, and do not write a stick from files that failed. |
| Windows asks for a BitLocker recovery key | Turning Secure Boot off changed what Windows checks | Type the key from aka.ms/myrecoverykey (see Before you start). |
| "This computer did not start in UEFI mode, which Bombadil needs" | It started the stick through legacy boot | Restart, open the one-time boot menu and choose the entry marked UEFI. |
| A black screen after the boot menu | From the stick, the first three minutes can be the copy into memory. After that, the graphics driver | Restart and take **Bombadil (safe graphics)**: the second line of the stick's menu ([step 5](#5-start-from-the-stick-and-see-the-desk)), or the third line of GRUB's menu on an installed computer ([step 9](#9-first-start-of-the-installed-system)). There, say `this computer`. If an update or a change brought the black screen, say `undo` and restart. |
| `wifi` says that the Wi-Fi does not work | The laptop's Wi-Fi chip has no driver, or a key or a switch on the laptop holds it off | The sentence says which. Use a network cable, a USB Wi-Fi adapter or your phone's USB sharing. If it is switched off, say `turn wi-fi on`. The install itself needs no network. |
| The Wi-Fi is gone after an update (some Broadcom chips) | Broadcom's own driver is built again for each new Linux, and that failed | Say `undo` and restart; it needs no network. |
| The lock screen says "That is not the password" and you are sure it is | The keyboard's layout changed since you set it | Look at the layout named after the sentence ([Another keyboard layout](#another-keyboard-layout)). |
| The installer says "There is no disk here that Bombadil can be put on", or the disk is not in its list | A storage mode that hides it, or the disk is the stick | Power off, go back to step 4 and set the storage mode to AHCI, start the stick again, and redo steps 6 and 7: the stick forgets everything at power-off. A disk listed as "not offered" gives its reason on the same line. |
| "`/dev/...` is smaller than 16 GB" or "in use (something on it is mounted)" | Too small, or something from it is mounted | Pick another disk. Nothing was changed. |
| "a copied kernel module is damaged ... write it again, or try another stick" | A bad stick, a bad copy of the image, or an image dated 2026.11.11 or earlier (see step 1) | Check the checksums (step 2), write the stick again (or use another stick), and run the install again. The installer reads every kernel module back before it writes the boot loader, so a disk that failed this check has no boot loader and is not mistaken for a working install. |
| "the password has characters the boot screen cannot type" | An accented letter, a tab or a character GRUB cannot read | Choose one with letters, numbers and ordinary symbols from a US keyboard. |
| "No internet. Connect to a network to sign in..." | No network | Say `wifi`, or plug in a cable, and press **Try again**. |
| The installer stopped before "Installed." | A power cut, a pulled stick, a damaged image | Start the stick and run it again: a fresh install begins over, and a refresh starts over from the old system that is still aside. Its log is `/tmp/bombadil-install.log` on the stick and `/var/log/bombadil-install.log` on the installed disk (readable by its owner only). |
| The boot screen does not accept the password | The keyboard layout (US at that screen), or a typing slip | Type it on a US layout. If it is lost, the recovery key opens the disk. |
| The desktop does not come up after a change | The change broke the start | Start the computer again. The boot menu then shows, and after two starts that failed Bombadil goes back to before the newest change by itself. Your files stay as they are ([a start that fails](architecture/recovery.md)). |
| After the install, a boot error screen and no desk | Secure Boot got turned on again | Open the firmware settings, turn Secure Boot off and restart. |
| `pacman -Syu` stops with an error about a signature or a key, or with the errors of both servers | The update was refused, or the channel is not answering | [When an update is refused](#when-an-update-is-refused). |
| The first letters after tapping Super are lost | An old Hyprland file, made before 2026-11-09, which still runs the slow path for the tap | [A refresh](#a-refresh-from-a-newer-image) brings the disk onto the package, and the first start after it loads Bombadil's part ([Your Hyprland file](#your-hyprland-file)). |
| The tap on Super does nothing | In a VM window on Windows, Windows keeps the key. On any computer, the shortcut may not have registered yet, or the tap may have been too short or too long | Press **Alt+Space** instead (it opens the same pill), or click the pill at the bottom of the screen. |
| "Bombadil is already installed on this computer" when you say `install` | You are on the installed system, not the stick | The installer runs from the stick only. To update, use [Path B](#path-b-update-an-installed-computer). |

## Build the image yourself

The download in step 1 is the normal way. A fork, or a newer commit than the published image, builds its own. It takes about 30 minutes and needs the network. Pick the route that matches the computer you build on, then go on at step 3 (an image you built yourself needs no checksum or signature check).

**An image you build yourself is signed with a development key, not the owner's.** The build makes the key on its first run in `out/dev-signing` and says so. The image trusts that key and no other, so a computer installed from it does not take the owner's updates (they are signed with the release key), and with no address for releases it names no channel: it takes updates only from a package signed with the same key, or from a newer image of your own. A fork that wants its own updates makes its own release key ([Releases](architecture/releases.md#forking)).

**Build it from a commit that contains pull request 35 (merged on 2026-11-11).** To be sure of your checkout, `grep -c "'ztailpacking'" iso/profiledef.sh` must print `0` (it prints `1` while the option that damages kernel modules is still there). An image's date is the date of the commit it was built from, and the fix reached `main` late on 2026-11-11, so a date of 2026.11.12 or later is safe and 2026.11.11 may not be.

**On Linux (or any Linux with Docker or Podman running)**

```sh
git clone <the repository's address, or your fork's> Bombadil
cd Bombadil
scripts/build-in-container.sh        # downloads packages, then builds: about 30 minutes
ls -lh out/                          # bombadil-YYYY.MM.DD-x86_64.iso
```

You need Docker or Podman and permission to run a privileged container (be in the `docker` group, or run the script with `sudo`). With neither installed the script stops without a word. Allow about 15 GB of free disk space for the build files (an estimate). (`BOMBADIL_NO_DRIVERS=1` in front of the command leaves the NVIDIA and Broadcom drivers out: a smaller image, for computers that need neither.) The result lands in `out/`.

**On Windows, when it is the only computer you have.** The build runs in the WSL distro that `scripts\bombadil-vm.cmd` sets up (no Docker needed). You need:

- **Git for Windows** (git-scm.com).
- **WSL 2.** Open PowerShell as administrator, run `wsl --install`, restart when it asks, then run `wsl --update`.
- **CPU virtualization turned on in the firmware** (usually called "Intel Virtualization Technology" or "SVM Mode"). Task Manager, Performance, CPU says "Virtualization: Enabled" when it is.
- **Tens of GB free on C:.** The build alone writes several GB, and the distro keeps a package cache. (Not measured.)

Then, **in PowerShell**:

```text
git clone <the repository's address, or your fork's> Bombadil
cd Bombadil
scripts\bombadil-vm.cmd build
```

The first run sets up the distro once and builds the VM launcher's own test image, 15 to 30 minutes. You will not use that image for the stick, but the distro and its package cache are what you need. Then, **still in PowerShell**, open the distro's Linux shell (type this one line; the prompt changes to a Linux one):

```text
wsl -d bombadil -u root
```

Now **type these lines in that Linux window**. `C:\path\to\Bombadil` is the Bombadil folder you cloned (in PowerShell, `pwd` prints it while you are inside it), and the last `cp` puts the image into a Windows folder you choose, for example your Downloads folder:

```sh
cd /root/Bombadil
git fetch "$(wslpath 'C:\path\to\Bombadil')" HEAD && git checkout --detach FETCH_HEAD
WORK=/var/tmp/bombadil-work OUT=/root/release SOURCE_DATE_EPOCH=$(git log -1 --format=%ct) scripts/build-iso.sh
rm -rf /var/tmp/bombadil-work                                      # several GB of build files
cp /root/release/bombadil-*.iso "$(wslpath 'C:\path\to\a\folder')"/   # the image, into a Windows folder
exit                                                              # back to PowerShell
```

The `git fetch` line is what the launcher itself does to move its clone to your checkout's commit; run it again after every `git pull`. The build ends with "ISO in /root/release".

**On a Mac** there is no tested way to build the image. Build it on a Linux computer (or a Linux machine with Docker) and copy the `.iso` over. An Apple Silicon Mac cannot build it natively: the image is x86_64.

**Never put an image on a stick that was built with `BOMBADIL_TEST_ENTRIES=1`, and never use the image `scripts\bombadil-vm.cmd` builds for a real computer.** Those have extra boot entries made for the VM tests, which install onto or refresh `/dev/vda` without asking (three of them erase it, and one replaces its system). The builds above leave them out, and the two images have the same kind of file name, so keep track of which is which.

## How it is built, and what it keeps to

```mermaid
flowchart LR
    repo["repository"] -->|"release workflow<br/>(archiso in a container, signed)"| rel["GitHub release<br/>image-YYYY.MM.DD-N<br/>(parts, SHA256SUMS, signature)"]
    rel -->|"join, check, dd, Rufus, Etcher"| stick["USB stick<br/>(the live system, changes held in memory)"]
    stick -->|"bombadil-install<br/>fresh"| disk["Installed disk<br/>EFI + (LUKS2) btrfs:<br/>@ @home @snapshots @log @pkg"]
    stick -->|"bombadil-install --refresh"| disk
    chan[("stable release<br/>signed packages")] -->|"pacman -Syu"| disk
    disk -->|"say undo<br/>(restore point swapped in)"| disk
    vm["bombadil-vm.cmd<br/>(WSL + QEMU)"] -->|"update or refresh"| disk
```

The steps above follow the rules that [Installed OS](architecture/installed-os.md) lists, and a change to them has to keep them:

- **One password, typed once.** The disk is encrypted by default and the password is asked a single time, at the boot loader. A recovery key is shown by the installer, and again on a card at the first start until the person says it is saved ([the recovery key](architecture/recovery.md#the-recovery-key)).
- **A stop loses nothing.** Everything that reads comes before anything that writes, and each step that changes a disk is ordered so that stopping partway leaves the old system on the disk or a marker that says the new one is not whole. (After a late stop the computer may not start until the refresh is run again.)
- **The person's files outlive the system.** Home is its own subvolume. A refresh replaces the system and keeps home, the sign-in and the Wi-Fi.
- **Undo covers the whole system, kernel included.** The kernel lives inside the restore point, so an undo starts the kernel that goes with the modules on disk.
- **An update is only what the owner's key signed.** The computer requires a good signature on every package and database, and the key it trusts arrives with the keyring package, so a server or a network that someone else answers for can hold an update back and cannot install one.
- **The terminal form asks nothing the card would not.** The questions are the install card's, in order, so building the card later changes the screen and not the sequence.

Where to change it:

| To change | Edit | Read first |
|---|---|---|
| What the installer asks, or checks | `packaging/bombadil/root/usr/bin/bombadil-install` (the `guided` function asks) and `src/bombadil/installplan.py` (the only reader of a plan) | [Installed OS, the plan](architecture/installed-os.md#the-plan-and-what-comes-along) |
| What comes along from the stick | `install/carry.list`: add a line, not code | [Installed OS, extending it](architecture/installed-os.md#extending-it) |
| The boot menu of the stick | `iso/efiboot/loader/` | `iso/profiledef.sh` (UEFI only) |
| Bombadil's part of the Hyprland file | `share/hypr/bombadil.lua`; run `scripts/hypr-old-versions.py` before you commit. The stub every home starts from is `packaging/bombadil/root/etc/skel/.config/hypr/hyprland.lua`, and its loader line never changes | [Installed OS, the Hyprland config](architecture/installed-os.md#the-hyprland-config), [Session services](architecture/session-services.md#updating-a-running-system) |
| Where updates come from, the key, the channels, the image's release | `packaging/bombadil/root/etc/pacman.d/`, `packaging/bombadil/root/usr/bin/bombadil-channel`, `packaging/bombadil-keyring/`, `scripts/release/`, `.github/workflows/` | [Releases](architecture/releases.md) |
| The Windows launcher | `scripts/wsl-vm.sh`, `scripts/bombadil-vm.cmd`, `scripts/vm-tools/` | [VM testing](contributing/vm-testing.md), `scripts/vm-tools/README.md` |
| Testing an installer change | `tests/test_installer.py`, `tests/test_installplan.py`, then a VM run | [Installed OS, tests](architecture/installed-os.md#tests) |

## Not built yet

- **The install card.** The pill's "install" opens the installer's questions in a terminal; the card that draws the disks as bars is a later piece, and the terminal form is what it will run.
- **A download page.** The image is a release on GitHub, found by its name and checked by hand as in step 2.
- **The installer checking the image's signature itself.** The checksums and the signature are checked by the person, as in step 2, before the stick is written. The installer reads every kernel module back, and does not know who made the image.
- **Choosing a channel from the pill.** `update` takes whatever channel the computer is on and does not name it; `bombadil-channel` in a terminal shows and changes it.
- **Protection against an older signed build.** A signature binds neither a channel nor a date, so someone who can write to the repository's releases, with no key, can put an older signed build back or copy `testing` into `stable`. Nothing unsigned installs. [Releases](architecture/releases.md#known-gaps) says what it costs and what would close it.
- **The cleanup of the old system after a refresh.** The installer says 14 days, but nothing removes it yet. Nothing reads the list of programs the refresh could not bring either.
- **Installing next to another system.** The installer takes a whole disk.
- **Starting with Secure Boot on.** The boot loaders, the kernel and the drivers are not signed for it.
- **A question about the keyboard.** The layout is a US one until you change it ([Another keyboard layout](#another-keyboard-layout)).
- **A real computer.** The drivers, the lock, the keys, the lid and sleep are built and were tried in containers and virtual machines. An install with NVIDIA's driver was done in a virtual machine, which has no NVIDIA chip. [What only a real laptop can prove](architecture/hardware.md#what-only-a-real-laptop-can-prove) is the list to go through on the first one.
