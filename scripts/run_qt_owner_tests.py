"""Run the isolated Qt dispatcher suite against this checkout."""

import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "python"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest  # noqa: E402

raise SystemExit(
    pytest.main(
        [
            str(root / "tests/python/integration/test_qt_dispatch_owner.py"),
            "-o",
            "addopts=",
            "-q",
        ]
    )
)
