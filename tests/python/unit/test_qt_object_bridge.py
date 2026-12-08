"""Public binding ownership contracts without Qt or a native WebView."""

import gc
import unittest
import weakref

from auroraview.core.mixins.api import WebViewApiMixin
from auroraview.integration.qt.bridge import QtObjectBridge, QtProperty


class View(WebViewApiMixin):
    def __init__(self):
        self._init_api_registry()
        self.events = []

    def _api_registration_core(self):
        return None

    def emit(self, event, payload):
        self.events.append((event, payload))


class ReadOnlyObject:
    def property(self, name):
        return 10

    def setProperty(self, name, value):
        return False


class QtObjectBridgeTests(unittest.TestCase):
    def test_rejected_qt_write_does_not_report_success(self):
        bridge = QtObjectBridge()
        bridge.bind("value", ReadOnlyObject(), properties=("level",), signals=())
        with self.assertRaisesRegex(ValueError, "Qt rejected"):
            bridge.set_property("value", "level", 99)
        self.assertEqual(bridge.get_property("value", "level"), 10)

    def test_explicit_property_binding_distinguishes_read_and_write(self):
        state = {"value": 10}
        bridge = QtObjectBridge()
        bridge.bind(
            "value",
            object(),
            properties=(),
            signals=(),
            property_bindings=(QtProperty("level", lambda: state["value"]),),
        )
        self.assertEqual(bridge.get_property("value", "level"), 10)
        with self.assertRaises(PermissionError):
            bridge.set_property("value", "level", 99)

    def test_namespace_is_exclusive_and_disposal_releases_references(self):
        view = View()
        first = QtObjectBridge(view)
        with self.assertRaisesRegex(ValueError, "already bound"):
            QtObjectBridge(view)
        reference = weakref.ref(first)
        first.dispose()
        self.assertFalse(view.is_method_bound("qt.list_objects"))
        del first
        gc.collect()
        self.assertIsNone(reference())
        replacement = QtObjectBridge(view)
        replacement.dispose()

    def test_dispose_does_not_remove_a_new_binding(self):
        view = View()
        bridge = QtObjectBridge(view)

        def replacement():
            return "new"

        view.bind_call("qt.list_objects", replacement)
        bridge.dispose()
        self.assertIs(view._bound_functions["qt.list_objects"], replacement)


if __name__ == "__main__":
    unittest.main()
