"""Run the isolated local order lab with Docker Compose v2."""
import os
import secrets
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path


def main():
    os.chdir(Path(__file__).resolve().parent)
    if not shutil.which("docker"):
        sys.exit("Start Docker Desktop with Compose v2 and retry.")
    path = Path(".env.order-lab")
    if not path.exists():
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as stream:
            for key in ["DB", "JWT", "KEY", "AUDIT"]:
                print(f"LAB_{key}_SECRET={secrets.token_hex(32)}", file=stream)
    command = ["docker", "compose", "--env-file", str(path), "-f", "compose.lab.yaml"]
    if sys.argv[1:] == ["stop"]:
        subprocess.run(command + ["down"], check=True)
        return
    subprocess.run(command + ["up", "--build", "--wait"], check=True)
    url = "http://127.0.0.1:5173/?demo=dashboard"
    print(url)
    webbrowser.open(url)


if __name__ == "__main__":
    main()
