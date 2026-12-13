"""Tests for Windows platform backend implementation.

This module tests the WindowsPlatformBackend class using mocks
to avoid actual Win32 API calls.

Note: These tests require qtpy to be installed because the parent
qt package imports it during package initialization.
"""

import ctypes
import sys
from unittest.mock import MagicMock, patch

import pytest

# Skip entire module if qtpy is not available
pytest.importorskip("qtpy", reason="Qt tests require qtpy")

# Skip all tests if not on Windows
pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only tests")


@pytest.fixture
def mock_win32_apis():
    """Fixture that mocks all Win32 API functions used by win.py.

    The win.py module creates module-level GetWindowLong/SetWindowLong
    aliases that point to either GetWindowLongPtrW (64-bit) or
    GetWindowLongW (32-bit). We need to mock these aliases, not the
    underlying user32 functions.
    """
    with patch("auroraview.integration.qt.platforms.win.GetWindowLong") as mock_get, patch(
        "auroraview.integration.qt.platforms.win.SetWindowLong"
    ) as mock_set, patch("auroraview.integration.qt.platforms.win.user32") as mock_user32:
        # Default return values
        mock_get.return_value = 0
        mock_set.return_value = 1
        mock_user32.SetWindowPos.return_value = 1
        mock_user32.SetParent.return_value = 1
        mock_user32.SetLayeredWindowAttributes.return_value = 1

        yield {
            "GetWindowLong": mock_get,
            "SetWindowLong": mock_set,
            "user32": mock_user32,
        }


class TestWindowsPlatformBackendImport:
    """Tests for WindowsPlatformBackend import and instantiation."""

    def test_can_import_on_windows(self):
        """Test that WindowsPlatformBackend can be imported on Windows."""
        from auroraview.integration.qt.platforms.win import WindowsPlatformBackend

        assert WindowsPlatformBackend is not None

    def test_is_platform_backend_subclass(self):
        """Test that WindowsPlatformBackend is a PlatformBackend subclass."""
        from auroraview.integration.qt.platforms.base import PlatformBackend
        from auroraview.integration.qt.platforms.win import WindowsPlatformBackend

        assert issubclass(WindowsPlatformBackend, PlatformBackend)

    def test_can_instantiate(self):
        """Test that WindowsPlatformBackend can be instantiated."""
        from auroraview.integration.qt.platforms.win import WindowsPlatformBackend

        backend = WindowsPlatformBackend()
        assert backend is not None


class TestWindowsConstants:
    """Tests for Windows API constants defined in win.py."""

    def test_window_style_constants_exist(self):
        """Test that all window style constants are defined."""
        from auroraview.integration.qt.platforms import win

        # Basic styles
        assert hasattr(win, "WS_CHILD")
        assert hasattr(win, "WS_POPUP")
        assert hasattr(win, "WS_CAPTION")
        assert hasattr(win, "WS_THICKFRAME")
        assert hasattr(win, "WS_OVERLAPPEDWINDOW")

        # Extended styles
        assert hasattr(win, "WS_EX_LAYERED")
        assert hasattr(win, "WS_EX_APPWINDOW")
        assert hasattr(win, "WS_EX_TOOLWINDOW")

        # Clip styles
        assert hasattr(win, "WS_CLIPCHILDREN")
        assert hasattr(win, "WS_CLIPSIBLINGS")

    def test_window_style_values(self):
        """Test that window style constants have correct values."""
        from auroraview.integration.qt.platforms import win

        assert win.WS_CHILD == 0x40000000
        assert win.WS_POPUP == 0x80000000
        assert win.WS_EX_LAYERED == 0x00080000
        assert win.WS_CLIPCHILDREN == 0x02000000
        assert win.WS_CLIPSIBLINGS == 0x04000000

    def test_swp_flags_exist(self):
        """Test that SetWindowPos flags are defined."""
        from auroraview.integration.qt.platforms import win

        assert hasattr(win, "SWP_FRAMECHANGED")
        assert hasattr(win, "SWP_NOMOVE")
        assert hasattr(win, "SWP_NOSIZE")
        assert hasattr(win, "SWP_NOZORDER")
        assert hasattr(win, "SWP_NOACTIVATE")


