"""Right-click and copy: what a spot offers (share/qml/Bombadil/Pointed.qml), the bar's menu (shell/PointerMenu.qml),
the same in the kit's apps (AppWindow) and the wiring that brings a right-click to them. The clipboard after a
window closes is wl-clip-persist's, and the terminal's copy is foot's: their settings are checked here as text.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from test_appkit_kit import run  # (the same child process, kit on the import path)

ROOT = Path(__file__).resolve().parents[1]
SHELL = ROOT / "shell"


def code(path):
    """The file without its // comments (a // inside a string, as in "file://", stays)."""
    return re.sub(r"(^|\s)//[^\n]*", "", path.read_text())


# -- Pointed: what is at a spot --

ROWS = """
    function at(x, y, fields) {
        return JSON.stringify(Pointed.rows(this, x, y, fields).map(r => [r.label, r.edit ? r.edit : r.text, !!r.secret]))
    }
"""

def rows_at(home, items, points):
    """The menu at each (x, y) of an Item holding `items`, as [(label, text or edit, secret)] lists."""
    qml = "import QtQuick.Controls\nItem { width: 600; height: 400" + ROWS + items + "\n}"
    out = run(home, qml, f"""
for name, (x, y, fields) in {points!r}.items():
    out[name] = json.loads(root.at(x, y, fields))
""")
    return {k: [tuple(r) for r in v] for k, v in out.items()}


def test_words_under_the_pointer_are_copied_without_selecting_them(home):
    out = rows_at(home, """
    Text { x: 10; y: 10; text: "plain words" }
    Text { x: 10; y: 40; text: "seen"; visible: false }
    Text { x: 10; y: 70; text: "faded"; opacity: 0 }
    Text { x: 10; y: 100; text: "\\u00d7" }
    Text { x: 10; y: 130; textFormat: Text.StyledText; text: "<b>bold</b> &amp; <i>soft</i>" }
    Text { x: 10; y: 160; textFormat: Text.MarkdownText; text: "**kept** as written" }
    Text { x: 10; y: 190; text: "cut…"; property string copyText: "cut short, but all of it" }
    """, {"plain": (15, 15, True), "hidden": (15, 45, True), "faded": (15, 75, True), "mark": (15, 105, True),
          "styled": (15, 135, True), "markdown": (15, 165, True), "copyText": (15, 195, True), "nothing": (500, 300, True)})
    assert out["plain"] == [("Copy", "plain words", False)]
    assert out["hidden"] == out["faded"] == out["mark"] == out["nothing"] == []
    assert out["styled"] == [("Copy", "bold & soft", False)]
    assert out["markdown"] == [("Copy", "**kept** as written", False)]
    assert out["copyText"] == [("Copy", "cut short, but all of it", False)]


def test_the_item_on_top_is_the_one_read(home):
    out = rows_at(home, """
    Text { x: 10; y: 10; text: "underneath" }
    Text { x: 10; y: 10; z: 1; text: "on top" }
    Text { x: 10; y: 40; z: 1; text: "higher" }
    Text { x: 10; y: 40; text: "drawn later, but lower" }
    """, {"a": (15, 15, True), "b": (15, 45, True)})
    assert out["a"] == [("Copy", "on top", False)]
    assert out["b"] == [("Copy", "higher", False)]


def test_an_items_own_rows_stand_beside_the_words_and_a_group_takes_the_rows_in_reading_order(home):
    out = rows_at(home, """
    Item {
        x: 0; y: 0; width: 600; height: 200
        property var copyActions: [{ label: "Copy answer", text: "the whole answer" }]
        property string copyGroup: "Copy card"
        Text { x: 10; y: 10; text: "title" }
        Text { x: 200; y: 40; text: "right" }
        Text { x: 10; y: 40; text: "left" }
        Text { x: 10; y: 70; text: "the whole answer" }
        AbstractButton { x: 10; y: 100; width: 100; height: 20; Text { text: "Send" } }
        Rectangle { x: 10; y: 130; width: 100; height: 20; property bool copySkip: true; Text { text: "Stop" } }
        Text { x: 10; y: 160; text: "hidden value"; property bool secretText: true }
    }
    """, {"word": (15, 15, True), "same": (15, 75, True), "button": (15, 105, True), "skip": (15, 135, True),
          "secret": (15, 165, True)})
    group = "title\nleft\tright\nthe whole answer"
    assert out["word"] == [("Copy this", "title", False), ("Copy answer", "the whole answer", False),
                           ("Copy card", group, False)]
    assert out["same"] == [("Copy answer", "the whole answer", False), ("Copy card", group, False)]
    assert out["button"] == [("Copy answer", "the whole answer", False), ("Copy card", group, False)]
    assert out["skip"] == []
    assert out["secret"][0] == ("Copy this", "hidden value", True)
    assert out["secret"][-1] == ("Copy card", group, False), "the secret is not in what the group copies"


