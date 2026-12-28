"""Comprime dist/MediaDownloader en dist/MediaDownloader-<version>.zip."""
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.version import VERSION  # noqa: E402

if __name__ == "__main__":
    dist = ROOT / "dist"
    # El nombre final aparece solo cuando el zip está completo.
    tmp = shutil.make_archive(str(dist / "_tmp"), "zip", dist, "MediaDownloader")
    out = dist / f"MediaDownloader-{VERSION}.zip"
    os.replace(tmp, out)
    print(f"Zip listo: {out}")