class TestApplyClipStyles:
    """Tests for apply_clip_styles_to_parent method."""

    def test_applies_clip_styles_when_not_set(self, mock_win32_apis):
        """Test that clip styles are applied when not already set."""
        from auroraview.integration.qt.platforms.win import (
            WS_CLIPCHILDREN,
            WS_CLIPSIBLINGS,
            WindowsPlatformBackend,
        )

        backend = WindowsPlatformBackend()

        # Current style doesn't have clip styles
        mock_win32_apis["GetWindowLong"].return_value = 0
        mock_win32_apis["SetWindowLong"].return_value = 1

        result = backend.apply_clip_styles_to_parent(12345)

        assert result is True
        mock_win32_apis["GetWindowLong"].assert_called_once()
        mock_win32_apis["SetWindowLong"].assert_called_once()
        # Verify the new style includes clip styles
        call_args = mock_win32_apis["SetWindowLong"].call_args
        new_style = call_args[0][2]
        assert new_style & WS_CLIPCHILDREN
        assert new_style & WS_CLIPSIBLINGS

    def test_skips_when_already_set(self, mock_win32_apis):
        """Test that no changes are made when styles already set."""
        from auroraview.integration.qt.platforms.win import (
            WS_CLIPCHILDREN,
            WS_CLIPSIBLINGS,
            WindowsPlatformBackend,
        )

        backend = WindowsPlatformBackend()

        # Current style already has clip styles
        mock_win32_apis["GetWindowLong"].return_value = WS_CLIPCHILDREN | WS_CLIPSIBLINGS

        result = backend.apply_clip_styles_to_parent(12345)

        assert result is True
        # SetWindowLong should not be called
        mock_win32_apis["SetWindowLong"].assert_not_called()

    def test_returns_false_on_exception(self, mock_win32_apis):
        """Test that False is returned on exception."""
        from auroraview.integration.qt.platforms.win import WindowsPlatformBackend

        backend = WindowsPlatformBackend()

        mock_win32_apis["GetWindowLong"].side_effect = Exception("Test error")

        result = backend.apply_clip_styles_to_parent(12345)

        assert result is False


class TestPrepareHwndForContainer:
    """Tests for prepare_hwnd_for_container method."""

    def test_removes_frame_styles(self, mock_win32_apis):
        """Test that frame/border styles are removed."""
        from auroraview.integration.qt.platforms.win import (
            WS_CAPTION,
            WS_CHILD,
            WS_POPUP,
            WS_THICKFRAME,
            WindowsPlatformBackend,
        )

        backend = WindowsPlatformBackend()

        # Current style has popup and caption
        mock_win32_apis["GetWindowLong"].return_value = WS_POPUP | WS_CAPTION | WS_THICKFRAME
        mock_win32_apis["SetWindowLong"].return_value = 1

        result = backend.prepare_hwnd_for_container(12345)

        assert result is True
        # Verify styles were modified correctly
        style_calls = mock_win32_apis["SetWindowLong"].call_args_list
        # First call is for GWL_STYLE, second for GWL_EXSTYLE
        style_call = style_calls[0]
        new_style = style_call[0][2]
        assert new_style & WS_CHILD  # WS_CHILD added
        assert not (new_style & WS_POPUP)  # WS_POPUP removed
        insert_after = mock_win32_apis["user32"].SetWindowPos.call_args[0][1]
        ctypes.c_ssize_t.from_param(insert_after)
        assert insert_after == 0

    def test_returns_false_on_exception(self, mock_win32_apis):
        """Test that False is returned on exception."""
        from auroraview.integration.qt.platforms.win import WindowsPlatformBackend

        backend = WindowsPlatformBackend()

        mock_win32_apis["GetWindowLong"].side_effect = Exception("Test error")

        result = backend.prepare_hwnd_for_container(12345)

        assert result is False