def test_a_field_offers_its_edit_rows_and_never_reads_a_password(home):
    out = rows_at(home, """
    TextInput { x: 10; y: 10; width: 200; text: "typed words" }
    TextInput { x: 10; y: 40; width: 200; text: "hunter2"; echoMode: TextInput.Password }
    TextInput { x: 10; y: 70; width: 200; id: picked; text: "some selected"; Component.onCompleted: select(5, 13) }
    TextInput { x: 10; y: 100; width: 200 }
    TextEdit { x: 10; y: 130; width: 200; readOnly: true; text: "read only"; Component.onCompleted: select(0, 4) }
    TextField { x: 10; y: 170; width: 200; text: "one of Qt's" }
    TextInput { x: 10; y: 200; width: 200; text: "a token"; property bool secretText: true }
    """, {"secret": (15, 205, True), "plain": (15, 15, True), "password": (15, 45, True), "selected": (15, 75, True), "empty": (15, 105, True),
          "readOnly": (15, 135, True), "bare": (15, 15, False), "qt": (15, 185, False),
          "ownReadOnly": (15, 135, False)})
    assert out["plain"] == [("Paste", "paste", False), ("Copy all", "copy", False), ("Select all", "selectAll", False)]
    assert out["password"] == [("Paste", "paste", False), ("Select all", "selectAll", False)]
    assert out["selected"] == [("Cut", "cut", False), ("Copy", "copy", False), ("Paste", "paste", False),
                               ("Select all", "selectAll", False)]
    assert out["empty"] == [("Paste", "paste", False)]
    assert out["readOnly"] == [("Copy", "read", False)]
    assert out["bare"] == out["plain"], "a bare field has no menu of its own"
    assert out["qt"] == [], "one of Qt's controls has its own, and keeps it"
    assert out["ownReadOnly"] == [("Copy", "read", False)]
    assert out["secret"][1] == ("Copy all", "copy", True), "a secret field is marked as one too"


# -- the bar's menu (shell/PointerMenu.qml) --

MENU = f"""import QtQuick.Window
import "{(ROOT / "shell").as_uri()}" as Shell
Window {{
    id: win
    visible: true; width: 800; height: 300
    property var log: []
    QtObject {{ id: copierStub; function copy(text, secret) {{ win.log = win.log.concat([["copy", text, secret]]) }} }}
    TextInput {{ objectName: "field"; x: 10; y: 10; width: 200 }}
    Shell.PointerMenu {{
        objectName: "menu"
        copier: copierStub
        onClosed: how => win.log = win.log.concat([["closed", how]])
        onPicked: row => win.log = win.log.concat([["picked", row.action]])
        onMoved: (x, y) => win.log = win.log.concat([["moved", x, y]])
    }}
}}
"""
MENU_BODY = """
from PySide6.QtCore import Q_ARG, QMetaObject
QTest.qWaitForWindowExposed(root)
spin(200)
menu = root.findChild(object, "menu")
def log():
    return js(root.property("log"))
def show(rows, left, bottom):
    QMetaObject.invokeMethod(menu, "show", Q_ARG("QVariant", rows), Q_ARG("QVariant", left), Q_ARG("QVariant", bottom))
    spin(50)
def box():
    return menu.findChild(object, "pointerMenu")
def drawn(item, name):    # (a Repeater's rows are no QObject children: the drawn items are walked)
    if item.objectName() == name:
        return item
    for child in item.childItems():
        found = drawn(child, name)
        if found is not None:
            return found
    return None
def key(k):
    QTest.keyClick(root, k); spin(30)
"""


def menu_run(home, body):
    return run(home, MENU, MENU_BODY + body)


ROWS_JS = [{"label": "Copy", "text": "one two"}, {"label": "Copy answer", "text": "all of the answer"}]


def test_the_menu_opens_below_where_there_is_room_and_above_where_there_is_not(home):
    out = menu_run(home, f"""
show({ROWS_JS!r}, 100, 250)          # plenty of room below
out["below"] = [box().x(), box().y(), box().width(), box().height(), menu.property("reach")]
show({ROWS_JS!r}, 780, 10)           # at the foot and near the right edge
out["above"] = [box().x(), box().y(), box().width(), box().height(), menu.property("reach")]
""")
    x, y, w, h, reach = out["below"]
    assert (x, y) == (102, 300 - 250 + 2) and h == 2 * 32 + 8 and reach == 250 + 10 - 2
    x, y, w, h, reach = out["above"]
    assert x == 780 - w - 2, "it flips to the left of the pointer"
    assert y + h == 300 - 12 and reach == 12 + h + 10, "it stands on top of the point"


