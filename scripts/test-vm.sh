#!/usr/bin/env bash
# Boot the newest ISO headless with a smoke entry, capture the serial log and screenshots,
# and exit 0 when the smoke test reports no failures.
#
#   scripts/test-vm.sh                # live checks: session, bar, browser panel, a native app, sign-in
#   MODE=install scripts/test-vm.sh   # live checks, install to a scratch disk, boot it, test the layout and undo
#   MODE=install-encrypted scripts/test-vm.sh
#                                     # the installer with a password: GRUB is asked for it once, nothing asks again
#   MODE=refresh OLD_ISO=old.iso scripts/test-vm.sh
#                                     # install with OLD_ISO, refresh the disk with this ISO, boot it, put the old system back
#   MODE=update scripts/test-vm.sh    # install from this ISO, build a newer package and serve it to the VM, boot the
#                                     # installed disk: it updates with pacman, checks the result, undoes it over a reboot
#   REUSE_DISK=1 MODE=update scripts/test-vm.sh
#                                     # the same on the disk an earlier MODE=update run left, without the install
#   MODE=recover scripts/test-vm.sh   # install, break the installed desktop, and watch it go back on the third start
#                                     # after two that did not work (four starts: give it a long TIMEOUT)
#   MODE=installed scripts/test-vm.sh # boot the disk the last install run left (its second boot), at the password prompt too
#   TIMEOUT=2400 scripts/test-vm.sh   # uses KVM if /dev/kvm exists, else software emulation (slow)
#
# The install modes need an ISO built with BOMBADIL_TEST_ENTRIES=1 (scripts/build-in-container.sh), which has
# the boot entries that run them. The ISO is attached as a USB stick with 8 GB of memory, which is how the
# installer meets copy-to-RAM on a real stick. (MENU_DOWN counts from the first entry; the safe graphics entry sorts
# after them all. BOMBADIL_NO_DRIVERS=1 makes that ISO about 490 MB smaller. Every mode runs on it too, but then
# MODE=install-encrypted cannot add NVIDIA's driver from the stick, which it does when the ISO has it.)
# MODE=update builds the package a second time (scripts/build-in-container.sh package, into out/repo) with a newer
# release number and a commit that ends in +update, and serves out/repo on 127.0.0.1:8123 while the VM runs: QEMU's
# user network shows the host to the guest as 10.0.2.2, which is where /etc/pacman.d/bombadil.conf looks first. That line
# is in the file of a build made with BOMBADIL_DEV_SERVER=1 only (BOMBADIL_TEST_ENTRIES=1 implies it), and the newer package
# is built with it too: pacman would replace the unmodified file on the disk with one that lacks the line.
# The repository is signed, and the VM requires it (SigLevel = Required in that file). The image trusts the development key
# in out/dev-signing, the one the build of the ISO made (scripts/build-package.sh makes it on a first build and keeps it) and
# signed with; the newer package is built in the same checkout, so in the same folder, and is signed with the same key,
# which is what the VM takes. A key made anew is one no image has heard of, so the run stops before it starts when it sees that.
# QEMU's own option syntax has commas in it (-accel tcg,thread=multi); they are not array separators.
# shellcheck disable=SC2054
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
iso="${ISO:-$(ls -t "$root"/out/*.iso | head -1)}"
mode="${MODE:-live}"
out="$root/out/test"; mkdir -p "$out"
timeout="${TIMEOUT:-2400}"

ovmf=""
for f in "${OVMF_CODE:-}" /usr/share/edk2/x64/OVMF_CODE.4m.fd /usr/share/edk2/x64/OVMF.4m.fd /usr/share/OVMF/OVMF_CODE_4M.fd /usr/share/OVMF/OVMF_CODE.fd; do
  [[ -f "$f" ]] && { ovmf="$f"; break; }
done
[[ "$ovmf" ]] || { echo "no OVMF firmware found; install edk2-ovmf (Arch) or ovmf (Debian/Ubuntu)"; exit 2; }

