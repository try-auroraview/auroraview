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
    parser.add_argument(
        "--ecosystem",
        action="store_true",
        help="List offline DCC Buddy integration routes, including external editors",
    )
    args = parser.parse_args(argv)

    if args.ecosystem:
        if args.probe or args.plugins:
            parser.error(
                "--ecosystem describes integration routes and cannot probe or load plugins"
            )
        from .adapter.ecosystem import routes

        hosts = [route.metadata() for route in routes(args.host)]
        warnings = []
    else:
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
    if args.ecosystem:
        report["source"] = "dcc-buddy"
    if args.host is not None and not hosts:
        report["error"] = "unknown_host"
        code = 2
    elif any(host["status"] == "error" for host in hosts):
        code = 1
    elif args.host is not None and hosts[0]["status"] == "unavailable":
        code = 1
    print(json.dumps(report, sort_keys=True))
    return code
