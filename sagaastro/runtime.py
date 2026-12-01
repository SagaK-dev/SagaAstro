"""Local environment inventory. Unknown values are not guessed."""
import os
import platform
import shutil
import sys
from pathlib import Path
from importlib.util import find_spec

def inventory(storage_path):
    path = Path(storage_path).expanduser()
    disk = None
    try:
        disk = shutil.disk_usage(path).free
    except OSError:
        pass
    ram = None
    try:
        ram = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        if ram <= 0:
            ram = None
    except (AttributeError, OSError, ValueError):
        pass
    return {
        "os": platform.system() or None, "os_version": platform.release() or None,
        "cpu": platform.processor() or None, "logical_cpus": os.cpu_count(),
        "ram_bytes": ram, "storage_free_bytes": disk,
        "python": sys.version.split()[0], "gpu": None, "gpu_driver": None,
        "vram_bytes": None, "gpu_acceleration": "NOT_RUN",
        "opencv_installed": find_spec("cv2") is not None,
        "numpy_installed": find_spec("numpy") is not None,
        "source": "AUTO_DETECTED_LOCAL", "time_sync": "NOT_RUN",
    }
