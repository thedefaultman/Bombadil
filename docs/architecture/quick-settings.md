# Quick settings

> **Status:** Shipped
> **Code:** `src/bombadil/controls.py`, `src/bombadil/lid_grace.py`, `src/bombadil/agentd.py` (`_settings_op`, `CARD_SECTIONS`), `src/bombadil/launcher.py`, `bin/bombadil` (`settings_command`), `shell/SettingsState.qml`, `shell/SettingsCard.qml`, `shell/shell.qml`, `share/hypr/bombadil.lua`, `packaging/bombadil/root/usr/bin/bombadil-idle`
> **Design:** [Quick settings](../design/quick-settings.md)
> **Verified:** 2026-12-26 against the change that adds this page, by reading the code and running its tests with stand-ins for the machine's programs. What the fixes after it changed (kept Wi-Fi networks, the lid file and the minute a closed lid waits, screen sizes, the card's keys and closing) was read in the code the same day, without running the tests. Nothing was run against a real sound card, NetworkManager, BlueZ, Hyprland or logind

The quick settings are a card above the pill for sound, Wi-Fi, Bluetooth, the screens, power, the lid
and sleep. `controls.py` reads and sets all of it with the machine's own programs, so no model and no
network are needed, and the same code answers the card and the command `bombadil settings`.

## How it works

```mermaid
flowchart LR
    click(["a click on the clock"]) --> card["the bar: SettingsState and SettingsCard"]
    word(["a word: wifi, power, settings"]) --> agentd["agentd"]
    card <-->|"settings messages"| agentd
    agentd --> controls["controls.py"]
    cli["bombadil settings"] --> controls
    controls --> programs["wpctl, nmcli, bluetoothctl, brightnessctl, hyprctl, powerprofilesctl, busctl"]
    controls -->|"writes"| files["screens.lua and idle.conf"]
    controls -->|"writes with sudo"| lid["70-bombadil-lid.conf"]
    files --> readers["bombadil.lua and bombadil-idle"]
    lid --> logind["systemd-logind"]
```

### Opening and closing

A click on the clock toggles the card at its **Quick** tab, on the focused screen. A launcher word opens
it at the tab the word means: after a launcher action whose kind is in `CARD_SECTIONS` succeeds, `agentd`
broadcasts `{"type":"settings","op":"open","section":...}` and the bar raises the card. A word that fails
(no sound output for `sound`, a Wi-Fi adapter with no driver for `wifi`) says why on the line and opens
nothing.

| Words | Tab |
|---|---|
| `settings`, `quick settings` | Quick |
| `wifi` and its other names, `turn wi-fi on` | Wi-Fi |
| `sound`, `volume`, `audio` | Sound |
| `brightness`, `display`, `display settings`, `screen settings` | Display |
| `battery`, `power`, `power settings`, `sleep settings` | Power |

`sound`, `brightness`, `battery` and `power` also say their reading on the line. An app or a panel of the
same name wins over the word. `bluetooth` still opens `bluetui` in the drawer.

One card stands over the pill at a time: raising this one closes the AI card, the Noticed card and the
Widgets card, and each of those closes it. Raising it puts the keys in the pill's field, also from a box on
another card. The pill holds the keyboard while it is up, and the idle timer that gives the keyboard back
does not run. Esc (in the pill, or on anything in the card), the **×**, a second click on the clock, a click
elsewhere, a tap on Super, or typing in the pill puts it away. Esc in the password box puts only the box
away. The card also goes, and the keyboard with it, when nobody has been there for five minutes: the bar's
first idle monitor (`BOMBADIL_IDLE_SECONDS`, 300) closes it, and a video that is playing counts as somebody
there.

A password box and [push to talk](talk.md) never share the keys, so that a password is neither spoken into
the pill nor typed there by mistake. While the box is up no take starts, and the line says so
(`TalkState.barred`). A press on a network during a take says to finish talking first, and an answer that says
a password is wanted waits for the take to end (`SettingsCard.talking`), so that Esc stays the take's. Words of
an earlier take that arrive while the box has the keys are not put anywhere (`SettingsState.typing`), and the
line says to say them again. Only the person puts the box away: a radio that goes off, or a read that fails,
leaves it and what is typed in it where they are, because a box taken from under the hands would hand the rest
of the password to the pill (`SettingsState.handle`).

The tabs and the **×** are at the foot of the card, by the pill, and the body hangs from its foot, so they
stay under the pointer while the card grows or shrinks. The sentence that says why a change did not take is
at the top of the body. **Show** beside the updates count puts the card of updates up, and leaves it alone if
it is up already. **Wi-Fi settings…** closes the card only once `nmtui` has opened; if it has not, the card
stays and says why.

