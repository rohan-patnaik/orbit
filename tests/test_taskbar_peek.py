"""Run the taskbar card's pointer bindings without a desktop or real windows."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest

SOURCE = (Path(__file__).resolve().parents[1] / "dock/TaskbarPreviews.qml").read_text()


class TaskbarPeekTests(unittest.TestCase):
    def test_preview_is_lazy_noninteractive_and_on_the_originating_screen(self):
        layer = SOURCE.split("LazyLoader {", 1)[1].split("MouseArea {", 1)[0]
        for binding in ("active: card.peeking", "screen: root.popupScreen",
                        "mask: Region {}", "WlrLayershell.keyboardFocus: WlrKeyboardFocus.None",
                        "live: card.peeking && !card.useSnapshot", "card.snapshot.capture.url"):
            self.assertIn(binding, layer)
        self.assertNotIn("focusWindow(", layer)

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "Requires PySide6")
    def test_hover_refresh_close_leave_and_click(self):
        # Keep the real hover, identity and click logic. Replace only the shell
        # surfaces and model with two Qt Quick cards and a focus recorder.
        select = SOURCE[SOURCE.index("function selectWindow"):SOURCE.index("  Column {")]
        hover = SOURCE[SOURCE.index("readonly property string windowKey"):SOURCE.index("LazyLoader {")]
        click = SOURCE[SOURCE.index("MouseArea {"):SOURCE.index("          Row {\n            x: 10")]
        fixture = """import QtQuick
Item {
  id: root
  width: 240; height: 100
  property bool open: true
  property bool containsMouse: outer.hovered
  HoverHandler { id: outer }
  property var popupScreen: ({})
  property var windows: [1, 2]
  property string chosen: ""
  property var taskbar: root
  function safeAddress(a) { return a }
  function previewIdentity(w) { return w.pid }
  function hidePreviews() { open = false }
  function focusWindow(w) { chosen += w.address }
  """ + select + """
  Row {
    spacing: 10
    Repeater {
      model: 2
      Rectangle {
        id: card
        required property int index
        width: 100; height: 80
        property bool hasLive: true
        property bool useSnapshot: false
        property string workspace: "1"
        property var client: ({workspace: {name: workspace}})
        property var window: ({address: String(index), pid: root.windows[index], wayland: hasLive})
        """ + hover + click + """
      }
    }
  }
}"""
        result = subprocess.run(
            [sys.executable, "-c", RUNNER], input=fixture, text=True, capture_output=True,
            env=dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software"),
            timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


RUNNER = """
import sys
from PySide6.QtCore import QPoint, QUrl, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest

app = QGuiApplication([])
engine = QQmlEngine()
component = QQmlComponent(engine)
component.setData(sys.stdin.buffer.read(), QUrl())
root = component.create()
assert root, component.errors()
view = QQuickWindow()
view.resize(260, 110)
root.setParentItem(view.contentItem())
view.show()
assert QTest.qWaitForWindowExposed(view)
cards = root.childItems()[0].childItems()[:2]

def check(expected):
    app.processEvents()
    actual = [i for i, item in enumerate(cards) if item.property('peeking')]
    assert actual == expected, (actual, expected)
    assert root.property('chosen') == ''

def move(x, expected):
    QTest.mouseMove(view, QPoint(x, 40))
    check(expected)

move(250, [])
move(30, [0])
root.setProperty('windows', [1, 2])
check([0])
move(140, [1])
root.setProperty('windows', [1, 3])
check([])  # A different window has inherited the hovered delegate.
move(105, [])
move(30, [0])
cards[0].setProperty('hasLive', False)
check([])
cards[0].setProperty('useSnapshot', True)
check([0])
cards[0].setProperty('workspace', 'codex-background')
check([])
move(140, [1])
move(250, [])
cards[0].setProperty('workspace', '1')
root.setProperty('windows', [1])
move(30, [])
root.setProperty('windows', [1, 2])
move(140, [1])
QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(140, 40))
assert root.property('chosen') == '1'
assert not root.property('open')
assert not any(item.property('peeking') for item in cards)
"""


if __name__ == "__main__":
    unittest.main()