# Without KVM, Mesa's llvmpipe JIT crashes on QEMU's emulated AVX2 (seen in Hyprland and
# Quickshell's render threads), so emulate a CPU without AVX.
accel=(-accel tcg,thread=multi -cpu "${QEMU_CPU:-Nehalem}")
[[ -w /dev/kvm ]] && accel=(-enable-kvm -cpu host)
# The ISO has the test boot entry whose options hold TEXT, or the run is refused before anything is changed.
need_entries() {  # need_entries ISO TEXT
  grep -aqF -- "$2" "$1" || { echo "$1 has no boot entry for $2: build it with BOMBADIL_TEST_ENTRIES=1 scripts/build-in-container.sh"; exit 2; }
}

# The key the newer package is signed with is the one in out/dev-signing, whatever that folder holds when it is built, and
# the image trusts the one that signed its own repository. A folder that is gone is made anew by the build, with a key no
# image has heard of, and the VM would refuse the update after the longest part of the run. So the folder has to be there
# before anything is touched, and the key in it has to be one the image trusts: the smoke test of the install prints them
# (`NOTE the image trusts FINGERPRINT...`), and when its log is here they are compared before the package is built.
dev_key_file="$root/out/dev-signing/fingerprint"
need_dev_key() {
  [[ -s "$dev_key_file" ]] && return 0
  echo "out/dev-signing holds no key, so the ISO was built with another one and the VM would refuse a package signed with a new one: build the ISO again (scripts/build-in-container.sh), which makes the key there and keeps it"
  exit 2
}

# What this script starts in the background (the VM, the server of the update) ends with it.
bg=()
cleanup() { (( ${#bg[@]} == 0 )) || kill "${bg[@]}" 2>/dev/null || true; }
trap cleanup EXIT

disk="$out/disk.qcow2"
case "$mode" in
  live|installed) ;;
  install|install-encrypted|refresh|recover) rm -f "$disk"; qemu-img create -q -f qcow2 "$disk" 40G ;;
  update)
    need_entries "$iso" "bombadil.smoke=install-update"
    need_dev_key
    if [[ "${REUSE_DISK:-}" ]]; then
      [[ -f "$disk" ]] || { echo "REUSE_DISK=1 needs the disk an earlier MODE=update run left ($disk): run it once without"; exit 2; }
    else
      rm -f "$disk"; qemu-img create -q -f qcow2 "$disk" 40G
    fi ;;
  *) echo "unknown MODE=$mode"; exit 2 ;;
esac

# The firmware keeps its variables (the boot entry GRUB makes) in a file of its own, where the machine
# has a split firmware image; one disk, one set of variables.
vars=""
for f in "${ovmf/OVMF_CODE/OVMF_VARS}" "${ovmf/OVMF.4m/OVMF_VARS.4m}"; do
  [[ "$f" != "$ovmf" && -f "$f" ]] && { vars="$f"; break; }
done
firmware=(-drive if=pflash,format=raw,readonly=on,file="$ovmf")
if [[ "$vars" ]]; then
  cp "$vars" "$out/OVMF_VARS.fd"
  firmware+=(-drive if=pflash,format=raw,file="$out/OVMF_VARS.fd")
fi

# The installer meets the USB stick it runs from the way a person does: the ISO is a USB disk, and with 8 GB
# of memory the image is copied into RAM and the stick is no longer mounted.
ram=4G
[[ "$mode" == live ]] || ram=8G
stick_for() {  # stick_for ISO: sets STICK, the QEMU arguments that attach ISO as a USB disk
  STICK=(-device qemu-xhci,id=xhci -drive "if=none,id=stick,format=raw,readonly=on,file=$1"
         -device usb-storage,bus=xhci.0,drive=stick,bootindex=0)
}

# OVMF does not see a virtio keyboard, so GRUB's password prompt is typed on a USB one; the live session
# has the virtio one.
KEYBOARD=(-device virtio-keyboard)