### Reading

`SettingsState.qml` asks for the tab that is shown when the card opens and every 3 seconds while it is up,
and waits for one answer before it asks again; an answer that has not come in 20 seconds is given up on.
**Look again** asks for a fresh Wi-Fi scan, as does opening the Wi-Fi tab. A closed card asks for nothing.
When the link to `agentd` drops or comes back, what was asked or sent before is forgotten
(`SettingsState.lost`), since nothing will answer it.

A control the hand is on does not jump back: a change is drawn at once, an answer that was read before the
change arrived leaves that control alone, and the answer to a reading that was out when the change was made
is dropped. The Wi-Fi list keeps its order while a password is being typed, an answer about another network
leaves that box and a join under way alone, and a press on a row joins the network it was made on or none,
even if the list has sorted itself again under the pointer. Until the first answer about them, the updates
line shows `…`, and `No screen settings here.` is said only once an answer has no screens.

`Controls.read(section)` returns only the parts that section shows. A part that cannot be read is
`{"available": false, "why": "..."}`. Programs run with `LC_ALL=C` and a time limit, 3 seconds unless a
call says otherwise.

### Changing

A change goes to `Controls.set(key, value, screen)`, which returns whether it took and, when it did not,
one sentence. `agentd` runs one change at a time, in the order asked, so a slider's last value is the one
that stays; joining, leaving and forgetting a network have a lock of their own, so the volume can be moved
while a network is joined. The answer carries the parts that the change moved (`Controls.after`), not the
whole tab. A change is not a turn: no restore point is taken and `undo` does not cover it.

| Key | Value | What runs |
|---|---|---|
| `volume`, `mic-volume` | 0 to 100 | `wpctl set-volume`, capped at 100%. A volume above 0 also unmutes the output |
| `mute`, `mic-mute` | on or off | `wpctl set-mute` |
| `output`, `input` | a node id from the `sinks` or `sources` list | `wpctl set-default` |
| `brightness` | 0 to 100 | `brightnessctl -c backlight`, never below 1% and by the same even-to-the-eye measure as the keys; a dimmed screen is undimmed first |
| `wifi` | on or off | `nmcli radio wifi`, after `rfkill unblock` for a soft block. A hardware switch wins |
| `bluetooth` | on or off | `bluetoothctl power`, after `rfkill unblock` |
| `power-mode` | `power-saver`, `balanced` or `performance` | `powerprofilesctl set` |
| `lid-plugged`, `lid-battery` | `awake` or `sleep` | that one side, written into the card's own logind file, then `systemctl reload systemd-logind` |
| `idle-sleep` | 10, 20, 60, or 0 (`never`) | `idle.conf`, then `bombadil-idle.service` is restarted |
| `scale` | one of the screen's offered scales, with the screen's name | `hyprctl -r eval 'hl.monitor(...)'` with the screen's name and the scale only, so its mode and place stay, then `screens.lua` |

### Wi-Fi

The list has one row for each network name, the strongest access point of it, the one in use first, then
kept ones, then by strength. Hidden networks are left out. A network encrypted with no password (OWE) reads
**Open**. A password has 8 to 64 characters and goes to `nmcli` on its standard input, never as a program
argument, which any process of the computer can read. `agentd` does not log it or send it back. When
NetworkManager does not say which networks it keeps, nothing is joined and the card says
`NetworkManager does not answer.`, because a join that failed could then not be cleared away safely.

A **new** network is joined with `nmcli device wifi connect`, with `--ask` and the password on standard
input when there is one. A join that fails deletes what `nmcli` kept of it, so a wrong password is not
remembered as the network's. One that needs a password opens the password box, and one that signs in with a
name and a password (802.1X) is refused with a sentence that points at **Wi-Fi settings…**, which runs
`nmtui` in the drawer.

A **kept** network is brought up with `nmcli connection up`, and a join that fails never deletes it. With no
password typed it is brought up as it is; if NetworkManager asks for one, the box opens. A password that is
typed is handed to the profile it has (`nmcli -w 45 connection up uuid U passwd-file /dev/stdin`). The wait
is longer because NetworkManager asks for the password only after the old one has failed, and a wrong one
may show as nothing but that wait running out: the card then says to check the password and keeps the box
open. A kept network that signs in with a name and a password gets the 802.1X sentence. NetworkManager does
not ask again for a WEP key it has stored once that key has worked, so a new key joins the network afresh
under the name `<name> (new key)`; only when that is up is the old profile deleted and the new one renamed,
and a join that fails deletes the new one alone. A kept WEP network that no longer gets an address asks for
its key in the same way.

