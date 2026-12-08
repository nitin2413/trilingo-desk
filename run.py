"""Bootstrap a private environment on Windows, macOS or Linux."""

import hashlib
import os
import subprocess
import sys
import venv
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
if sys.version_info[:2] not in [(3, 12), (3, 13), (3, 14)]:
    sys.exit("Please run with Python 3.12, 3.13 or 3.14.")
env = Path(".desk-env")
python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
stamp = env / "requirements.sha256"
version = hashlib.sha256(Path("requirements.txt").read_bytes()).hexdigest()
if not python.exists():
    venv.create(env, with_pip=True)
if not stamp.exists() or stamp.read_text() != version:
    subprocess.run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--only-binary=:all:",
            "-r",
            "requirements.txt",
        ],
        check=True,
    )
    stamp.write_text(version)
print(
    "Open http://127.0.0.1:8000  |  Passwords in instance/first-login.txt", flush=True
)
os.execv(
    str(python), [str(python), "-m", "uvicorn", "app.main:app", "--no-proxy-headers"]
)
