"""First run: builds a private Python environment in .venv, then restarts PowerScope inside it."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(HERE, ".venv")
PYTHON = os.path.join(VENV, "bin", "python")


def has_packages(python):
    try:
        return subprocess.run([python, "-c", "import psutil, numpy, reportlab"], capture_output=True).returncode == 0
    except OSError:
        return False


def ensure():
    if sys.version_info < (3, 9):
        sys.exit("PowerScope needs Python 3.9 or newer: https://www.python.org/downloads/macos/")
    if has_packages(sys.executable):
        return
    if not has_packages(PYTHON):
        print("First run: setting up PowerScope. This needs internet and takes about a minute.", flush=True)
        try:
            # --clear also repairs an environment that broke because the folder was moved
            subprocess.check_call([sys.executable, "-m", "venv", "--clear", VENV])
            subprocess.check_call([PYTHON, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                                   "-r", os.path.join(HERE, "requirements.txt")])
        except (OSError, subprocess.CalledProcessError):
            sys.exit("Setup did not finish. Check your internet connection and try again.")
    sys.stdout.flush()
    os.execv(PYTHON, [PYTHON, *sys.argv])