### What is kept, and who reads it

| File | Written by | Read by |
|---|---|---|
| `~/.config/bombadil/screens.lua` | a size chosen for a screen | `share/hypr/bombadil.lua` at every load. It is loaded as data with no functions to call, and only a name of letters, digits, `_`, `.`, `-` with a scale from 1 to 3 is taken. It sets the scale of the screen's rule and nothing else of it, wins over Bombadil's own screen rules, and a `hl.monitor` line in the person's `hyprland.lua` wins over it. The card writes the file whole each time, so a line added to it by hand is not kept |
| `~/.config/bombadil/idle.conf` | the idle time | `bombadil-idle`, which `bombadil-idle.service` runs. With 20, nothing or anything it cannot read, it gives `hypridle` `share/lock/hypridle.conf` as it is; otherwise a copy in `$XDG_RUNTIME_DIR/bombadil/` with the sleep step moved or, for never, left out |
| `/etc/systemd/logind.conf.d/70-bombadil-lid.conf` | a side of the lid chosen on the card, with `sudo -n` | `systemd-logind` and, through it, `bombadil-lid-grace`. It holds only the sides chosen on the card, also when the choice is Bombadil's own default, so that it wins over an earlier file; what else it has as `Key=value` is written back. The card never removes it, and reads it with `sudo -n cat` when it cannot read it itself. A refresh keeps it |

The card reads the lid from logind itself (`busctl get-property`), so it shows what holds, whichever file
says it. `ignore` and `lock` show as **Stay awake**; the sleep and hibernate actions as **Sleep**; anything
else is named as set by a file of the person's, with nothing to press. If logind still says otherwise after
the reload, the card says `Another file in /etc/systemd/logind.conf.d says otherwise.`; its own file is
written all the same.

