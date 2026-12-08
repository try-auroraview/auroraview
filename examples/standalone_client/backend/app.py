"""One Python command shared by the packaged GUI and command line."""

import json
import platform
import sys
from pathlib import Path

from auroraview import WebView


def main():
    view = WebView(title="AuroraView Standalone Client", width=840, height=580)

    @view.command(cli=True, help="Verify the bundled Python runtime")
    @view.bind_call("api.ping")
    def ping(name: str = "client", output: str = "") -> dict:
        result = {
            "message": "Hello, {}".format(name),
            "python": platform.python_version(),
            "executable": sys.executable,
        }
        if output:
            Path(output).write_text(json.dumps(result), encoding="utf-8")
        return result

    view.show()


if __name__ == "__main__":
    main()