# finished LOG PATTERN: the pattern is an extended regular expression, or with PCRE=1 a Perl one that can
# span lines (for "this, and later that").
finished() { if [[ "${PCRE:-}" ]]; then grep -aPzq "$2" "$1"; else grep -aqE "$2" "$1"; fi; }

# started_wrong_entry LOG: succeeds, and sets wrong_entry, when the smoke test of the VM says it started another mode than WANT_START.
started_wrong_entry() {
  local got
  [[ -n "${WANT_START:-}" ]] || return 1
  got=$(grep -aom1 "BOMBADIL-SMOKE: START mode=[a-z-]*" "$1" | cut -d= -f2 | tr -d '\r' || true)
  [[ -n "$got" && "$got" != "$WANT_START" ]] || return 1
  wrong_entry=$got
}

# type_keys TEXT: the QMP key names that type TEXT (lower case, digits, dash), then Enter.
type_keys() {
  local t=$1 i c
  for ((i = 0; i < ${#t}; i++)); do
    c=${t:i:1}
    case "$c" in -) echo -n "minus " ;; ' ') echo -n "spc " ;; *) echo -n "$c " ;; esac
  done
  echo ret
}

# boot NAME DONE_PATTERN [qemu args...]: run one VM until the pattern shows up in its serial log.
#   TYPE_WHEN=PATTERN TYPE_TEXT=TEXT  types TEXT once PATTERN is on the serial log (GRUB's password prompt)
#   STOP=1                            ends the VM at the pattern instead of waiting for it to power off
#   WANT_START=MODE                   the mode the picked menu entry has to start (the smoke test's own START line)
# A key press the menu does not take picks the entry next to the one meant: that is seen on the START line, before
# the smoke test has touched the disk, and the VM is started again (boot_once says which entry came up in wrong_entry).
wrong_entry=""
boot() {
  local try
  for try in 1 2 3; do
    wrong_entry=""
    boot_once "$@"
    [[ -z "$wrong_entry" ]] && return 0
    echo "$1: the menu started mode=$wrong_entry and not mode=${WANT_START}: a key press was lost. Starting again (try $try of 3)"
  done
  echo "$1: the menu never started mode=${WANT_START}"; exit 1
}
boot_once() {
  local name=$1 done=$2; shift 2
  local log="$out/$name.serial.log" qmp="$out/$name.qmp.sock"
  : > "$log"; rm -f "$qmp" "$out/$name".keys.* "$out/$name"-*.png "$out/$name"-*.png.ppm
  qemu-system-x86_64 "${accel[@]}" -m "${RAM:-$ram}" -smp "$(nproc)" \
    "${firmware[@]}" \
    -device virtio-vga -display none -vnc "${VNC:-127.0.0.1:99}" \
    "${KEYBOARD[@]}" -device virtio-mouse \
    -audiodev none,id=snd0 -device intel-hda -device hda-duplex,audiodev=snd0 \
    -netdev user,id=n0 -device virtio-net,netdev=n0 \
    -chardev "socket,id=s0,path=$out/$name.serial.sock,server=on,wait=off,logfile=$log" -serial chardev:s0 -qmp "unix:$qmp,server,nowait" "$@" &
  local pid=$!
  bg+=("$pid")
  if [[ "${MENU_DOWN:-}" ]]; then
    # Pick a smoke entry from the systemd-boot menu as soon as it shows on the serial console
    # (it counts down from a few seconds).
    for _ in $(seq 240); do grep -aq "Boot in" "$log" && break; sleep 0.5; done
    local keys=(); for _ in $(seq "$MENU_DOWN"); do keys+=(down); done
    python3 "$root/scripts/qmp.py" "$qmp" send-keys "${keys[@]}" ret || true
  fi
  local start typed=0; start=$(date +%s)
  while kill -0 $pid 2>/dev/null; do
    started_wrong_entry "$log" && break
    finished "$log" "$done" && break
    if [[ "${TYPE_WHEN:-}" ]]; then
      # Once for every time the prompt has shown: the installed system restarts itself once (the undo applies on boot).
      local seen; seen=$(grep -ac "$TYPE_WHEN" "$log" || true)
      if (( seen > typed )); then
        typed=$seen
        sleep 3  # the prompt is ready a moment after it is printed
        # shellcheck disable=SC2046
        python3 "$root/scripts/qmp.py" "$qmp" send-keys $(type_keys "$TYPE_TEXT") || true
      fi
    fi
    # The smoke test asks for screenshots at interesting moments: "BOMBADIL-SMOKE: SHOT <name>".
    for shot in $(grep -ao "BOMBADIL-SMOKE: SHOT [a-z0-9-]*" "$log" | awk '{print $3}'); do
      [[ -f "$out/$name-$shot.png" ]] || python3 "$root/scripts/qmp.py" "$qmp" screenshot "$out/$name-$shot.png" || true
    done
    # ...and key presses: "BOMBADIL-SMOKE: KEYS <boot>-<n> <qcode>..." (a Super tap, a word), each once.
    while read -r n keys; do
      [[ -f "$out/$name.keys.$n" ]] && continue
      touch "$out/$name.keys.$n"
      # shellcheck disable=SC2086
      python3 "$root/scripts/qmp.py" "$qmp" send-keys $keys || true
    done < <(grep -ao "BOMBADIL-SMOKE: KEYS [0-9a-f]*-[0-9]* [a-z0-9_+ ]*" "$log" | cut -d' ' -f3-)
    if (( $(date +%s) - start > timeout )); then echo "$name: timed out after ${timeout}s"; break; fi
    sleep 2
  done
  python3 "$root/scripts/qmp.py" "$qmp" screenshot "$out/$name-last.png" 2>/dev/null || true
  started_wrong_entry "$log" || true
  [[ -z "${STOP:-}" && -z "$wrong_entry" ]] || kill $pid 2>/dev/null || true
  wait $pid || true
  unset 'bg[${#bg[@]}-1]'
  echo "--- $name ---"
  grep -a "BOMBADIL-SMOKE" "$log" || echo "no smoke output; see $log"
}