def test_the_keys_work_it_and_a_copy_says_so_before_it_goes(home):
    out = menu_run(home, f"""
show({ROWS_JS!r}, 100, 250)
key(Qt.Key.Key_Down); key(Qt.Key.Key_Down); key(Qt.Key.Key_Down)   # past the end: round to the first
out["current"] = menu.property("current")
key(Qt.Key.Key_Return)
out["copied"] = [menu.property("open"), drawn(menu, "menuLabel").property("text"), log()]
spin(700)
out["after"] = [menu.property("open"), log()]
show({ROWS_JS!r}, 100, 250)
key(Qt.Key.Key_Escape)
out["esc"] = [menu.property("open"), log()[-1]]
""")
    assert out["current"] == 0
    assert out["copied"] == [True, "Copied", [["copy", "one two", False]]]
    assert out["after"] == [False, [["copy", "one two", False], ["closed", "copy"]]]
    assert out["esc"] == [False, ["closed", ""]]


def test_a_press_beside_it_puts_it_away_and_a_right_click_asks_for_another(home):
    out = menu_run(home, f"""
show({ROWS_JS!r}, 100, 250)
QTest.mouseClick(root, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, QPoint(700, 280)); spin(30)
out["moved"] = log()[-1]
QTest.mouseClick(root, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(700, 280)); spin(30)
out["left"] = [menu.property("open"), log()[-1]]
""")
    assert out["moved"] == ["moved", 700, 280]
    assert out["left"] == [False, ["closed", ""]]


def test_an_action_is_handed_on_and_paste_goes_to_its_field(home):
    out = menu_run(home, """
from PySide6.QtGui import QGuiApplication
QGuiApplication.clipboard().setText("from elsewhere")
show([{"label": "Browser", "action": "browser", "text": ""}], 100, 250)
key(Qt.Key.Key_Down); key(Qt.Key.Key_Return)
out["action"] = [menu.property("open"), log()]
field = root.findChild(object, "field")
show([{"label": "Paste", "edit": "paste", "target": field, "text": ""}], 100, 250)
key(Qt.Key.Key_Down); key(Qt.Key.Key_Return)
out["paste"] = [field.property("text"), field.hasActiveFocus(), log()[-1]]
""")
    assert out["action"] == [False, [["closed", "edit"], ["picked", "browser"]]]
    assert out["paste"] == ["from elsewhere", True, ["closed", "edit"]]


def test_cut_and_paste_work_on_what_is_selected_and_the_field_keeps_the_keys(home):
    out = menu_run(home, """
from PySide6.QtGui import QGuiApplication
clip = QGuiApplication.clipboard()
field = root.findChild(object, "field")
field.setProperty("text", "hello cruel world"); field.forceActiveFocus()
QMetaObject.invokeMethod(field, "select", Q_ARG("int", 6), Q_ARG("int", 11))
spin(50)
def rows(*edits):
    return [{"label": e, "edit": e, "target": field, "text": field.property("selectedText")} for e in edits]
show(rows("cut"), 100, 250)
out["kept"] = field.property("selectedText")
key(Qt.Key.Key_Down); key(Qt.Key.Key_Return)
spin(700)
out["cut"] = [field.property("text"), field.hasActiveFocus(), menu.property("open")]
key(Qt.Key.Key_X)
out["typing"] = field.property("text")
field.setProperty("text", "hello cruel world")
QMetaObject.invokeMethod(field, "select", Q_ARG("int", 6), Q_ARG("int", 11))
clip.setText("PASTED")
show(rows("paste"), 100, 250)
key(Qt.Key.Key_Down); key(Qt.Key.Key_Return)
out["paste"] = field.property("text")
""")
    assert out["kept"] == "cruel", "asking for the menu does not drop what is selected"
    assert out["cut"] == ["hello  world", True, False]
    assert out["typing"] == "hello x world", "the typing goes on in the field, not into the menu"
    assert out["paste"] == "hello PASTED world"


def test_a_row_for_a_field_that_has_gone_only_closes_the_menu(home):
    out = menu_run(home, """
from PySide6.QtQml import QQmlComponent as C
part = C(qml)
part.setData(b"import QtQuick\\nTextInput { text: 'gone' }", QUrl())
field = part.create()
field.setParentItem(root.contentItem())
show([{"label": "Paste", "edit": "paste", "target": field, "text": ""}], 100, 250)
field.setParentItem(None); field.deleteLater(); spin(100)
key(Qt.Key.Key_Down); key(Qt.Key.Key_Return)
out["after"] = [menu.property("open"), log()[-1]]
""")
    assert out["after"] == [False, ["closed", ""]]


