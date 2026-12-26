"""Compare AuroraView routes with the public DCC Buddy catalog and GitHub stars."""

import argparse
import json
import re
import runpy
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
ENGINES = {"godot", "unity", "unreal"}
CORE = "dcc-mcp/dcc-mcp-core"


def github(*args):
    return subprocess.check_output(["vx", "gh", *args], encoding="utf-8", timeout=90)


def targets(entries, repos):
    """Intersect first-party adapter records with public, active repositories."""
    stars = {
        repo["name"]: repo["stargazerCount"]
        for repo in repos
        if not repo["isArchived"] and not repo["isPrivate"]
    }
    hosts = {}
    for entry in entries:
        name = entry["name"]
        if "adapter" not in entry.get("tags", ()) or not entry.get("dcc"):
            continue
        if entry.get("url") != "https://github.com/dcc-mcp/" + name or name not in stars:
            continue
        host = entry["dcc"][0]
        if stars[name] > 5 or host in ENGINES:
            hosts[host] = {"repository": "dcc-mcp/" + name, "stars": stars[name]}
    if not ENGINES.issubset(hosts):
        raise ValueError("Incomplete catalog or repository response: missing an engine")
    return hosts


def audit(hosts, routes):
    """A missing or misrouted target needs review, never automatic registration."""
    owners = {route.id: route.metadata() for route in routes}
    missing = []
    for host, target in hosts.items():
        owner = owners.get(host)
        if not owner or owner["dcc_repository"] != target["repository"]:
            missing.append(host)
    return sorted(missing)


def published(package, core):
    """Read metadata only. No adapter, setup hook or native runtime is executed."""
    from packaging.requirements import Requirement

    if not re.fullmatch(r"dcc-mcp-[a-z0-9-]+", package):
        raise ValueError("Unexpected adapter package name")
    try:
        with urlopen(f"https://pypi.org/pypi/{package}/json", timeout=20) as response:
            info = json.load(response)["info"]
    except HTTPError as exc:
        if exc.code != 404:
            raise
        return {"status": "unpublished"}
    requirements = [Requirement(text) for text in info.get("requires_dist") or []]
    direct = [req for req in requirements if req.name == "dcc-mcp-core" and req.marker is None]
    result = {"version": info["version"], "python": info.get("requires_python")}
    if len(direct) != 1 or direct[0].url:
        return dict(result, status="review_dependency")
    spec = direct[0].specifier
    return dict(result, requirement=str(spec), status="compatible" if core in spec else "conflict")


def main():
    import tomllib
    import yaml

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--published", action="store_true", help="Check PyPI against locked Core")
    args = parser.parse_args()
    revision = github("api", f"repos/{CORE}/commits/main", "--jq", ".sha").strip()
    catalog = yaml.safe_load(
        github(
            "api",
            f"repos/{CORE}/contents/dcc-mcp-catalog.yml?ref={revision}",
            "-H",
            "Accept: application/vnd.github.raw+json",
        )
    )
    repos = json.loads(
        github(
            "repo",
            "list",
            "dcc-mcp",
            "--limit",
            "1000",
            "--json",
            "name,isArchived,isPrivate,stargazerCount",
        )
    )
    if len(repos) >= 1000 or str(catalog["version"]) != "1":
        raise ValueError("Check GitHub pagination and catalog schema before comparing hosts")
    hosts = targets(catalog["entries"], repos)
    routes = runpy.run_path(str(ROOT / "python/auroraview/adapter/ecosystem.py"))["ROUTES"]
    missing = audit(hosts, routes)
    for route in routes:
        if route.id in hosts:
            metadata = route.metadata()
            hosts[route.id].update(
                surface=route.surface, view_repository=metadata["view_repository"]
            )
    report = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "catalog_commit": revision,
        "above_five_stars": sum(row["stars"] > 5 for row in hosts.values()),
        "targets": hosts,
        "missing_routes": missing,
    }
    if args.published:
        packages = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]
        core = next(pkg["version"] for pkg in packages if pkg["name"] == "dcc-mcp-core")
        report["locked_core"] = core
        with ThreadPoolExecutor(max_workers=4) as pool:
            pending = {
                name: pool.submit(published, value["repository"].split("/")[1], core)
                for name, value in hosts.items()
            }
            for name, item in pending.items():
                hosts[name]["published"] = item.result()
        report["review_releases"] = sorted(
            name for name, value in hosts.items() if value["published"]["status"] != "compatible"
        )
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(bool(missing))


if __name__ == "__main__":
    sys.exit(main())
