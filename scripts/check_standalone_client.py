"""Verify the example client from a directory containing only its executable."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def check(executable):
    executable = Path(executable).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="auroraview-client-") as directory:
        client = Path(directory) / executable.name
        shutil.copy2(str(executable), str(client))
        environment = os.environ.copy()
        for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "CONDA_PREFIX"):
            environment.pop(key, None)
        # The only executable dependencies available on PATH are OS utilities.
        environment["PATH"] = (
            str(Path(environment["SYSTEMROOT"]) / "System32")
            if os.name == "nt"
            else "/usr/bin:/bin"
        )
        environment["AURORAVIEW_OFFLINE"] = "1"
        environment["UV_OFFLINE"] = "true"
        result_file = Path(directory) / "result.json"
        completed = subprocess.run(
            [str(client), "run", "ping", "--name", "isolated client", "--output", str(result_file)],
            cwd=directory,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
            timeout=120,
        )
        if completed.returncode:
            raise RuntimeError(
                "Standalone client failed (exit {}): {}\n{}".format(
                    completed.returncode, completed.stdout, completed.stderr
                )
            )
        if not result_file.is_file():
            raise RuntimeError("Packaged backend did not write its result")
        result = json.loads(result_file.read_text(encoding="utf-8"))
        if result.get("message") != "Hello, isolated client":
            raise RuntimeError("Unexpected backend result: " + repr(result))
        interpreter = Path(result["executable"])
        if "AuroraView" not in interpreter.parts or not interpreter.is_file():
            raise RuntimeError("Client did not use its embedded interpreter: " + str(interpreter))
        print(json.dumps({"status": "passed", "result": result}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable")
    check(parser.parse_args().executable)


if __name__ == "__main__":
    main()