def test_a_card_whose_box_the_menu_is_about_stays_up(home):
    out = run(home, f"""import "{SHELL.as_uri()}" as Shell
Item {{
    Shell.PillState {{ objectName: "pill" }}
}}""", """
from PySide6.QtCore import Q_ARG, QMetaObject
pill = root.findChild(object, "pill")
def take(card):
    QMetaObject.invokeMethod(pill, "_takeCard", Q_ARG("QVariant", card), Q_ARG("QVariant", False),
                             Q_ARG("QVariant", False)); spin(50)
def up():
    card = js(pill.property("card"))
    return card and card["id"]
take({"type": "message", "id": "message:one", "reply": None})
out["first"] = up()
pill.setProperty("menuOnCard", True)
take({"type": "diagram", "id": "picture", "spec": {}})
out["held"] = up()
pill.setProperty("menuOnCard", False); spin(100)
out["after"] = up()
""")
    assert out == {"first": "message:one", "held": "message:one", "after": "picture"}


# -- the kit's apps --

APP = """import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
Window {
    visible: true; width: 500; height: 640
    property var log: []
    AppWindow {
        anchors.fill: parent; title: "T"
        Body { objectName: "body"; text: "Hello copy world" }
        DataTable {
            objectName: "table"; Layout.fillWidth: true; Layout.preferredHeight: 140
            columns: [{key: "name", title: "Name"}, {key: "pid", title: "PID"}]
            rows: [{name: "alpha", pid: 11}, {name: "beta", pid: 22}]
        }
        ListRow { objectName: "row"; Layout.fillWidth: true; title: "A list row"; subtitle: "with a subtitle" }
        ListRow {
            objectName: "own"; Layout.fillWidth: true; title: "Has a menu"
            onContextRequested: theirs.popup()
            Menu { id: theirs; objectName: "theirs"; MenuItem { text: "Theirs" } }
        }
        DetailGrid {
            objectName: "grid"
            rows: [{label: "User", value: "alex"}, {label: "Password", value: "hunter2", secret: true}]
        }
        TextField { objectName: "field"; text: "typed" }
        Button { objectName: "button"; text: "Press me"; onClicked: log = log.concat(["pressed"]) }
    }
}
"""
APP_BODY = """
from PySide6.QtCore import Q_ARG, QMetaObject
from PySide6.QtGui import QGuiApplication
clip = QGuiApplication.clipboard()
QTest.qWaitForWindowExposed(root)
spin(300)
def at(name, dx=30, dy=None):
    it = root.findChild(object, name)
    p = it.mapToItem(root.contentItem(), QPointF(dx, it.height() / 2 if dy is None else dy))
    return int(p.x()), int(p.y())
def menu():
    return root.findChild(object, "copyMenu")
def shown():
    m = menu()
    rows = js(m.property("rows")) if m.property("visible") else []
    return [[r["label"], r.get("text", ""), r.get("secret", False)] for r in rows]
def rclick(x, y):
    QTest.mouseClick(root, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, QPoint(x, y)); spin(250)
def close():
    for m in (menu(), root.findChild(object, "theirs")):
        if m:
            m.close()
    spin(300)
    menu().setProperty("rows", [])
"""


def test_a_right_click_in_an_app_offers_to_copy_what_is_there(home):
    out = run(home, APP, APP_BODY + """
for name in ("body", "row", "field", "button"):
    rclick(*at(name)); out[name] = shown(); close()
rclick(*at("table", 30, 52)); out["table"] = shown(); close()
rclick(*at("grid", 120, 8)); out["user"] = shown(); close()
rclick(*at("grid", 120, 40)); out["password"] = shown(); close()
rclick(480, 620); out["empty"] = shown(); close()
rclick(*at("own")); out["own"] = [shown(), root.findChild(object, "theirs").property("visible")]; close()
rclick(*at("body"))
QTest.keyClick(root, Qt.Key.Key_Down); spin(50); QTest.keyClick(root, Qt.Key.Key_Return); spin(300)
out["clip"] = clip.text()
x, y = at("button")
click(x, y); spin(50)
out["log"] = js(root.property("log"))
""")
    assert out["body"] == [["Copy", "Hello copy world", False]]
    assert out["row"] == [["Copy", "A list row", False], ["Copy row", "A list row\nwith a subtitle", False]]
    assert out["table"] == [["Copy", "alpha", False], ["Copy row", "alpha\t11", False]]
    assert out["user"] == [["Copy", "alex", False], ["Copy all", "User\talex\nPassword", False]]
    assert out["password"][0] == ["Copy", "hunter2", True]
    assert out["field"] == out["button"] == out["empty"] == [], "a field has its own menu; a button has nothing to copy"
    assert out["own"] == [[], True], "an app that shows a menu of its own for a row keeps the click"
    assert out["clip"] == "Hello copy world"
    assert out["log"] == ["pressed"], "a left click goes to the control as before"


def test_a_long_press_on_a_touchscreen_opens_the_same_menu(home):
    out = run(home, APP, APP_BODY + """
dev = QTest.createTouchDevice()
x, y = at("body")
seq = QTest.touchEvent(root, dev); seq.press(0, QPoint(x, y), root); seq.commit(); spin(1100)
out["held"] = shown()
seq = QTest.touchEvent(root, dev); seq.release(0, QPoint(x, y), root); seq.commit(); spin(100)
""")
    assert out["held"] == [["Copy", "Hello copy world", False]]


