"""Verify the independently published Web SDK without npm write credentials."""

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = "@auroraview/sdk"
REPOSITORY = "git+https://github.com/try-auroraview/auroraview-web-sdk.git"
REGISTRY = "https://registry.npmjs.org/"
NPM = ["vx", "npm@24.22.3"]


def validate(metadata, version):
    """Reject another package, version or publisher repository after installation."""
    if metadata.get("name") != PACKAGE or metadata.get("version") != version:
        raise ValueError("Installed Web SDK does not match the pinned npm release")
    repository = metadata.get("repository", {})
    if not isinstance(repository, dict) or repository.get("url") != REPOSITORY:
        raise ValueError("Web SDK must be published from auroraview-web-sdk")


def run():
    version = (ROOT / ".auroraview-sdk-version").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?", version):
        raise ValueError("Invalid pinned Web SDK version")
    environment = os.environ.copy()
    for key in ("NODE_AUTH_TOKEN", "NPM_TOKEN"):
        environment.pop(key, None)
    with tempfile.TemporaryDirectory(prefix="auroraview-sdk-release-") as temporary:
        root = Path(temporary)
        (root / "package.json").write_text(
            json.dumps(
                {
                    "name": "auroraview-sdk-release-check",
                    "version": "0.0.0",
                    "private": True,
                    "dependencies": {PACKAGE: version},
                }
            ),
            encoding="utf-8",
        )
        config = root / ".npmrc"
        config.write_text(
            "registry=" + REGISTRY + "\n@auroraview:registry=" + REGISTRY + "\n", encoding="utf-8"
        )
        environment["NPM_CONFIG_USERCONFIG"] = str(config)
        for arguments in (
            ["install", "--ignore-scripts", "--no-audit", "--no-fund", "--omit=optional"],
            ["audit", "signatures"],
        ):
            subprocess.run(
                NPM + arguments + ["--registry", REGISTRY],
                cwd=root,
                env=environment,
                check=True,
                timeout=240,
            )
        metadata = json.loads(
            (root / "node_modules/@auroraview/sdk/package.json").read_text(encoding="utf-8")
        )
        validate(metadata, version)
        print("Verified {}@{} from {}".format(PACKAGE, version, REPOSITORY))
        print("npm registry signatures and provenance attestations verified")


if __name__ == "__main__":
    run()