class TestHideWindowForInit:
    """Tests for hide_window_for_init method."""

    def test_adds_layered_style(self, mock_win32_apis):
        """Test that WS_EX_LAYERED is added."""
        from auroraview.integration.qt.platforms.win import (
            WS_EX_LAYERED,
            WindowsPlatformBackend,
        )

        backend = WindowsPlatformBackend()

        mock_win32_apis["GetWindowLong"].return_value = 0
        mock_win32_apis["SetWindowLong"].return_value = 1

        result = backend.hide_window_for_init(12345)

        assert result is True
        # Verify WS_EX_LAYERED was added
        style_call = mock_win32_apis["SetWindowLong"].call_args
        new_ex_style = style_call[0][2]
        assert new_ex_style & WS_EX_LAYERED
        # Verify alpha was set to 0
        mock_win32_apis["user32"].SetLayeredWindowAttributes.assert_called_once()

    def test_returns_false_on_exception(self, mock_win32_apis):
        """Test that False is returned on exception."""
        from auroraview.integration.qt.platforms.win import WindowsPlatformBackend

        backend = WindowsPlatformBackend()

        mock_win32_apis["GetWindowLong"].side_effect = Exception("Test error")

        result = backend.hide_window_for_init(12345)

        assert result is False


class TestShowWindowAfterInit:
    """Tests for show_window_after_init method."""

    def test_removes_layered_style(self, mock_win32_apis):
        """Test that WS_EX_LAYERED is removed."""
        from auroraview.integration.qt.platforms.win import (
            WS_EX_LAYERED,
            WindowsPlatformBackend,
        )

        backend = WindowsPlatformBackend()

        mock_win32_apis["GetWindowLong"].return_value = WS_EX_LAYERED
        mock_win32_apis["SetWindowLong"].return_value = 1

        result = backend.show_window_after_init(12345)

        assert result is True
        # Verify alpha was set to 255 first
        mock_win32_apis["user32"].SetLayeredWindowAttributes.assert_called_once()
        # Verify WS_EX_LAYERED was removed
        style_call = mock_win32_apis["SetWindowLong"].call_args
        new_ex_style = style_call[0][2]
        assert not (new_ex_style & WS_EX_LAYERED)

    def test_returns_false_on_exception(self, mock_win32_apis):
        """Test that False is returned on exception."""
        from auroraview.integration.qt.platforms.win import WindowsPlatformBackend

        backend = WindowsPlatformBackend()

        mock_win32_apis["user32"].SetLayeredWindowAttributes.side_effect = Exception("Test error")

        result = backend.show_window_after_init(12345)

        assert result is False


