# Quick settings: sound, Wi-Fi, the screen and power, one press from the pill

> **Status:** Shipped
> **Code:** `src/bombadil/controls.py`, `agentd.py`, `launcher.py`, `bin/bombadil`, `shell/SettingsCard.qml`, `SettingsState.qml`, `shell.qml`, `share/hypr/bombadil.lua`, `packaging/bombadil/root/usr/bin/bombadil-idle`
> **Design:** this page and [D-1990 to D-1999](../decisions/shell-desk-and-widgets.md#d-1990). It builds [D-504](../decisions/shell-desk-and-widgets.md#d-504) and the status card of [D-1139](../decisions/installed-os-and-updates.md#d-1139), from [the UX brief](ux-brief.md#not-designed-yet), and changes part of [D-1127](../decisions/installed-os-and-updates.md#d-1127)
> **Decided by:** the owner asked for a native widget for sound, Wi-Fi, the display and general options such as sleep and what happens when power is plugged in (2026-12-26). The rest are defaults
> **Verified:** 2026-12-26 against the change that adds this page: the card, the words, the command, the kept files and the tests named at the foot of [the architecture page](../architecture/quick-settings.md#tests). The tests use stand-ins: nothing was run against a real sound card, NetworkManager, BlueZ, compositor or logind. The lines on kept networks, the card's foot, its closing and the lid were changed the same day from the code that fixed that change, without running its tests

The music is too loud and the Wi-Fi here wants a password. You click the clock. A card opens above the
pill: Wi-Fi and what it is connected to, Bluetooth, a volume slider, a brightness slider, the battery,
the power mode, and **Lock**, **Sleep**, **Restart**, **Shut down**. The tabs at its foot go further:
**Wi-Fi** lists the networks with how strong each is and asks for a password in the row, **Sound**
chooses the speaker and the microphone, **Display** sets how big everything is drawn, and **Power**
says what closing the lid does, plugged in and on battery, and when an unused laptop sleeps. You opened
no settings program, no model was asked, and it would have done the same with no network at all.
Typing `power` in the pill opens the same card at that tab.

## The rules

1. **No model and no network.** Every reading and every change goes to the computer's own programs, so
   the card works before the first sign-in, at a usage limit and offline.
2. **It opens when you ask.** A click on the clock or a word. It never opens by itself, and it reads the
   machine only while it is up.
3. **It shows how the machine stands.** A volume changed with the keys, or a cable pulled out, shows
   within a few seconds. What your hand is on does not jump back while you hold it.
4. **A missing part costs that part.** No Wi-Fi adapter, no sound card or a screen with no backlight
   gets one plain sentence or no row, never an error and never a card that will not open.
5. **One press, except for the two that end things.** **Restart** and **Shut down** ask once more, on
   the button itself.
6. **A choice is kept where the thing that acts on it reads it**, by the service that owns it or in a
   file you can read and delete.
7. **A password goes one way.** It is typed into the card and handed to NetworkManager. Bombadil keeps no
   copy, logs none and sends none back. It is typed and never spoken: push to talk does not start while the
   box is open.

## What you see

| Tab | Opened by | What is on it |
|---|---|---|
| **Quick** | a click on the clock, `settings` | Wi-Fi with its switch and **Networks**; Bluetooth with its switch and **Devices**; volume with **Mute**; brightness; the battery; **Power mode** (**Saver**, **Balanced**, **Full**); **Lock**, **Sleep**, **Restart**, **Shut down**; what waits to be updated, with **Show** |
| **Wi-Fi** | `wifi`, `network` | The switch, **Look again**, a row per network with its strength and **Connected**, **Saved**, **Password** or **Open**. A press joins it, and asks for the password in the row where one is needed, a saved network's too when the one it has no longer works; a saved network is never thrown away for a try that failed. A press on the network in use offers **Disconnect** and **Forget**. **Wi-Fi settings…** for the rest |
| **Sound** | `sound`, `volume` | Volume and microphone level, each with **Mute**, and the speakers and microphones to choose from when there is more than one |
| **Display** | `brightness`, `display` | Brightness, and each screen with its resolution, its rate and **Size** in percent |
| **Power** | `battery`, `power` | The battery and power mode; **Closing the lid**, **Plugged in** and **On battery**, each **Stay awake** or **Sleep**; **Sleep when nobody is there, on battery** (10 min, 20 min, 1 hour, Never); the four buttons |

A second click on the clock, Esc, the **×** or a click elsewhere puts the card away. So does typing in
the pill: the card never sits between you and an ask. So do five minutes with nobody there. The tabs and
the **×** are at the foot of the card, by the pill, so that they stay under the pointer while the card above
them grows or shrinks. When something does not take, one sentence at the top of the card says why.

In a terminal, and for the agent, `bombadil settings` prints the same readings as JSON and
`bombadil settings set KEY VALUE` changes one.

## Where choices are kept

| What you choose | Where it is kept |
|---|---|
| Volume, mute, speaker, microphone | PipeWire |
| Wi-Fi networks and their passwords, the radio | NetworkManager |
| Bluetooth on or off | BlueZ |
| Brightness | the screen's backlight |
| Power mode | power-profiles-daemon |
| Screen size | `~/.config/bombadil/screens.lua` |
| Sleep when nobody is there | `~/.config/bombadil/idle.conf` |
| Closing the lid | `/etc/systemd/logind.conf.d/70-bombadil-lid.conf`, which holds the sides you chose; a refresh keeps it |

## Decisions I picked a default for

**Where does it open?** At the clock, the one thing on the pill that was already there to be pressed,
and by word. Not taken: a new icon beside the clock (one more thing to learn) and a row of icons for
sound, network and battery (a bar by another name).

**One card or several?** One, with five tabs, opened at the tab the word means. Not taken: a card for
each subject, which needs as many ways to open them and leaves no place for the whole picture.

**What about the updates card the clock opened?** The clock opens quick settings, and the count of what
waits is its last row, with **Show** for the card of updates. The words `updates` and `check updates`
open that card as before. Not taken: a second place to click, and updates drawn above the settings on
every press.

**How is the machine read?** When the card opens and every three seconds while it is up, only for the
tab shown. Not taken: listening to each service's signals, which is several listeners to keep alive for
a card that is mostly closed.

**What can the lid do?** **Stay awake** or **Sleep**, for plugged in and for battery, with the defaults
unchanged: awake when plugged in, asleep on battery. A file of the person's own that sets something
else (power off, nothing but lock the screen on a key) is named on that side with nothing to press.
Only the side you press is written, so a side your own file sets stays yours. A charger that drops for a
moment does not put a closed laptop to sleep: the lid is looked at again a minute after the power goes.
Not taken: all of logind's actions, most of which nobody wants from a card.

**When may an unused laptop sleep?** After 10, 20 or 60 minutes on battery, or never; 20 as before.
Plugged in it never sleeps by itself, and that is not a choice. Not taken: separate times for the screen
to dim and lock.

**Which screen sizes are offered?** Only those that give whole pixels on that screen and, above 100%, leave at
least 720 lines, so no choice can leave too little room to set it back. Not taken: a free slider, and
resolutions and refresh rates.

**Does a press that ends the session ask?** **Restart** and **Shut down** take a second press within
four seconds. **Lock** and **Sleep** act at once, and the typed words act at once as before. Not taken:
a dialog, and no guard at all for two buttons that sit a finger from a slider.

**Is the card the only way?** No. `bombadil settings` gives a terminal and the agent the same readings
and changes, and needs no daemon. Not taken: a tool of the agent's own beside the command.

## Cut, and why

- **A settings window.** A window to find is what the pill exists to avoid.
- **Pairing a Bluetooth device in the card.** Pairing asks for codes and confirmations; **Devices** opens
  `bluetui`, which does that already.
- **Hidden networks, networks that sign in with a name and a password, fixed addresses.** **Wi-Fi
  settings…** opens `nmtui` in the drawer.
- **Resolution, refresh rate and the arrangement of screens.** A wrong one can leave a black screen. The
  Hyprland config is where they are set, and the agent can edit it.

## Not built

- A tip, or a scene in Tips, that shows the click on the clock and the words.
- **Forget** for a saved network that is not the one in use.
- The crossed-out moon beside the clock and **Sleep anyway** from
  [Riding with Bombadil](passenger-brief.md#decisions-i-picked-a-default-for).

## Extends or changes the earlier briefs

- [The UX brief](ux-brief.md#5-answers-you-can-touch) said that a click on the clock opens the Wi-Fi,
  sound and brightness controls without asking anything. This is that click and that card, with more on it.
- [Riding with Bombadil](passenger-brief.md#6-updates-you-can-watch) put the count of waiting updates
  behind the clock. It stays there, as one row of the card.
- The words that open a built-in card without a model, from the UX brief, gain `settings`, `display` and
  `power`, and `wifi`, `sound`, `brightness` and `battery` open the card too.
- A plugged-in laptop with its lid closed stays awake by default
  ([D-1948](../decisions/everyday-work.md#d-1948)) and an unused one on battery sleeps after 20 minutes
  ([D-1797](../decisions/installed-os-and-updates.md#d-1797)). Both become choices; neither default moves.
- [Full access with undo](../principles.md#full-access-with-undo) asks for no confirm dialog on what undo
  can reverse. The second press on **Restart** and **Shut down** is a guard on the person's own button for
  what undo cannot bring back, unsaved work, and it is no dialog. The agent is asked for nothing more.
- [The person is a passenger](../principles.md#the-person-is-a-passenger) counts a settings page as working
  against the rule that the agent drives. This card is kept to what a hand does faster than a sentence, it is
  one card and no page to find, and the agent can do the same with `bombadil settings`.