EDITS = """import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
Window {
    visible: true; width: 500; height: 640
    property var log: []
    AppWindow {
        anchors.fill: parent; title: "T"
        TextField { objectName: "field"; text: "typed" }
        SpinBox { objectName: "spin"; editable: true; value: 5 }
        TextEdit {
            objectName: "bare"; Layout.fillWidth: true; text: "bare words"
            color: Theme.fg; font.family: Theme.fontFamily
        }
        Body {
            objectName: "mine"; text: "Has a menu of its own"
            MouseArea { anchors.fill: parent; acceptedButtons: Qt.RightButton; onClicked: own.popup() }
            Menu { id: own; objectName: "ownMenu"; MenuItem { text: "Theirs" } }
        }
        Body {
            objectName: "attached"; text: "Has one through ContextMenu"
            ContextMenu.menu: Menu { objectName: "attachedMenu"; MenuItem { text: "Theirs" } }
        }
        ListRow { objectName: "row"; Layout.fillWidth: true; title: "A list row"; onClicked: log = log.concat(["row"]) }
        Body {
            objectName: "tipped"; text: "Words with a tooltip"
            ToolTip.visible: hover.hovered; ToolTip.text: "tip"; ToolTip.delay: 0
            HoverHandler { id: hover }
        }
        Item {
            objectName: "covered"; Layout.fillWidth: true; Layout.preferredHeight: 30
            Body { anchors.fill: parent; text: "Under a cover" }
            Rectangle { anchors.fill: parent; color: Theme.panel }
        }
    }
}
"""
EDITS_BODY = APP_BODY + """
def popups():
    over = [c for c in root.contentItem().childItems() if c.metaObject().className() == "QQuickOverlay"]
    ups = [c.parent() for o in over for c in o.childItems() if c.isVisible()]
    return sorted(u.objectName() or u.metaObject().className().split("_")[0] for u in ups)
def shut():
    QTest.keyClick(root, Qt.Key.Key_Escape); spin(300)
    QTest.keyClick(root, Qt.Key.Key_Escape); spin(300)
"""


def test_a_fields_own_menu_and_an_apps_own_menu_are_left_to_open(home):
    out = run(home, EDITS, EDITS_BODY + """
rclick(*at("field")); out["field"] = popups(); shut()
rclick(*at("spin", root.findChild(object, "spin").width() / 2)); out["spin"] = popups(); shut()
rclick(*at("mine")); out["theirs"] = popups(); shut()
rclick(*at("attached")); out["attached"] = popups(); shut()
rclick(*at("covered")); out["covered"] = popups(); shut()
""")
    assert len(out["field"]) == 1 and "copyMenu" not in out["field"], "Qt's own Cut, Copy and Paste"
    assert len(out["spin"]) == 1 and "copyMenu" not in out["spin"]
    assert out["theirs"] == ["ownMenu"]
    assert out["attached"] == ["attachedMenu"]
    assert out["covered"] == [], "what cannot be seen is not offered"


def test_a_bare_field_gets_cut_copy_and_paste_from_the_kit(home):
    out = run(home, EDITS, EDITS_BODY + """
def pick(label):
    rclick(*at("bare"))
    rows = [r[0] for r in shown()]
    for _ in range(rows.index(label) + 1):
        QTest.keyClick(root, Qt.Key.Key_Down); spin(30)
    QTest.keyClick(root, Qt.Key.Key_Return); spin(400)
    return rows
bare = root.findChild(object, "bare")
out["rows"] = pick("Select all")
out["selected"] = bare.property("selectedText")
bare.deselect()
pick("Copy all"); out["clip"] = clip.text()
clip.setText("pasted ")
bare.setProperty("cursorPosition", 0)
pick("Paste"); out["text"] = bare.property("text")
""")
    assert out["rows"] == ["Paste", "Copy all", "Select all"]
    assert out["selected"] == "bare words"
    assert out["clip"] == "bare words"
    assert out["text"].count("pasted ") == 1 and "bare words" in out["text"].replace("pasted ", "")


def test_a_fingers_tap_is_not_a_right_click_and_a_tooltip_does_not_stand_in_the_way(home):
    out = run(home, EDITS, EDITS_BODY + """
dev = QTest.createTouchDevice()
x, y = at("row")
seq = QTest.touchEvent(root, dev); seq.press(0, QPoint(x, y), root); seq.commit(); spin(80)
seq = QTest.touchEvent(root, dev); seq.release(0, QPoint(x, y), root); seq.commit(); spin(300)
out["tap"] = [popups(), js(root.property("log"))]
x, y = at("tipped")
move(x, y); spin(300)
rclick(x, y); out["tipped"] = shown(); close()
""")
    assert out["tap"] == [[], ["row"]]
    assert out["tipped"] == [["Copy", "Words with a tooltip", False]]


