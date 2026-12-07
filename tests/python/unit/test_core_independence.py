"""Core must not depend on the optional feature and browser subpackages."""

import re
from pathlib import Path

CORE = Path(__file__).resolve().parents[3] / "python" / "auroraview" / "core"
FORBIDDEN = re.compile(
    r"^\s*(?:from|import)\s+(?:auroraview\.|\.\.|\.\.\.)(?:features|browser)\b", re.MULTILINE
)


def test_core_does_not_import_features_or_browser():
    offenders = [
        str(path.relative_to(CORE))
        for path in CORE.rglob("*.py")
        if FORBIDDEN.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_features_serializable_alias_is_the_core_class():
    from auroraview.core.serializable import Serializable
    from auroraview.features.serializable import Serializable as Alias

    assert Alias is Serializable
