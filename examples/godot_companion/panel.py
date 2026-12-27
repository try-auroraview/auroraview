"""A local, read-only AuroraView inspector for a connected Godot adapter."""

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from reader import bind_scene, serve_requests

ROOT = Path(__file__).resolve().parents[2]
MODULE = Path(__file__).resolve().parent

# dcc-mcp/artwork 29a830a3b32e3745afbcadd706adbb9e85d6ba18
ARTWORK = {
    "studio/brand/buddy/mark-dark.svg": "b888e63113f5928950c9af7fb9669f5f962e670695108262b9313ddcf85674ca",
    "studio/ui/tokens.css": "e7608365c29d3410247bbb59c4cf671ce18bda3542c6b9a8ecee434884bc0649",
    "studio/ui/hosts/profiles.json": "81d6c9b9827cd7f1555f905634cba81936ce7d347f32ccc5e488b86bfea2584a",
}


def verified(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Unexpected asset digest for " + path.name)
    return data.decode("utf-8")


def document(artwork):
    """Resolve all trusted assets before opening a view. No CDN or remote markup."""
    logo, tokens, profiles = (verified(artwork / path, sha) for path, sha in ARTWORK.items())
    pin = json.loads((ROOT / ".auroraview-sdk-assets.json").read_text(encoding="utf-8"))
    browser = ROOT / "target/web-sdk/auroraview.js"
    if not browser.is_file():
        raise FileNotFoundError("Run vx just check-sdk-release to stage the Web SDK")
    sdk = verified(browser, pin["browser_sha256"])
    data = json.loads(profiles)
    host = next(item for item in data["hosts"] if item["id"] == "godot")
    theme = host["dark"]
    colors = ";".join("--dcc-{}:{}".format(k, theme[k]) for k in ("canvas", "panel", "inset"))
    colors += ";--dcc-action:{}".format(theme["accent"])
    style = (MODULE / "panel.css").read_text(encoding="utf-8")
    script = (MODULE / "panel.js").read_text(encoding="utf-8")
    return f"""<!doctype html>
<html lang="zh-CN" data-dcc-theme="dark"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<style>{tokens}\n:root[data-dcc-theme=dark]{{{colors}}}\n{style}</style>
<title>Godot · DCC Buddy</title></head><body>
<header>{logo}<strong>DCC Buddy</strong><span id="version">Godot</span></header>
<main>
<div class="heading"><h1>场景树</h1><span id="count"></span></div>
<p id="file">等待连接编辑器</p>
<div class="tree" tabindex="0" aria-label="场景节点">
<p id="empty">正在连接 Godot</p><ol id="nodes"></ol>
</div>
</main>
<footer><p id="status" role="status">只读访问</p><button id="read" disabled>读取场景</button></footer>
<script>{sdk}</script><script>{script}</script>
</body></html>"""


def show(artwork, companion, bridge):
    from auroraview import WebView

    view = WebView(
        title="Godot Scene Inspector | AuroraView",
        html=document(artwork),
        width=432,
        height=560,
        context_menu=False,
        debug=False,
        background_color="#222934",
    )
    with bind_scene(view, companion, bridge):
        view.show()


def show_native(executable, artwork, companion, bridge):
    """The normal AuroraView Rust client owns the UI and the application owns Godot."""
    with tempfile.TemporaryDirectory(prefix="auroraview-frontend-") as directory:
        (Path(directory) / "index.html").write_text(document(artwork), encoding="utf-8")
        with subprocess.Popen(
            [str(executable.resolve(strict=True)), "--companion", directory],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as client:
            try:
                serve_requests(client.stdout, client.stdin, companion, bridge)
                if client.wait(timeout=10):
                    raise RuntimeError("Native AuroraView client failed")
            finally:
                if client.poll() is None:
                    client.terminate()