def test_ctrl_c_copies_the_selected_row(home):
    out = run(home, APP, APP_BODY + """
x, y = at("table", 30, 52)
click(x, y); spin(100)
QTest.keyClick(root, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier); spin(100)
out["clip"] = clip.text()
""")
    assert out["clip"] == "alpha\t11"


POPUPS = """import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
Window {
    visible: true; width: 500; height: 640
    AppWindow {
        anchors.fill: parent; title: "T"
        Body { objectName: "under"; text: "Under the dialog" }
        Dialog {
            id: dlg; objectName: "dlg"; title: "Failed"
            Body { objectName: "said"; text: "Something went wrong: code 42" }
        }
        Popup {
            objectName: "pop"; x: 40; y: 400; width: 260
            Body { objectName: "popped"; text: "In a popup" }
        }
        Drawer {
            objectName: "side"; edge: Qt.RightEdge; width: 300; height: parent ? parent.height : 0
            ScrollPane { anchors.fill: parent; Body { objectName: "aside"; text: "In a drawer" } }
        }
    }
}
"""


def test_words_in_a_dialog_or_a_popup_can_be_copied_too(home):
    out = run(home, POPUPS, APP_BODY + """
dlg, pop = root.findChild(object, "dlg"), root.findChild(object, "pop")
QMetaObject.invokeMethod(dlg, "open"); spin(400)
rclick(*at("said")); out["dialog"] = shown()
QTest.keyClick(root, Qt.Key.Key_Down); spin(30); QTest.keyClick(root, Qt.Key.Key_Return); spin(400)
out["copied"] = [clip.text(), dlg.property("visible"), menu().property("visible")]
QMetaObject.invokeMethod(dlg, "close"); spin(400)
QMetaObject.invokeMethod(pop, "open"); spin(400)
dev = QTest.createTouchDevice()
x, y = at("popped")
seq = QTest.touchEvent(root, dev); seq.press(0, QPoint(x, y), root); seq.commit(); spin(1100)
out["popup"] = shown()
seq = QTest.touchEvent(root, dev); seq.release(0, QPoint(x, y), root); seq.commit(); spin(100)
close()
QMetaObject.invokeMethod(pop, "close"); spin(400)
side = root.findChild(object, "side")
QMetaObject.invokeMethod(side, "open"); spin(600)
rclick(*at("aside")); out["drawer"] = shown(); close()
x, y = at("aside")
seq = QTest.touchEvent(root, dev); seq.press(0, QPoint(x, y), root); seq.commit(); spin(1100)
out["drawer held"] = shown()
seq = QTest.touchEvent(root, dev); seq.release(0, QPoint(x, y), root); seq.commit(); spin(100)
""")
    assert out["drawer"] == out["drawer held"] == [["Copy", "In a drawer", False]]
    assert out["dialog"] == [["Copy", "Something went wrong: code 42", False]]
    assert out["copied"] == ["Something went wrong: code 42", True, False], "copying leaves the dialog up"
    assert out["popup"] == [["Copy", "In a popup", False]]

LISTS = """import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
Window {
    visible: true; width: 500; height: 700
    property var log: []
    AppWindow {
        anchors.fill: parent; title: "T"
        DataTable {
            objectName: "table"; Layout.fillWidth: true; Layout.preferredHeight: 120
            columns: [{key: "name", title: "Name"}, {key: "pid", title: "PID"}]
            rows: [{name: "alpha", pid: 11}, {name: "beta", pid: 22}]
            onActivated: log = log.concat(["table"])
        }
        ItemList {
            objectName: "list"; Layout.fillWidth: true; Layout.preferredHeight: 50; model: ["listed one"]
            onActivated: log = log.concat(["list"])
        }
        ScrollPane {
            objectName: "pane"; Layout.fillWidth: true; Layout.preferredHeight: 40
            Body { text: "in a scroll pane" }
        }
        Button { objectName: "button"; text: "Press me"; onClicked: log = log.concat(["button"]) }
        ItemDelegate { objectName: "delegate"; text: "A delegate"; onClicked: log = log.concat(["delegate"]) }
        Body {
            objectName: "clickable"; text: "A clickable line"
            MouseArea { anchors.fill: parent; onClicked: log = log.concat(["clickable"]) }
        }
        Body {
            objectName: "own"; text: "Its own long press"
            Menu { id: theirs; objectName: "theirs"; MenuItem { text: "Theirs" } }
            MouseArea { anchors.fill: parent; onPressAndHold: theirs.popup() }
        }
    }
}
"""


