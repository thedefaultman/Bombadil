import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Bombadil as Kit

// The quick settings above the pill, in the Widgets card's shape: a click on the clock, or the words "settings",
// "wifi", "sound", "brightness", "battery", "display" or "power", which open it at their part. Sound, Wi-Fi,
// Bluetooth, the screens and power are set here with no model, so they work with no network
// (src/bombadil/controls.py does the reading and the setting, SettingsState.qml the asking).
//
// Orange is only what the kit's own pieces draw orange: a switch that is on, and the edge of a button that is the one
// thing to do next (Connect under a password box; Restart or Shut down, waiting for its second press). The rest is
// ink and hairlines: orange is the machine acting, and this is you choosing. The tabs and the x are at the foot, by
// the pill, so that they stay put under the pointer while the card above them changes its height. Esc, a click
// elsewhere or typing puts the card away (shell.qml, which also keeps it open only while the pill holds the keyboard);
// so does the small x.
Rectangle {
    id: card
    objectName: "settingsCard"
    required property var settings        // a SettingsState
    property bool active: true            // the bar of the screen that holds the keyboard; the others draw nothing
    property bool talking: false          // a take is on: a password box waits, so that the keys stay the take's
    property int maxHeight: 520           // what the screen can give it

    readonly property bool shown: active && settings.open
    readonly property string section: settings.section
    signal closed()                       // the x, or something that ends the card: give the keyboard back
    signal typingDone()                   // the password box is put away: the pill has the keys again
    signal showUpdates()

    implicitWidth: 380
    implicitHeight: shown ? body.implicitHeight + 24 : 0
    radius: Kit.Theme.radiusLine
    color: Kit.Theme.glassLine
    border.width: 1
    border.color: Kit.Theme.border
    opacity: shown ? 1 : 0
    visible: opacity > 0
    clip: true
    Behavior on opacity { NumberAnimation { duration: Kit.Theme.normal } }
    Behavior on implicitHeight { NumberAnimation { duration: Kit.Theme.fast; easing.type: Easing.OutCubic } }
    // From anything in the card that has the keyboard. (The password box takes its own first, to put only itself away.)
    Keys.onEscapePressed: card.closed()

    function percent(part) { return part && part.value !== undefined ? part.value : 0 }

    // ---- the pieces ------------------------------------------------------------------------------------------------

    component Line: Text {
        font.family: Kit.Theme.fontFamily
        color: Kit.Theme.fg
        font.pixelSize: Kit.Theme.smallSize
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
    }
    component Caption: Text {
        font.family: Kit.Theme.fontFamily
        color: Kit.Theme.muted
        font.pixelSize: Kit.Theme.captionSize
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
    }
    component Rule: Rectangle {
        Layout.fillWidth: true
        Layout.topMargin: 2
        Layout.bottomMargin: 2
        implicitHeight: 1
        color: Kit.Theme.border
    }

    // A word that is a button: muted until the pointer or the keyboard is on it.
    component Word: Item {
        id: word
        property bool copySkip: true
        property string label: ""
        signal pressed()
        implicitWidth: wordText.implicitWidth + 8
        implicitHeight: 24
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: label
        Text {
            id: wordText
            anchors.centerIn: parent
            text: word.label
            color: wordHover.hovered || word.activeFocus ? Kit.Theme.fg : Kit.Theme.muted
            font.family: Kit.Theme.fontFamily
            font.pixelSize: Kit.Theme.captionSize
            textFormat: Text.PlainText
        }
        HoverHandler { id: wordHover; cursorShape: Qt.PointingHandCursor }
        TapHandler { gesturePolicy: TapHandler.ReleaseWithinBounds; onTapped: word.pressed() }
        Keys.onReturnPressed: word.pressed()
        Keys.onSpacePressed: word.pressed()
    }

    // The kit's switch (36 by 20, the knob 14).
    component Toggle: Rectangle {
        id: toggle
        property bool copySkip: true
        property bool on: false
        property bool usable: true
        property string label: ""
        signal flipped(bool to)
        implicitWidth: 36
        implicitHeight: 20
        radius: height / 2
        opacity: usable ? 1 : 0.4
        activeFocusOnTab: usable
        Accessible.role: Accessible.CheckBox
        Accessible.name: label
        Accessible.checked: on
        color: on ? (flip.pressed ? Kit.Theme.accentPressed : over.hovered ? Kit.Theme.accentHover : Kit.Theme.accent)
                  : (over.hovered ? Qt.lighter(Kit.Theme.borderStrong, 1.2) : Kit.Theme.borderStrong)
        border.width: activeFocus ? Kit.Theme.focusRing : 0
        border.color: Kit.Theme.borderActive
        Behavior on color { ColorAnimation { duration: Kit.Theme.fast } }
        Rectangle {
            x: toggle.on ? parent.width - width - 3 : 3
            y: 3
            width: 14; height: 14; radius: 7
            color: toggle.on ? Kit.Theme.accentFg : Kit.Theme.fg
            Behavior on x { NumberAnimation { duration: Kit.Theme.fast; easing.type: Easing.OutCubic } }
        }
        HoverHandler { id: over; enabled: toggle.usable; cursorShape: Qt.PointingHandCursor; margin: 6 }
        TapHandler {
            id: flip
            enabled: toggle.usable
            margin: 6
            gesturePolicy: TapHandler.ReleaseWithinBounds
            onTapped: toggle.flipped(!toggle.on)
        }
        Keys.onSpacePressed: if (usable) toggle.flipped(!toggle.on)
        Keys.onReturnPressed: if (usable) toggle.flipped(!toggle.on)
    }

    // One choice out of a few, as the Widgets card draws it: a hairline pill, the chosen part raised.
    component Choice: Rectangle {
        id: choice
        property var options: []              // [{id, title}]
        property var current
        property string name: ""
        signal chosen(var id)
        implicitWidth: parts.implicitWidth + 2
        implicitHeight: 24
        radius: height / 2
        color: "transparent"
        border.width: 1
        border.color: Kit.Theme.border
        Row {
            id: parts
            x: 1
            y: 1
            // By position, so a choice that agentd says again is the same part and a press on it is not lost.
            Repeater {
                model: choice.options.length
                Rectangle {
                    id: part
                    required property int index
                    readonly property var modelData: choice.options[index] || ({ id: "", title: "" })
                    property bool copySkip: true
                    objectName: choice.name + "-" + modelData.id
                    readonly property bool current: choice.current === modelData.id
                    width: partLabel.implicitWidth + 18
                    height: 22
                    radius: height / 2
                    color: current ? Kit.Theme.raised : "transparent"
                    activeFocusOnTab: !current
                    border.width: activeFocus ? Kit.Theme.focusRing : 0
                    border.color: Kit.Theme.borderActive
                    Accessible.role: Accessible.RadioButton
                    Accessible.name: modelData.title
                    Accessible.checked: current
                    Text {
                        id: partLabel
                        anchors.centerIn: parent
                        font.family: Kit.Theme.fontFamily
                        text: part.modelData.title
                        color: part.current || partHover.hovered ? Kit.Theme.fg : Kit.Theme.muted
                        font.pixelSize: Kit.Theme.captionSize
                        textFormat: Text.PlainText
                    }
                    HoverHandler { id: partHover; cursorShape: part.current ? Qt.ArrowCursor : Qt.PointingHandCursor }
                    TapHandler {
                        enabled: !part.current
                        gesturePolicy: TapHandler.ReleaseWithinBounds
                        onTapped: choice.chosen(part.modelData.id)
                    }
                    Keys.onSpacePressed: if (!current) choice.chosen(modelData.id)
                    Keys.onReturnPressed: if (!current) choice.chosen(modelData.id)
                }
            }
        }
    }

    // A level from 0 to 100. While it is dragged it shows what the hand says; the value goes out a few times a second
    // and once more at the end. Left and right arrows move it by 5.
    component Level: Item {
        id: level
        property int value: 0
        property bool usable: true
        property string label: ""
        property int dragged: -1
        property int sent: -1
        readonly property int now: dragged >= 0 ? dragged : value
        signal moved(int to)
        implicitHeight: 24
        activeFocusOnTab: usable
        opacity: usable ? 1 : 0.4
        Accessible.role: Accessible.Slider
        Accessible.name: label
        function at(x) { return Math.max(0, Math.min(100, Math.round((x - 7) * 100 / Math.max(1, width - 14)))) }
        function send(v) { if (v !== sent) { sent = v; moved(v) } }
        function nudge(by) { if (usable) { sent = -1; send(Math.max(0, Math.min(100, value + by))) } }
        Rectangle {
            y: 10
            width: parent.width
            height: 4
            radius: 2
            color: Kit.Theme.borderStrong
            Rectangle { width: parent.width * level.now / 100; height: 4; radius: 2; color: Kit.Theme.fg }
        }
        Rectangle {
            x: (level.width - width) * level.now / 100
            y: 5
            width: 14; height: 14; radius: 7
            color: Kit.Theme.fg
            border.width: level.activeFocus ? Kit.Theme.focusRing : 0
            border.color: Kit.Theme.borderActive
        }
        MouseArea {
            anchors.fill: parent
            enabled: level.usable
            preventStealing: true
            cursorShape: Qt.PointingHandCursor
            onPressed: mouse => { level.sent = -1; level.dragged = level.at(mouse.x); pace.restart(); level.send(level.dragged) }
            onPositionChanged: mouse => { if (pressed) level.dragged = level.at(mouse.x) }
            onReleased: { pace.stop(); level.send(level.dragged); level.dragged = -1 }
            onCanceled: { pace.stop(); level.dragged = -1 }
        }
        Keys.onLeftPressed: nudge(-5)
        Keys.onRightPressed: nudge(5)
        Timer {
            id: pace
            interval: 90
            repeat: true
            onTriggered: if (level.dragged >= 0) level.send(level.dragged)
        }
    }

    // A name, a level and what it is at.
    component LevelRow: RowLayout {
        id: levelRow
        property string title: ""
        property var part: null              // {available, value, muted?, why?}
        property string key: ""              // "volume", "mic-volume" or "brightness"
        property string muteKey: ""          // "mute" or "mic-mute"; none for the light
        readonly property bool usable: !!(part && part.available)
        Layout.fillWidth: true
        spacing: 8
        Line { text: levelRow.title; Layout.preferredWidth: 82 }
        Level {
            objectName: levelRow.key + "Level"
            Layout.fillWidth: true
            visible: levelRow.usable
            usable: levelRow.usable
            label: levelRow.title
            value: card.percent(levelRow.part)
            onMoved: to => card.settings.set(levelRow.key, to)
        }
        Caption {
            visible: !levelRow.usable
            Layout.fillWidth: true
            text: levelRow.part ? (levelRow.part.why || "") : "…"
        }
        Caption {
            objectName: levelRow.key + "Value"
            visible: levelRow.usable
            Layout.preferredWidth: 34
            horizontalAlignment: Text.AlignRight
            text: card.percent(levelRow.part) + "%"
        }
        // Kept (unseen) where there is no mute, so that the sliders of a column are of one length.
        Word {
            objectName: levelRow.muteKey + "Word"
            visible: levelRow.usable
            opacity: levelRow.muteKey !== "" ? 1 : 0
            enabled: levelRow.muteKey !== ""
            Layout.preferredWidth: 52
            label: levelRow.part && levelRow.part.muted ? "Unmute" : "Mute"
            onPressed: card.settings.set(levelRow.muteKey, !(levelRow.part && levelRow.part.muted))
        }
    }

    // The list of speakers or microphones: the one in use has the mark.
    component Devices: ColumnLayout {
        id: devices
        property var rows: []
        property string key: ""
        Layout.fillWidth: true
        spacing: 0
        visible: rows.length > 1
        Repeater {
            model: devices.rows.length
            Item {
                id: device
                required property int index
                readonly property var d: devices.rows[index] || ({})
                property bool copySkip: true
                objectName: devices.key + "Device-" + d.id
                Layout.fillWidth: true
                implicitHeight: 26
                activeFocusOnTab: !d.default
                Accessible.role: Accessible.RadioButton
                Accessible.name: d.name || ""
                Accessible.checked: d.default === true
                Rectangle {
                    anchors.fill: parent
                    radius: 8
                    color: device.d.default ? Kit.Theme.raised : "transparent"
                    border.width: device.activeFocus ? Kit.Theme.focusRing : 0
                    border.color: Kit.Theme.borderActive
                }
                Line {
                    x: 8
                    width: parent.width - 16
                    anchors.verticalCenter: parent.verticalCenter
                    text: device.d.name || ""
                    color: device.d.default || over.hovered ? Kit.Theme.fg : Kit.Theme.muted
                    font.pixelSize: Kit.Theme.captionSize
                }
                HoverHandler { id: over; cursorShape: device.d.default ? Qt.ArrowCursor : Qt.PointingHandCursor }
                TapHandler {
                    enabled: !device.d.default
                    gesturePolicy: TapHandler.ReleaseWithinBounds
                    onTapped: card.settings.set(devices.key, device.d.id)
                }
                Keys.onReturnPressed: card.settings.set(devices.key, d.id)
                Keys.onSpacePressed: card.settings.set(devices.key, d.id)
            }
        }
    }

    component PowerButtons: RowLayout {
        Layout.fillWidth: true
        spacing: 6
        Repeater {
            model: [{ id: "lock", title: "Lock" }, { id: "sleep", title: "Sleep" },
                    { id: "restart", title: "Restart" }, { id: "shutdown", title: "Shut down" }]
            CardButton {
                required property var modelData
                objectName: "power-" + modelData.id
                compact: true
                Layout.fillWidth: true
                tone: card.settings.armed === modelData.id ? "primary" : "quiet"
                label: card.settings.armed === modelData.id ? (modelData.id === "restart" ? "Restart now?" : "Off now?")
                                                            : modelData.title
                onActivated: card.settings.power(modelData.id)
            }
        }
    }

    component ProfileRow: RowLayout {
        Layout.fillWidth: true
        spacing: 8
        visible: !!(card.settings.profile && card.settings.profile.available)
        Line { text: "Power mode"; Layout.fillWidth: true }
        Choice {
            name: "profile"
            current: card.settings.profile ? card.settings.profile.value : ""
            options: (card.settings.profile && card.settings.profile.choices || []).map(
                id => ({ id: id, title: { "power-saver": "Saver", "balanced": "Balanced", "performance": "Full" }[id] || id }))
            onChosen: id => card.settings.set("power-mode", id)
        }
    }

    // ---- the card ----------------------------------------------------------------------------------------------------

    ColumnLayout {
        id: body
        // A card on its way out takes no press: it is already gone as far as the machine is concerned.
        enabled: card.shown
        // By its foot: the tabs stay where they are while the card grows or shrinks over them.
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 12; leftMargin: 18; rightMargin: 12 }
        spacing: 8

        // Why the last change did not take, in one plain sentence.
        Caption {
            objectName: "settingsNote"
            Layout.fillWidth: true
            visible: card.settings.note !== ""
            text: card.settings.note
            color: Kit.Theme.badInk
        }

        CardScroll {
            id: scroll
            objectName: "settingsScroll"
            Layout.fillWidth: true
            // It reaches into the card's right padding and each part keeps back from it, so that the mark that says
            // there is more never lies over a switch.
            Layout.rightMargin: -gutter
            maxHeight: Math.max(160, card.maxHeight - 96)
            spacing: 8
            readonly property int gutter: 8

            // ---- Quick ----
            ColumnLayout {
                id: quick
                visible: card.section === "quick"
                Layout.rightMargin: scroll.gutter
                Layout.fillWidth: true
                spacing: 8

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        Line { text: "Wi-Fi"; Layout.fillWidth: true }
                        Caption {
                            objectName: "quickWifiLine"
                            Layout.fillWidth: true
                            text: {
                                const w = card.settings.wifi
                                if (!w) return "…"
                                if (!w.available) return w.why || ""
                                if (w.hard) return "Switched off by a key or switch on the computer."
                                if (!w.on) return "Off"
                                return w.connected ? "Connected to " + w.connected
                                                   : w.connecting ? "Connecting…" : "Not connected"
                            }
                        }
                    }
                    Word { objectName: "quickWifiMore"; label: "Networks"; onPressed: card.settings.go("wifi") }
                    Toggle {
                        objectName: "quickWifiSwitch"
                        label: "Wi-Fi"
                        on: !!(card.settings.wifi && card.settings.wifi.on)
                        usable: !!(card.settings.wifi && card.settings.wifi.available && !card.settings.wifi.hard)
                        onFlipped: to => card.settings.set("wifi", to)
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    visible: !!(card.settings.bluetooth && card.settings.bluetooth.available)
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        Line { text: "Bluetooth"; Layout.fillWidth: true }
                        Caption {
                            objectName: "quickBluetoothLine"
                            Layout.fillWidth: true
                            text: {
                                const b = card.settings.bluetooth
                                if (!b || !b.available) return ""
                                if (b.hard) return "Switched off by a key or switch on the computer."
                                if (b.why) return b.why
                                if (!b.on) return "Off"
                                return b.connected.length ? "Connected to " + b.connected.join(", ") : "On"
                            }
                        }
                    }
                    Word { objectName: "quickBluetoothMore"; label: "Devices"; onPressed: card.settings.devices() }
                    Toggle {
                        objectName: "quickBluetoothSwitch"
                        label: "Bluetooth"
                        on: !!(card.settings.bluetooth && card.settings.bluetooth.on)
                        usable: !!(card.settings.bluetooth && !card.settings.bluetooth.hard)
                        onFlipped: to => card.settings.set("bluetooth", to)
                    }
                }

                Rule {}
                LevelRow { title: "Volume"; part: card.settings.volume; key: "volume"; muteKey: "mute" }
                LevelRow { title: "Brightness"; part: card.settings.brightness; key: "brightness" }
                Rule {}

                Caption {
                    objectName: "quickBattery"
                    Layout.fillWidth: true
                    visible: !!(card.settings.battery && card.settings.battery.present)
                    text: card.settings.battery && card.settings.battery.present
                          ? "Battery " + card.settings.battery.percent + "% · " + card.settings.battery.text : ""
                }
                ProfileRow {}
                PowerButtons {}

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    Caption {
                        objectName: "quickUpdates"
                        Layout.fillWidth: true
                        text: card.settings.updates === null ? "…" : card.settings.updates || "No updates are waiting."
                    }
                    Word {
                        objectName: "quickUpdatesShow"
                        label: "Show"
                        onPressed: card.showUpdates()
                    }
                }
            }

            // ---- Wi-Fi ----
            ColumnLayout {
                id: wifiPart
                visible: card.section === "wifi"
                Layout.rightMargin: scroll.gutter
                Layout.fillWidth: true
                spacing: 6
                readonly property var w: card.settings.wifi

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    Line {
                        objectName: "wifiLine"
                        Layout.fillWidth: true
                        text: {
                            const w = wifiPart.w
                            if (!w) return "Looking…"
                            if (!w.available) return "Wi-Fi"
                            return w.connected ? "Connected to " + w.connected : w.on ? "Not connected" : "Wi-Fi is off"
                        }
                    }
                    Word {
                        objectName: "wifiScan"
                        visible: !!(wifiPart.w && wifiPart.w.available && wifiPart.w.on)
                        label: card.settings.scanning ? "Looking…" : "Look again"
                        onPressed: card.settings.refresh(true)
                    }
                    Toggle {
                        objectName: "wifiSwitch"
                        label: "Wi-Fi"
                        visible: !!(wifiPart.w && wifiPart.w.available)
                        on: !!(wifiPart.w && wifiPart.w.on)
                        usable: !!(wifiPart.w && !wifiPart.w.hard)
                        onFlipped: to => card.settings.set("wifi", to)
                    }
                }
                Caption {
                    Layout.fillWidth: true
                    visible: !!(wifiPart.w && (!wifiPart.w.available || wifiPart.w.hard || wifiPart.w.wired))
                    text: !wifiPart.w ? "" : !wifiPart.w.available ? (wifiPart.w.why || "")
                          : wifiPart.w.hard ? "A key or a switch on the computer keeps the Wi-Fi off."
                          : "A cable is connected too."
                }

                Repeater {
                    model: wifiPart.w && wifiPart.w.on && wifiPart.w.networks ? wifiPart.w.networks.length : 0
                    ColumnLayout {
                        id: net
                        required property int index
                        readonly property var n: (wifiPart.w.networks || [])[index] || ({})
                        readonly property bool asking: card.settings.askFor === n.ssid && n.ssid !== undefined
                                                       && !card.talking
                        readonly property bool joining: card.settings.joining === n.ssid
                        property bool open: false       // the choices of one that is kept or in use
                        Layout.fillWidth: true
                        spacing: 4

                        function join() {
                            if (n.active) { open = !open; return }
                            if (n.known) card.settings.connect(n.ssid)
                            else if (n.enterprise) card.settings.note = "This network signs in with a name and a password: use the Wi-Fi settings."
                            else if (n.secure && card.talking) card.settings.note = "Finish talking, then press it again."
                            else if (n.secure) card.settings.askPassword(n.ssid)
                            else card.settings.connect(n.ssid)
                        }

                        Item {
                            objectName: "network-" + net.n.ssid
                            property bool copySkip: false
                            Layout.fillWidth: true
                            implicitHeight: 30
                            activeFocusOnTab: true
                            Accessible.role: Accessible.Button
                            Accessible.name: net.n.ssid || ""
                            Rectangle {
                                anchors.fill: parent
                                radius: 8
                                color: net.n.active || over.hovered ? Kit.Theme.raised : "transparent"
                                border.width: parent.activeFocus ? Kit.Theme.focusRing : 0
                                border.color: Kit.Theme.borderActive
                            }
                            RowLayout {
                                anchors { fill: parent; leftMargin: 8; rightMargin: 8 }
                                spacing: 8
                                // Four steps of how strong it is.
                                Row {
                                    spacing: 2
                                    Repeater {
                                        model: 4
                                        Rectangle {
                                            required property int index
                                            anchors.bottom: parent.bottom
                                            width: 3
                                            height: 4 + index * 3
                                            radius: 1
                                            color: (net.n.signal || 0) > index * 25 ? Kit.Theme.fg : Kit.Theme.borderStrong
                                        }
                                    }
                                }
                                Line { text: net.n.ssid || ""; Layout.fillWidth: true }
                                Caption {
                                    text: net.joining ? "Connecting…" : net.n.active ? "Connected"
                                          : net.n.known ? "Saved" : net.n.secure ? "Password" : "Open"
                                }
                            }
                            HoverHandler { id: over; cursorShape: Qt.PointingHandCursor }
                            // The rows are by position, and a new answer may sort them again under a finger: the
                            // press joins the network it was made on, or none.
                            TapHandler {
                                property string pressedOn: ""
                                gesturePolicy: TapHandler.ReleaseWithinBounds
                                onPressedChanged: if (pressed) pressedOn = net.n.ssid || ""
                                onTapped: if (pressedOn === net.n.ssid) net.join()
                            }
                            Keys.onReturnPressed: net.join()
                            Keys.onSpacePressed: net.join()
                        }

                        RowLayout {
                            visible: net.open && !!net.n.active
                            Layout.fillWidth: true
                            spacing: 6
                            CardButton {
                                objectName: "disconnect"
                                compact: true
                                label: "Disconnect"
                                onActivated: card.settings.disconnect()
                            }
                            CardButton {
                                objectName: "forget"
                                compact: true
                                label: "Forget"
                                onActivated: card.settings.forget(net.n.ssid)
                            }
                        }

                        // The password goes to agentd and from there to nmcli on its input. It is kept nowhere here
                        // after the press.
                        RowLayout {
                            id: ask
                            visible: net.asking
                            Layout.fillWidth: true
                            spacing: 6
                            // A hidden item keeps the keyboard, and the next line typed with its Enter would go out as
                            // a password: when the box goes, its words go and the pill has the keys again. (`focus`, not
                            // `activeFocus`: a card being closed is disabled, and would take the keys back when it is
                            // up again.)
                            function holdsKeys() { return password.focus || connectButton.focus }
                            onVisibleChanged: {
                                if (visible) {
                                    Qt.callLater(() => { if (ask.visible) password.forceActiveFocus() })
                                    return
                                }
                                password.text = ""
                                if (holdsKeys()) card.typingDone()
                            }
                            // (Wi-Fi switched off takes the whole row away instead.)
                            Component.onDestruction: if (holdsKeys()) card.typingDone()
                            Rectangle {
                                Layout.fillWidth: true
                                implicitHeight: 30
                                radius: 8
                                color: Kit.Theme.raised
                                border.width: 1
                                border.color: password.activeFocus ? Kit.Theme.borderActive : Kit.Theme.borderStrong
                                TextField {
                                    id: password
                                    objectName: "passwordField"
                                    onActiveFocusChanged: if (activeFocus) card.settings.box = password
                                    anchors.fill: parent
                                    leftPadding: 10
                                    rightPadding: 10
                                    echoMode: TextInput.Password
                                    placeholderText: "Password"
                                    placeholderTextColor: Kit.Theme.muted
                                    color: Kit.Theme.fg
                                    font.family: Kit.Theme.fontFamily
                                    font.pixelSize: Kit.Theme.smallSize
                                    background: null
                                    ContextMenu.menu: null
                                    maximumLength: 64
                                    function send() {
                                        if (text.length < 8) { card.settings.note = "A Wi-Fi password has 8 to 63 characters."; return }
                                        const said = text
                                        text = ""
                                        card.settings.connect(net.n.ssid, said)
                                    }
                                    Keys.onReturnPressed: send()
                                    Keys.onEnterPressed: send()
                                    Keys.onEscapePressed: card.settings.askFor = ""
                                }
                            }
                            CardButton {
                                id: connectButton
                                objectName: "connect"
                                compact: true
                                tone: "primary"
                                label: "Connect"
                                onActivated: password.send()
                            }
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    Item { Layout.fillWidth: true }
                    Word { objectName: "wifiTerminal"; label: "Wi-Fi settings…"; onPressed: card.settings.terminal() }
                }
            }

            // ---- Sound ----
            ColumnLayout {
                visible: card.section === "sound"
                Layout.rightMargin: scroll.gutter
                Layout.fillWidth: true
                spacing: 6
                LevelRow { title: "Volume"; part: card.settings.volume; key: "volume"; muteKey: "mute" }
                Devices { rows: card.settings.sinks; key: "output" }
                Rule {}
                LevelRow { title: "Microphone"; part: card.settings.mic; key: "mic-volume"; muteKey: "mic-mute" }
                Devices { rows: card.settings.sources; key: "input" }
            }

            // ---- Display ----
            ColumnLayout {
                visible: card.section === "display"
                Layout.rightMargin: scroll.gutter
                Layout.fillWidth: true
                spacing: 8
                LevelRow { title: "Brightness"; part: card.settings.brightness; key: "brightness" }
                Rule {}
                Repeater {
                    model: card.settings.screens ? card.settings.screens.length : 0
                    ColumnLayout {
                        id: screenRow
                        required property int index
                        readonly property var s: (card.settings.screens || [])[index] || ({})
                        Layout.fillWidth: true
                        spacing: 4
                        Line { Layout.fillWidth: true; text: screenRow.s.title || "" }
                        Caption {
                            Layout.fillWidth: true
                            text: screenRow.s.off ? "Turned off"
                                  : (screenRow.s.mode || "") + (screenRow.s.hz ? " · " + screenRow.s.hz + " Hz" : "")
                        }
                        RowLayout {
                            visible: !screenRow.s.off
                            Layout.fillWidth: true
                            spacing: 8
                            Caption { text: "Size" }
                            Choice {
                                name: "scale-" + screenRow.s.name
                                current: screenRow.s.scale
                                options: (screenRow.s.scales || []).map(v => ({ id: v, title: Math.round(v * 100) + "%" }))
                                onChosen: id => card.settings.set("scale", id, screenRow.s.name)
                            }
                        }
                    }
                }
                Caption {
                    Layout.fillWidth: true
                    visible: !!(card.settings.screens && card.settings.screens.length === 0)
                    text: "No screen settings here."
                }
            }

            // ---- Power ----
            ColumnLayout {
                id: powerPart
                visible: card.section === "power"
                Layout.rightMargin: scroll.gutter
                Layout.fillWidth: true
                spacing: 8
                readonly property var lid: card.settings.lid

                Caption {
                    objectName: "powerBattery"
                    Layout.fillWidth: true
                    text: !card.settings.battery ? "…"
                          : card.settings.battery.present
                            ? "Battery " + card.settings.battery.percent + "% · " + card.settings.battery.text
                            : card.settings.battery.text
                }
                ProfileRow {}

                ColumnLayout {
                    objectName: "lidSettings"
                    visible: !!(powerPart.lid && powerPart.lid.available)
                    Layout.fillWidth: true
                    spacing: 6
                    Rule {}
                    Line { Layout.fillWidth: true; text: "Closing the lid" }
                    Repeater {
                        model: [{ id: "plugged", title: "Plugged in" }, { id: "battery", title: "On battery" }]
                        RowLayout {
                            id: lidRow
                            required property var modelData
                            readonly property string what: powerPart.lid ? powerPart.lid[modelData.id] || "" : ""
                            Layout.fillWidth: true
                            spacing: 8
                            Caption { text: lidRow.modelData.title; Layout.preferredWidth: 72 }
                            Choice {
                                name: "lid-" + lidRow.modelData.id
                                visible: lidRow.what !== "other"
                                current: lidRow.what
                                options: [{ id: "awake", title: "Stay awake" }, { id: "sleep", title: "Sleep" }]
                                onChosen: id => card.settings.set("lid-" + lidRow.modelData.id, id)
                            }
                            Caption {
                                visible: lidRow.what === "other"
                                Layout.fillWidth: true
                                text: "Set by a file of yours in /etc/systemd/logind.conf.d."
                            }
                            Item { Layout.fillWidth: true }
                        }
                    }
                    Caption {
                        Layout.fillWidth: true
                        visible: !!(powerPart.lid && powerPart.lid.battery === "awake")
                        text: "A closed laptop that stays awake on battery can get warm in a bag."
                    }
                }

                ColumnLayout {
                    visible: !!(card.settings.battery && card.settings.battery.present && card.settings.idle)
                    Layout.fillWidth: true
                    spacing: 6
                    Rule {}
                    Line { Layout.fillWidth: true; text: "Sleep when nobody is there, on battery" }
                    Choice {
                        name: "idle"
                        current: card.settings.idle ? card.settings.idle.minutes : -1
                        options: (card.settings.idle && card.settings.idle.choices || []).map(
                            m => ({ id: m, title: m === 0 ? "Never" : m === 60 ? "1 hour" : m + " min" }))
                        onChosen: id => card.settings.set("idle-sleep", id)
                    }
                }
                Rule {}
                PowerButtons {}
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Choice {
                objectName: "settingsSections"
                name: "section"
                current: card.section
                options: [{ id: "quick", title: "Quick" }, { id: "wifi", title: "Wi-Fi" }, { id: "sound", title: "Sound" },
                          { id: "display", title: "Display" }, { id: "power", title: "Power" }]
                onChosen: id => card.settings.go(id)
            }
            Item { Layout.fillWidth: true }
            Item {
                objectName: "settingsClose"
                property bool copySkip: true
                implicitWidth: 24
                implicitHeight: 24
                Text {
                    anchors.centerIn: parent
                    font.family: Kit.Theme.fontFamily
                    text: "×"
                    color: closeHover.hovered ? Kit.Theme.fg : Kit.Theme.muted
                    font.pixelSize: 15
                    textFormat: Text.PlainText
                }
                HoverHandler { id: closeHover; cursorShape: Qt.PointingHandCursor }
                TapHandler { gesturePolicy: TapHandler.ReleaseWithinBounds; onTapped: card.closed() }
            }
        }
    }
}
