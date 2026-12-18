import os
import socket
from pathlib import Path

PROJECTS = Path(os.getenv("PROJECTS_ROOT", "/share/android_dev/projects"))
DATA = Path(os.getenv("DATA_ROOT", "/data"))
ANDROID_HOME = Path(os.getenv("ANDROID_HOME", str(DATA / "android-sdk")))
GRADLE_HOME = Path(os.getenv("GRADLE_USER_HOME", str(DATA / "gradle")))
GRADLE = DATA / "tools" / "gradle-9.9.0" / "bin" / "gradle"
PIO_CORE = Path(os.getenv("PLATFORMIO_CORE_DIR", str(DATA / "platformio")))
PIO_ROOTS = [Path(root) for root in os.getenv("PIO_PROJECT_ROOTS", "/share/android_dev/projects:/share/elekstube-repo").split(":") if root]
SCREENSHOTS = Path(os.getenv("SCREENSHOTS_ROOT", "/share/android_dev/screenshots"))
TEST_RUNS = Path(os.getenv("TEST_RUNS_ROOT", "/share/android_dev/testruns"))
PULLS = Path(os.getenv("PULLS_ROOT", "/share/android_dev/pulls"))
# One <job>.json per build, written when it starts and when it ends, so a client with /share mounted can wait
# for the file instead of polling job_status.
TESTDATA = Path(os.getenv("TESTDATA_ROOT", "/share/android_dev/testdata"))
JOB_STATES = Path(os.getenv("JOB_STATES_ROOT", "/share/android_dev/jobs"))
# Popped so it is not inherited by Gradle builds, which run project code.
TOKEN = os.environ.pop("MCP_TOKEN", "")
TOKEN_VALID = len(TOKEN) >= 32
LICENSE_ACCEPTED = os.getenv("ACCEPT_ANDROID_SDK_LICENSE", "false").lower() == "true"
HEAP_GB = int(os.getenv("GRADLE_MAX_HEAP_GB", "6"))
WORKERS = int(os.getenv("GRADLE_MAX_WORKERS", "3"))
JOB_TIMEOUT = int(os.getenv("GRADLE_JOB_TIMEOUT_MINUTES", "60")) * 60
# How long an idle Gradle daemon stays up: a cold one pays start-up and JIT warm-up on these slow cores.
DAEMON_IDLE_MINUTES = int(os.getenv("GRADLE_DAEMON_IDLE_MINUTES", "180"))
PIO_JOB_TIMEOUT = JOB_TIMEOUT
# Fast screen reads through the on-device UI helper (uihelper.py); off = always use `uiautomator dump`.
UI_HELPER = os.getenv("UI_HELPER", "true").lower() == "true"
HOSTNAME = os.getenv("HOSTNAME") or socket.gethostname()
