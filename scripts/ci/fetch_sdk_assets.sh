#!/usr/bin/env bash
# Fetch the AuroraView web SDK inject scripts from a pinned release of
# try-auroraview/auroraview-web-sdk and vendor them into the crate asset trees
# that rust-embed compiles into the binary.
#
# Delegates to scripts/ci/fetch_sdk_assets.py so Windows, macOS, and Linux share
# identical pinned SHA-256 verification and safe archive extraction.
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if command -v vx >/dev/null 2>&1; then
  exec vx uv run --no-project --python 3.11 "$script_dir/fetch_sdk_assets.py" "$@"
elif command -v python3 >/dev/null 2>&1; then
  exec python3 "$script_dir/fetch_sdk_assets.py" "$@"
else
  exec python "$script_dir/fetch_sdk_assets.py" "$@"
fi