# The key of the newer package is the image's: see need_dev_key. Compared when the install has printed what the image trusts.
dev_key_is_the_images() {
  local fpr trusted
  fpr=$(cat "$dev_key_file")
  trusted=$(sed -n 's/^BOMBADIL-SMOKE: NOTE the image trusts //p' "$out/live-install.serial.log" 2>/dev/null | tr -d '\r' | head -n 1 || true)
  if [[ -n "$trusted" ]] && ! grep -qw "$fpr" <<<"$trusted"; then
    echo "the image trusts $trusted, and out/dev-signing holds $fpr: the ISO was built with another development key, and the VM would refuse this package. Build the ISO again, or put back the folder it was built with"
    return 2
  fi
}

# The package the update installs: a newer build of this checkout, made in the same kind of container as the ISO and
# served on the host's loopback. Its release number is the time now, which is above the image's (a count of commits),
# and its commit says +update, which is how the VM tells it from the one it had. It is signed with the development key
# of out/dev-signing, and the image trusts that one (need_dev_key and dev_key_is_the_images).
serve_update() {
  local day commit server
  dev_key_is_the_images || exit 2
  if [[ "$(basename "$iso")" =~ ^bombadil-([0-9]{4}\.[0-9]{2}\.[0-9]{2})- ]]; then day=${BASH_REMATCH[1]}; else day=$(date -u +%Y.%m.%d); fi
  commit=$(git -C "$root" rev-parse --short HEAD 2>/dev/null || echo unknown)
  echo "Building the newer package ($commit+update, version $day) into out/repo, signed with the development key $(cat "$dev_key_file")..."
  BOMBADIL_DEV_SERVER=1 BOMBADIL_COMMIT="$commit+update" BOMBADIL_PKGREL="$(date +%s)" BOMBADIL_PKGVER="$day" \
    "$root/scripts/build-in-container.sh" package
  [[ -s "$root/out/repo/bombadil.db" ]] || { echo "the build left no repository in out/repo"; exit 2; }
  python3 -m http.server 8123 --bind 127.0.0.1 --directory "$root/out/repo" >"$out/update-server.log" 2>&1 &
  server=$!
  bg+=("$server")
  # A server that could not start (the port is taken) must not leave the VM talking to somebody else's.
  for _ in $(seq 20); do
    kill -0 "$server" 2>/dev/null || break
    python3 -c 'import urllib.request as u; u.build_opener(u.ProxyHandler({})).open("http://127.0.0.1:8123/bombadil.db", timeout=3).read(1)' 2>/dev/null && return 0
    sleep 0.5
  done
  echo "the server for the update did not come up on 127.0.0.1:8123; see $out/update-server.log"; exit 2
}