def test_a_long_press_works_in_lists_and_scroll_panes_and_is_never_also_a_click(home):
    out = run(home, LISTS, APP_BODY + """
dev = QTest.createTouchDevice()
theirs = root.findChild(object, "theirs")
for name, dx, dy in (("table", 30, 52), ("list", 30, 20), ("pane", 30, 10), ("button", 30, None),
                     ("delegate", 30, None), ("clickable", 30, None), ("own", 30, None)):
    before = len(js(root.property("log")))
    x, y = at(name, dx, dy)
    seq = QTest.touchEvent(root, dev); seq.press(0, QPoint(x, y), root); seq.commit(); spin(1100)
    held = [r[1] for r in shown()]
    seq = QTest.touchEvent(root, dev); seq.release(0, QPoint(x, y), root); seq.commit(); spin(300)
    out[name] = [held, js(root.property("log"))[before:], theirs.property("visible")]
    close()
""")
    # A row of a list or a table, and words in a scroll pane, are offered; nothing is activated by it.
    assert out["table"] == [["alpha", "alpha\t11"], [], False]
    assert out["list"] == [["listed one"], [], False]
    assert out["pane"] == [["in a scroll pane"], [], False]
    # What a tap would press keeps the finger: one click, no menu over it.
    for name in ("button", "delegate", "clickable"):
        assert out[name] == [[], [name], False], name
    assert out["own"] == [[], [], True], "an app's own long press is its own"


def test_a_press_beside_an_apps_menu_only_puts_it_away(home):
    out = run(home, EDITS, EDITS_BODY + """
rclick(*at("bare"))
out["up"] = menu().property("visible")
x, y = at("row", 400)
click(x, y); spin(300)
out["after"] = [menu().property("visible"), js(root.property("log"))]
click(x, y); spin(100)
out["again"] = js(root.property("log"))
""")
    assert out["up"] is True
    assert out["after"] == [False, []], "the row under the press is not clicked"
    assert out["again"] == ["row"]


BRAIN = """
import json, os, sys
from pathlib import Path
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from bombadil.appkit import context, engine, runtime
from bombadil.appkit.native.files import from_js as js
from mail_app_lab import scratch_env, spin, wait_until
from test_brain_app import FakeBrain, answers

home = Path(os.environ["HOME"])
scratch_env(home, os.environ.__setitem__)
os.environ["BOMBADIL_BRAIN_SOCKET"] = str(home / "brain.sock")
fake = FakeBrain(home / "brain.sock", answers(None))
ctx = context.for_app("brain")
qt = engine.make_app(ctx)
host = runtime.Host(ctx)
assert host.start(), host.collector.summary()
win = host.current_window()
QTest.qWaitForWindowExposed(win)
spin(300)

def walk(item):
    yield item
    for child in item.childItems():
        yield from walk(child)

def find(test):
    return next((i for i in walk(win.contentItem()) if i.isVisible() and test(i)), None)

def result():
    return find(lambda i: i.property("copyGroup") == "Copy row")

def menu():
    return host.root.findChild(object, "copyMenu")

def on_title(item):
    p = item.mapToScene(QPointF(60, item.height() / 2))
    return QPoint(int(p.x()), int(p.y()))

def rclick(at):
    QTest.mouseClick(win, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, at); spin(300)

field = find(lambda i: i.property("focusOnOpen") is True)
field.forceActiveFocus()
field.setProperty("text", "py")
wait_until(lambda: result() is not None, what="the results")
spin(300)
out = {}
rclick(on_title(result()))
out["menu"] = [menu().property("visible"), [r["label"] for r in js(menu().property("rows"))], result() is not None]
QTest.keyClick(win, Qt.Key.Key_Down); spin(30); QTest.keyClick(win, Qt.Key.Key_Return); spin(500)
out["after"] = [QGuiApplication.clipboard().text(), menu().property("visible"), result() is not None]
# the list goes when the field lets go of the keyboard, and a right-click elsewhere does not bring it back
field.setProperty("focus", False); spin(300)
out["gone"] = result() is None
rclick(QPoint(win.width() - 20, win.height() - 20))
out["stays gone"] = result() is None
print("RESULT " + json.dumps(out))
"""


def test_a_search_result_in_the_brain_can_be_copied_with_the_list_still_up(home):
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
           "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), str(ROOT / "tests")])}
    r = subprocess.run([sys.executable, "-c", BRAIN], capture_output=True, text=True, env=env, timeout=60,
                       check=False)
    lines = [line for line in r.stdout.splitlines() if line.startswith("RESULT ")]
    assert lines, f"child failed (exit {r.returncode}):\n{r.stdout}\n{r.stderr}"
    out = json.loads(lines[-1].removeprefix("RESULT "))
    assert out["menu"] == [True, ["Copy"], True], "the list does not go when the menu takes the keyboard"
    assert out["after"] == ["a.py", False, True]
    assert out["gone"] is True and out["stays gone"] is True


# -- the wiring --