A charger that drops for a moment does not put a closed laptop to sleep: `bombadil-lid-grace` holds the lid
for a minute after the power goes, when the plugged-in side is **Stay awake**
([hardware](hardware.md#the-keys-the-lid-and-the-power-button)).

### When something is missing

| Missing | What the person sees |
|---|---|
| NetworkManager or `nmcli` | a sentence in place of the Wi-Fi controls |
| NetworkManager does not list what it keeps | a join says `NetworkManager does not answer.` and joins nothing |
| no Wi-Fi adapter, or one with no driver | the hardware probe's sentence, or `This computer has no Wi-Fi.` |
| `wpctl`, no output or no microphone | `No sound output found.` or `No microphone found.` |
| no backlight | `This screen has no brightness control here.` |
| no Bluetooth, or no `bluetoothctl` | no Bluetooth row |
| no `power-profiles-daemon` | no power mode row |
| no battery | no battery line on Quick; no lid or idle settings on Power |
| no `hyprctl` | `No screen settings here.` |
| `agentd` is down | the card opens with `…` in place of the readings, and its controls change nothing |

## Interfaces other pieces depend on

| Kind | Name | What it is |
|---|---|---|
| client message | `{"type":"settings","op":"get","section":"quick"\|"wifi"\|"sound"\|"display"\|"power","scan":bool}` | answered to the sender with `"op":"state"` and the section's parts |
| client message | `op` `set` (`key`, `value`, `screen`), `connect` (`ssid`, `password`), `disconnect`, `forget` (`ssid`), `terminal`, each with `section` | answered with `"op":"state"`, `did`, `ok`, `text`, `need_password`, `ssid` and the parts that moved |
| daemon message | `{"type":"settings","op":"open","section":...}` | sent to every client after a word opened the card |
| command | `bombadil settings [quick\|wifi\|sound\|display\|power] [--scan]` | prints the section as JSON; needs no `agentd` |
| command | `bombadil settings set KEY VALUE`, `set scale SCREEN N`, `connect NAME`, `disconnect`, `forget NAME` | exit 0 done, 1 refused with the reason on standard error, 2 usage. `connect` asks for a password on a terminal, or reads one line from standard input |
| command | `bombadil-idle` | runs `hypridle` with the chosen time |

The system prompt in `providers.py` tells the agent about the command. A `settings` change that a person's
client sends counts as a press, so a typed `undo` after it is not about an earlier note.

## Where state lives

The card keeps nothing on disk. The sound, the radios, the brightness and the power mode are kept by
PipeWire, NetworkManager, BlueZ, the kernel and `power-profiles-daemon`. The three files above are the only
ones Bombadil writes for it, and the first two are in the config folder, so the installer carries them from
a stick (`install/carry.list`). The lid file is under `/etc`: a refresh keeps it (`REFRESH_KEEP` in
`bombadil-install`), and an install from a stick does not bring one chosen on the stick.

## Principles it keeps

- [Degrade and recover](../principles.md#degrade-and-recover): each part reads by itself and says why when
  it cannot. A read that raises would take the whole tab with it, so return `available: false` instead.
- [Quiet at rest](../principles.md#quiet-at-rest): nothing is read while the card is down. A new part must
  be asked for through `read`, never by a timer of its own.
- [Stupidly simple](../principles.md#stupidly-simple): it is the clock and a word, not a window to find.
- [Plain files stay the truth](../principles.md#plain-files-stay-the-truth): what the card keeps is a file a
  person can read, edit and delete, read by the program that acts on it.
- [Something true in 200 ms](../principles.md#something-true-in-200-ms): the card is drawn at once, with
  `…` until a part has answered, and reads run in a thread off `agentd`'s loop.

## Extending it

To add a setting:

1. In `controls.py`, add a read that returns a small dictionary (`available` and `why` when the part can be
   missing) and name it in `read` for its section and in `after` for its key.
2. Add the key to the table in `Controls.set`, with a `_set_...` method that checks the value and raises
   `Refused` with one sentence. Run nothing before the value is checked.
3. In `SettingsState.qml`, add the property and take it in `handle`. If the control must not spring back
   while held, add it to `_show` and to the `held` checks. If an empty answer is something the card says, as
   with the updates and the screens, start the property as `null` and say nothing until it has an answer.
4. Draw it in `SettingsCard.qml`. Text stays `Text.PlainText`: names of networks and devices are other
   people's words.
5. If a word should open the card there, add it to `UTILITY_COMMANDS` in `launcher.py`, to
   `CARD_SECTIONS` in `agentd.py`, and to `SHOWS` in `finder.py` if the action only shows.
6. If it is kept in a file, have the program that acts on it read it, and treat a file it cannot parse as
   no choice.
7. Add tests with a stand-in for the program, and a row in the tables above and in
   [keys and timings](../ux/keys-and-timings.md).

## Tests

| File | What it covers |
|---|---|
| `tests/test_controls.py` | every read and set against stand-in programs, the password going to standard input only, new and kept networks and WEP keys, the lid file, the idle and screen files |
| `tests/test_agentd_settings.py` | the messages, the password not coming back, and words opening the card |
| `tests/test_settings_card_qml.py` | the card offscreen: every tab, the poll, sliders, the password box and where the keys go when it hides, late and other networks' answers, the two presses, **Show**, the card put away with nobody there; needs PySide6 |
| `tests/test_launcher.py` | the words |
| `tests/test_lock.py` | the idle unit and `bombadil-idle` with a chosen time |
| `tests/test_key.py` | `screens.lua` in the Hyprland config; needs `lupa` |
| `tests/test_installer.py` | a refresh keeps the lid file |
| `tests/test_lid_grace.py` | the minute a closed lid waits after the charger goes, and its unit |
| `tests/desktop/driver.py` | on a headless desktop, the word and a click on the clock open the card and Esc closes it |

```sh
python3 -m pytest tests/test_controls.py tests/test_agentd_settings.py tests/test_settings_card_qml.py
```

## Known gaps

- No key moves from the pill into the card, so it is worked with the pointer (`shell/shell.qml`,
  `Keys.onTabPressed`).
- `agentd` asks nothing about who sends a `settings` change
  ([security model, gap 33](../security-model.md#known-gaps)).
- A password typed for a kept network is handed to NetworkManager before anyone knows that it works, and
  NetworkManager may save it at once where the caller may change the connection, so a wrong one may replace
  the old one, which had already failed (`Controls._join_kept`). Not tried against a real NetworkManager.
- Giving a kept WEP network a new key replaces its profile, so settings the person put on the old one, such as
  a fixed address, are not on the new one (`Controls._join_anew`). Keys shorter than 8 characters, as a
  5-character WEP key is, are refused (`Controls.connect`).
- A chosen size applies at once even where the person's `hyprland.lua` has a line for that screen, which
  wins again at the next load. It is kept by the port's name, so another monitor on that port gets it.
- A lid choice made on a stick is not brought to an installed computer (`install/carry.list` names home
  files; the lid file is under `/etc`).
- A kept network is recognised by the name of its NetworkManager connection, so one saved under another
  name shows as not saved. **Forget** is offered only for the network in use.
- The card put away with nobody there is run only offscreen: `tests/desktop/idle.py` has no scene for it, and
  nothing shows that Hyprland tells the bar that nobody is there (`shell/shell.qml`, the first `IdleMonitor`).
