"""Run pure-source runtime contracts without installing a native extension."""

from __future__ import annotations

import ast
import os
import sys
import unittest
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "python"))
    sys.path.insert(0, str(root / "tests/python/unit"))
    os.environ["AURORAVIEW_DISABLE_WARMUP"] = "1"
    for directory in ("runtime", "integration/qt"):
        for path in (root / "python/auroraview" / directory).glob("*.py"):
            source = path.read_text(encoding="utf-8")
            if sys.version_info >= (3, 8):
                ast.parse(source, feature_version=7)
            else:
                ast.parse(source)
    suite = unittest.TestSuite()
    for pattern in ("test_runtime_execution.py", "test_qt_object_bridge.py", "test_runtime_rpc.py"):
        suite.addTests(
            unittest.defaultTestLoader.discover(str(root / "tests/python/unit"), pattern)
        )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