def test_the_bar_takes_the_right_click_anywhere_it_takes_presses(home):
    text = code(SHELL / "shell.qml")
    mask = text[text.index("mask: Region {"):]
    assert "Region { item: pointerMenu.visible ? pointerMenu : null }" in mask[:mask.index("}\n\n") + 2 or None]
    assert re.search(r"wanted: Math\.max\([^)]*pointerMenu\.reach\)", text), "the window holds the menu"
    assert "implicitHeight: barHeight.value" in text
    assert re.search(r"z: 90\s+acceptedButtons: Qt\.RightButton", text)
    assert re.search(r"acceptedDevices: PointerDevice\.TouchScreen\s+onLongPressed: win\.menuAt", text)
    assert "pointerMenu.close()" in text, "letting go of the keyboard closes it"
    assert "if (idle.running) idle.restart()     // (a menu just asked for is not left alone)" in (SHELL / "shell.qml").read_text()
    assert "pillState.menuOnCard = !!onCard || inCard(menuFocus)" in text, "a card under the menu stays"
    assert "cardHost.contains(cardHost.mapFromItem(win.contentItem, x, y))" in text, "so do the words on one"
    assert text.count("ContextMenu.menu: null") == 1, "the pill's field does not open Qt's own menu"
    assert "ContextMenu.menu: null" in (SHELL / "PersonaCard.qml").read_text()


def test_the_desk_and_the_desktop_ask_the_bar_for_their_menu():
    rails, wallpaper, bar = code(SHELL / "DeskRails.qml"), code(SHELL / "Wallpaper.qml"), code(SHELL / "shell.qml")
    panel, window = code(SHELL / "ReadingPanel.qml"), code(SHELL / "ReaderWindow.qml")
    for text in (rails, wallpaper, panel):
        assert "acceptedButtons: Qt.RightButton" in text and "acceptedDevices: PointerDevice.TouchScreen" in text
        assert re.search(r"signal menuAsked\(", text)
    assert re.search(r"signal menuAsked\(", window) and "onMenuAsked:" in window
    assert bar.count("root.menuWanted(") == 3, "the rails, the wallpaper and the reading panel all go to the bar"
    for action in ("paste", "browser", "files", "terminal", "screenshot"):
        assert f'action: "{action}"' in bar, action


def test_a_long_press_that_asks_for_the_menu_is_not_a_click():
    # The bar's three click targets that are a MouseArea (the rest are TapHandlers, which drop a long press).
    bar, host = code(SHELL / "shell.qml"), code(SHELL / "CardHost.qml")
    assert bar.count("onPressAndHold: {}") == 2 and host.count("onPressAndHold: {}") == 1


def test_what_must_not_be_copied_says_so():
    assert "property bool copySkip: true" in (SHELL / "RecoveryCard.qml").read_text(), "the key is for paper"
    assert "secretText" in (ROOT / "share" / "qml" / "Bombadil" / "DetailGrid.qml").read_text()
    assert "(Stop is a button, not words to copy)" in (SHELL / "shell.qml").read_text()
    assert "(the words in the picture are made up)" in (SHELL / "TipsCard.qml").read_text()


def test_words_are_put_on_the_clipboard_through_stdin_and_secrets_are_marked():
    text = (SHELL / "Copier.qml").read_text()
    assert '["wl-copy", "--type", "text/plain;charset=utf-8"]' in text and '"--sensitive"' in text
    assert "write(words)" in text and "stdinEnabled = false" in text


def test_the_terminal_copies_what_is_selected_and_pastes_on_a_right_click():
    zellij = (ROOT / "share" / "zellij" / "config.kdl").read_text()
    assert "context_menu_enabled false" in zellij, "its menu could end a session with one stray click"
    ini = (ROOT / "share" / "xdg" / "foot" / "foot.ini").read_text()
    assert "include=/etc/xdg/foot/foot.ini" in ini
    assert "selection-target=both" in ini and "clipboard-paste=BTN_RIGHT" in ini and "select-extend=none" in ini
    lua = (ROOT / "share" / "hypr" / "bombadil.lua").read_text()
    assert 'local own = "/usr/share/bombadil/share/xdg"' in lua and 'hl.env("XDG_CONFIG_DIRS"' in lua


def test_copies_outlast_their_window_and_secrets_do_not():
    unit = (ROOT / "packaging/bombadil/root/usr/lib/systemd/user/bombadil-clipboard.service").read_text()
    assert "wl-clip-persist --clipboard regular" in unit
    assert "--all-mime-type-regex '^(?!x-kde-passwordManagerHint).+'" in unit
    for listing in ("iso/packages.x86_64", "packaging/bombadil/PKGBUILD"):
        assert "wl-clip-persist" in (ROOT / listing).read_text(), listing
    lua = (ROOT / "share" / "hypr" / "bombadil.lua").read_text()
    assert "systemctl --user restart bombadil-clipboard.service" in lua
