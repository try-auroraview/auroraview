"""Refuse legacy in-tree SDK sources from overwriting pinned release assets."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def validate_source_version(root: Path = ROOT) -> str:
    locked = (root / ".auroraview-sdk-version").read_text(encoding="utf-8").strip()
    pkg_json = root / "packages/auroraview-sdk/package.json"
    if not pkg_json.exists():
        return locked
    source = json.loads(pkg_json.read_text(encoding="utf-8"))["version"]
    if source != locked:
        raise ValueError(
            f"SDK source version {source} does not match locked Web SDK version {locked}. "
            "Refusing to overwrite fixed injected assets."
        )
    return source


if __name__ == "__main__":
    version = validate_source_version()
    print(f"SDK source version {version} matches the locked Web SDK version")
