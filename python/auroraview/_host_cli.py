"""Machine-readable host inventory for Python tooling."""

import argparse
import contextlib
import json
import sys


def run(argv):
    parser = argparse.ArgumentParser(
        prog="auroraview hosts",
        description="List registered host adapters as JSON. No host probing by default.",
        allow_abbrev=False,
    )
    parser.add_argument("--host", metavar="ID", help="Inspect exactly one host ID or alias")
    parser.add_argument("--plugins", action="store_true", help="Read auroraview.hosts metadata")
    parser.add_argument("--probe", action="store_true", help="Run detection in this process")
    args = parser.parse_args(argv)

    # Keep diagnostics from third-party adapters out of the JSON stream.
    with contextlib.redirect_stdout(sys.stderr):
        from .adapter import get_host_registry

        registry = get_host_registry()
        warnings = registry.load_entry_points() if args.plugins else []
        hosts = registry.catalog(args.host, probe=args.probe)

    report = {
        "schema_version": 1,
        "platform": sys.platform,
        "python": list(sys.version_info[:3]),
        "hosts": hosts,
        "warnings": warnings,
    }
    code = 0
    if args.host is not None and not hosts:
        report["error"] = "unknown_host"
        code = 2
    elif any(host["status"] == "error" for host in hosts):
        code = 1
    elif args.host is not None and hosts[0]["status"] == "unavailable":
        code = 1
    print(json.dumps(report, sort_keys=True))
    return code