class TestFixAllChildWindows:
    """Tests for _fix_all_child_windows method."""

    def test_enumerates_children_via_enum_child_windows(self, mock_win32_apis):
        """Test that EnumChildWindows is called with the parent HWND.

        Regression guard for the 64-bit handle overflow bug: the parent HWND
        must reach EnumChildWindows unchanged (argtypes declared at module
        level), and the call must use the module-level WNDENUMPROC prototype.
        """
        from auroraview.integration.qt.platforms.win import WindowsPlatformBackend

        backend = WindowsPlatformBackend()

        # No children enumerated -> callback never invoked, loop body skipped.
        mock_win32_apis["user32"].EnumChildWindows.return_value = 1

        fixed = backend._fix_all_child_windows(0x1234ABCD)

        assert fixed == 0
        mock_win32_apis["user32"].EnumChildWindows.assert_called_once()
        # First positional argument is the parent HWND, passed through intact.
        call_args = mock_win32_apis["user32"].EnumChildWindows.call_args
        assert call_args[0][0] == 0x1234ABCD

    def test_fixes_non_child_window(self, mock_win32_apis):
        """Test that a window missing WS_CHILD gets the style applied."""
        from auroraview.integration.qt.platforms.win import (
            WS_CHILD,
            WindowsPlatformBackend,
        )

        backend = WindowsPlatformBackend()

        # Simulate one enumerated child by invoking the registered callback.
        def fake_enum(parent_hwnd, callback, lparam):
            callback(0x9999, 0)
            return 1

        mock_win32_apis["user32"].EnumChildWindows.side_effect = fake_enum
        # Child style lacks WS_CHILD so it should be fixed.
        mock_win32_apis["GetWindowLong"].return_value = 0
        mock_win32_apis["SetWindowLong"].return_value = 1

        fixed = backend._fix_all_child_windows(0x1234)

        assert fixed == 1
        # WS_CHILD must be added to the enumerated child's style.
        style_call = mock_win32_apis["SetWindowLong"].call_args_list[0]
        new_style = style_call[0][2]
        assert new_style & WS_CHILD

    def test_fixes_all_descendants_in_single_enumeration(self, mock_win32_apis):
        """Test that every descendant from a single EnumChildWindows call is fixed.

        EnumChildWindows walks the whole descendant tree (children +
        grandchildren) in one call, so the method must not recurse — it fixes
        all of them from one enumeration without re-enumerating per child.
        """
        from auroraview.integration.qt.platforms.win import WindowsPlatformBackend

        backend = WindowsPlatformBackend()

        # Simulate a 3-level hierarchy delivered in one enumeration pass.
        def fake_enum(parent_hwnd, callback, lparam):
            callback(0xAAAA, 0)  # child
            callback(0xBBBB, 0)  # grandchild
            callback(0xCCCC, 0)  # great-grandchild
            return 1

        mock_win32_apis["user32"].EnumChildWindows.side_effect = fake_enum
        mock_win32_apis["GetWindowLong"].return_value = 0  # none has WS_CHILD
        mock_win32_apis["SetWindowLong"].return_value = 1

        fixed = backend._fix_all_child_windows(0x1234)

        # All three descendants fixed from a single enumeration, no recursion.
        assert fixed == 3
        mock_win32_apis["user32"].EnumChildWindows.assert_called_once()

    def test_skips_window_already_child(self, mock_win32_apis):
        """Test that a descendant already carrying WS_CHILD is left untouched."""
        from auroraview.integration.qt.platforms.win import (
            WS_CHILD,
            WindowsPlatformBackend,
        )

        backend = WindowsPlatformBackend()

        def fake_enum(parent_hwnd, callback, lparam):
            callback(0x9999, 0)
            return 1

        mock_win32_apis["user32"].EnumChildWindows.side_effect = fake_enum
        # Child already has WS_CHILD -> nothing to fix.
        mock_win32_apis["GetWindowLong"].return_value = WS_CHILD

        fixed = backend._fix_all_child_windows(0x1234)

        assert fixed == 0
        mock_win32_apis["SetWindowLong"].assert_not_called()


class TestEnsureNativeChildStyle:
    """Tests for ensure_native_child_style method."""

    def test_applies_child_style_when_missing(self, mock_win32_apis):
        """Test that WS_CHILD is applied when missing."""
        from auroraview.integration.qt.platforms.win import (
            WS_CHILD,
            WindowsPlatformBackend,
        )

        backend = WindowsPlatformBackend()
        mock_container = MagicMock()
        mock_container.winId.return_value = 67890

        # Current style doesn't have WS_CHILD
        mock_win32_apis["GetWindowLong"].return_value = 0
        mock_win32_apis["SetWindowLong"].return_value = 1

        # Should not raise
        backend.ensure_native_child_style(12345, mock_container)

        # Verify WS_CHILD was added
        style_call = mock_win32_apis["SetWindowLong"].call_args
        new_style = style_call[0][2]
        assert new_style & WS_CHILD
        # Verify SetParent was called
        mock_win32_apis["user32"].SetParent.assert_called_once()

    def test_skips_when_child_style_set(self, mock_win32_apis):
        """Test that nothing happens when WS_CHILD already set."""
        from auroraview.integration.qt.platforms.win import (
            WS_CHILD,
            WindowsPlatformBackend,
        )

        backend = WindowsPlatformBackend()
        mock_container = MagicMock()
        mock_container.winId.return_value = 67890

        # Current style already has WS_CHILD
        mock_win32_apis["GetWindowLong"].return_value = WS_CHILD

        backend.ensure_native_child_style(12345, mock_container)

        # SetWindowLong and SetParent should not be called
        mock_win32_apis["SetWindowLong"].assert_not_called()
        mock_win32_apis["user32"].SetParent.assert_not_called()

    def test_handles_invalid_container(self, mock_win32_apis):
        """Test that invalid container is handled gracefully."""
        from auroraview.integration.qt.platforms.win import WindowsPlatformBackend

        backend = WindowsPlatformBackend()
        mock_container = MagicMock()
        mock_container.winId.return_value = 0  # Invalid HWND

        # Should not raise
        backend.ensure_native_child_style(12345, mock_container)
