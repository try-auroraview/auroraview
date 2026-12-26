"""Read a selected local DCC Buddy registration without launching the host."""

import argparse
import json
import shutil
import subprocess

from auroraview.dcc_mcp import Companion


def inventory():
    executable = shutil.which("dccmcp")
    if not executable:
        raise RuntimeError("The official DCC Buddy CLI is required")
    command = [
        executable,
        "--no-update-maintenance",
        "--non-interactive",
        "--gateway",
        "local",
        "--output",
        "json",
        "list",
    ]
    return json.loads(subprocess.check_output(command, timeout=10, encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--instance-id", required=True)
    parser.add_argument("--registry-only", action="store_true", help="Skip HTTP for legacy hosts")
    args = parser.parse_args()
    reader = Companion.from_registry(
        inventory, args.host, args.instance_id, registry_only=args.registry_only
    )
    context = reader.read()
    print(
        json.dumps(
            {
                "host": context["dcc"],
                "metadata_source": context.get("metadata_source", "service"),
                "has_scene": bool(context.get("scene")),
                "document_count": len(context.get("documents", [])),
                "version": context.get("version"),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