case "$mode" in
  install)
    need_entries "$iso" "bombadil.smoke=install"
    stick_for "$iso"
    MENU_DOWN=2 WANT_START=install boot live-install "BOMBADIL-SMOKE: DONE" "${STICK[@]}" -drive file="$disk",if=virtio,format=qcow2 -boot menu=off -no-reboot
    grep -aqE "BOMBADIL-SMOKE: PASS install[[:space:]]*$" "$out/live-install.serial.log" || exit 1
    # The installed system reboots itself once (the undo applies on boot), so no -no-reboot here.
    MENU_DOWN="" boot installed "BOMBADIL-SMOKE: DONE" -drive file="$disk",if=virtio,format=qcow2
    logs=("$out/live-install.serial.log" "$out/installed.serial.log")
    ;;
  install-encrypted)
    need_entries "$iso" "bombadil.smoke=install-encrypted"
    stick_for "$iso"
    MENU_DOWN=3 WANT_START=install-encrypted boot live-install "BOMBADIL-SMOKE: DONE" "${STICK[@]}" -drive file="$disk",if=virtio,format=qcow2 -boot menu=off -no-reboot
    grep -aqE "BOMBADIL-SMOKE: PASS install-encrypted[[:space:]]*$" "$out/live-install.serial.log" || exit 1
    # GRUB asks for the password; typed there, nothing after it may ask again (no key is typed to the initramfs).
    KEYBOARD=(-device qemu-xhci -device usb-kbd)
    TYPE_WHEN="Enter passphrase" TYPE_TEXT="correct-horse-battery-staple" \
      MENU_DOWN="" boot installed "BOMBADIL-SMOKE: DONE" -drive file="$disk",if=virtio,format=qcow2
    grep -aq "Enter passphrase" "$out/installed.serial.log" || { echo "GRUB never asked for the password"; exit 1; }
    ! grep -aqiE "Please enter passphrase|Enter passphrase for /dev" "$out/installed.serial.log" || { echo "a second password prompt"; exit 1; }
    logs=("$out/live-install.serial.log" "$out/installed.serial.log")
    ;;
  recover)
    need_entries "$iso" "bombadil.smoke=install-recover"
    stick_for "$iso"
    MENU_DOWN=6 WANT_START=install-recover boot live-install "BOMBADIL-SMOKE: DONE" "${STICK[@]}" -drive file="$disk",if=virtio,format=qcow2 -boot menu=off -no-reboot
    grep -aqE "BOMBADIL-SMOKE: PASS install-recover[[:space:]]*$" "$out/live-install.serial.log" || exit 1
    # The installed system restarts itself three times; the third start after the first is the one GRUB sends back.
    MENU_DOWN="" boot installed "BOMBADIL-SMOKE: DONE" -drive file="$disk",if=virtio,format=qcow2
    grep -aq "Go back to before" "$out/installed.serial.log" || { echo "GRUB never showed the way back"; exit 1; }
    ! grep -aqE "BOMBADIL-SMOKE: REBOOT pass=[0-9]+ fail=[1-9]" "$out/installed.serial.log" || { echo "a start before the last did not finish clean"; exit 1; }
    logs=("$out/live-install.serial.log" "$out/installed.serial.log")
    ;;
  refresh)
    old_iso="${OLD_ISO:?MODE=refresh needs OLD_ISO: an ISO built before this disk layout, with its install test entry}"
    need_entries "$old_iso" "bombadil.smoke=install"
    need_entries "$iso" "bombadil.smoke=refresh"
    # 1. The disk as an older Bombadil installed it.
    # The old installer takes its kernel from the stick's own mount, which copy-to-RAM removes, so it is given a CD.
    MENU_DOWN=2 RAM=4G boot old-install "BOMBADIL-SMOKE: DONE" -cdrom "$old_iso" -drive file="$disk",if=virtio,format=qcow2 -boot d -no-reboot
    grep -aqE "BOMBADIL-SMOKE: PASS install[[:space:]]*$" "$out/old-install.serial.log" || { echo "the old ISO did not install"; exit 1; }
    # 2. This ISO refreshes it, keeping the home folder.
    stick_for "$iso"
    MENU_DOWN=4 WANT_START=refresh boot refresh "BOMBADIL-SMOKE: DONE" "${STICK[@]}" -drive file="$disk",if=virtio,format=qcow2 -boot menu=off -no-reboot
    grep -aqE "BOMBADIL-SMOKE: PASS refresh-runs[[:space:]]*$" "$out/refresh.serial.log" || exit 1
    # 3. The refreshed system starts, and puts the old system back: it then starts from the same GRUB.
    MENU_DOWN="" STOP=1 PCRE=1 boot refreshed "(?s)BOMBADIL-SMOKE: REBOOT.*BOMBADIL-SMOKE: PASS bar-layer" \
      -drive file="$disk",if=virtio,format=qcow2
    # What boot() waited for is not what it found: a start that never came ends in a timeout it only reports.
    # Read only what the second start printed (after the REBOOT line), and say which system that was.
    second=$(sed -n '/BOMBADIL-SMOKE: REBOOT/,$p' "$out/refreshed.serial.log" | tail -n +2)
    grep -aq "BOMBADIL-SMOKE: PASS hyprland-running" <<<"$second" || { echo "the old system did not start again after the undo"; exit 1; }
    # The old system reads the new home's stub: with no Bombadil part on that system it has to run the old file, so the
    # config is clean and the bar is up (the stub's fallback, on a real Hyprland).
    grep -aq "BOMBADIL-SMOKE: PASS hypr-config-ok" <<<"$second" || { echo "the old system's Hyprland reports config errors with the new home's stub"; exit 1; }
    grep -aq "BOMBADIL-SMOKE: PASS bar-layer" <<<"$second" || { echo "the old system's bar did not come up with the new home's stub"; exit 1; }
    # The refreshed system's own checks (layout-*, refresh-*) are not in the old image: seeing them again means
    # the undo did not take and the new system started a second time.
    if grep -aqE "BOMBADIL-SMOKE: (PASS|FAIL) (layout-|refresh-)" <<<"$second"; then
      echo "the refreshed system started a second time: the undo did not put the old one back"; exit 1
    fi
    logs=("$out/old-install.serial.log" "$out/refresh.serial.log" "$out/refreshed.serial.log")
    ;;
  update)
    # The install is the install of MODE=install, from the entry whose installed system starts as `update`: it checks the
    # package, updates it from the host, checks the result and undoes the update over a reboot (its second boot).
    if [[ -z "${REUSE_DISK:-}" ]]; then
      stick_for "$iso"
      MENU_DOWN=5 WANT_START=install-update boot live-install "BOMBADIL-SMOKE: DONE" "${STICK[@]}" -drive file="$disk",if=virtio,format=qcow2 -boot menu=off -no-reboot
      grep -aqE "BOMBADIL-SMOKE: PASS install[[:space:]]*$" "$out/live-install.serial.log" || exit 1
    fi
    serve_update
    MENU_DOWN="" boot installed "BOMBADIL-SMOKE: DONE" -drive file="$disk",if=virtio,format=qcow2
    # The first boot ends in a REBOOT line (the undo applies on the next start), the second in DONE: a failure in the
    # first has to show here, because only the DONE line of the second is read below.
    grep -aqE "BOMBADIL-SMOKE: REBOOT pass=[0-9]+ fail=0" "$out/installed.serial.log" || { echo "the first boot of the installed system did not finish clean"; exit 1; }
    logs=("$out/installed.serial.log")
    [[ -n "${REUSE_DISK:-}" ]] || logs=("$out/live-install.serial.log" "$out/installed.serial.log")
    ;;
  installed)
    # The disk an earlier MODE=install or MODE=install-encrypted run left: boot it again. For an undo round trip
    # that was cut short (the emulator died as it rebooted): the system remembers its phase, so this is the
    # second boot, which checks that the undo took.
    [[ -f "$disk" ]] || { echo "no $disk: run MODE=install or MODE=install-encrypted first"; exit 2; }
    [[ -f "$out/installed.serial.log" ]] && cp "$out/installed.serial.log" "$out/installed-first.serial.log"
    if grep -aq "Enter passphrase" "$out/installed-first.serial.log" 2>/dev/null; then
      # An encrypted disk: GRUB asks again, and the password is typed to it as in the run that made it.
      KEYBOARD=(-device qemu-xhci -device usb-kbd)
      TYPE_WHEN="Enter passphrase" TYPE_TEXT="correct-horse-battery-staple" \
        MENU_DOWN="" boot installed "BOMBADIL-SMOKE: DONE" -drive file="$disk",if=virtio,format=qcow2
    else
      MENU_DOWN="" boot installed "BOMBADIL-SMOKE: DONE" -drive file="$disk",if=virtio,format=qcow2
    fi
    logs=("$out/installed.serial.log")
    ;;
  live)
    need_entries "$iso" "console=ttyS0,115200 bombadil.smoke"
    # An empty disk beside the CD: the picture of the disks has something to draw (a CD alone is not a disk).
    rm -f "$out/live-scratch.qcow2"; qemu-img create -q -f qcow2 "$out/live-scratch.qcow2" 2G
    MENU_DOWN=1 WANT_START=live boot live "BOMBADIL-SMOKE: DONE" -cdrom "$iso" -drive file="$out/live-scratch.qcow2",if=virtio,format=qcow2 -boot d -no-reboot
    logs=("$out/live.serial.log")
    ;;
esac
if [[ "$mode" == refresh ]]; then
  # The refreshed system's own checks end at the reboot; the old system then starts and its session comes up.
  grep -aqE "BOMBADIL-SMOKE: REBOOT pass=[0-9]+ fail=0" "$out/refreshed.serial.log" || exit 1
  for l in "$out/old-install.serial.log" "$out/refresh.serial.log"; do grep -aqE "BOMBADIL-SMOKE: DONE pass=[0-9]+ fail=0" "$l" || exit 1; done
  ! grep -aq "BOMBADIL-SMOKE: FAIL" "$out/refresh.serial.log" "$out/refreshed.serial.log" "$out/old-install.serial.log"
  exit
fi
for l in "${logs[@]}"; do grep -aqE "BOMBADIL-SMOKE: DONE pass=[0-9]+ fail=0" "$l" || exit 1; done
# The sign-in checks skip themselves on a machine that has a provider chosen; a fresh ISO has none.
if grep -aq "BOMBADIL-SMOKE: SKIP signin" "${logs[0]}"; then echo "the sign-in checks were skipped on a fresh ISO"; exit 1; fi
! grep -aq "BOMBADIL-SMOKE: FAIL" "${logs[@]}"
