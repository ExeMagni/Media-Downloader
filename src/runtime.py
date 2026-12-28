"""Rutas y binarios según se ejecute como script o como .exe instalado."""
import hashlib
import json
import os
import re
import shutil
import sys
import urllib.request
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
# Instalado: los datos van fuera de la carpeta del programa, así sobreviven a una reinstalación.
DATA_DIR = (Path(os.environ["LOCALAPPDATA"]) / "MediaDownloader" if FROZEN
            else Path(__file__).resolve().parent.parent)
ENGINE_DIR = DATA_DIR / "engine"


def ffmpeg_path():
    """FFmpeg del PATH o, si no hay, el que trae imageio-ffmpeg. None si falta."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        return None


def deno_path():
    """Deno resuelve los desafíos JavaScript de YouTube. None si falta."""
    folder = getattr(sys, "_MEIPASS", None) or os.path.dirname(sys.executable)
    bundled = os.path.join(folder, "deno.exe" if os.name == "nt" else "deno")
    return bundled if os.path.isfile(bundled) else shutil.which("deno")


def _drop_engine_modules():
    for name in [m for m in sys.modules if m.split(".")[0] in ("yt_dlp", "yt_dlp_ejs")]:
        del sys.modules[name]


def activate_engine(engine_dir=None):
    """Usa el yt-dlp descargado por update_engine en vez del empaquetado.

    Debe llamarse antes de importar yt_dlp. Si el descargado no carga, sigue el empaquetado.
    """
    engine_dir = Path(engine_dir or ENGINE_DIR)
    try:
        names = json.loads((engine_dir / "current.json").read_text())
    except (OSError, ValueError):
        return False
    wheels = [str(engine_dir / name) for name in names]
    sys.path[:0] = wheels
    try:
        import yt_dlp  # noqa: F401
        return True
    except Exception as e:
        print(f"[WARNING] yt-dlp descargado no carga, se usa el incluido: {e}")
        sys.path[:] = [p for p in sys.path if p not in wheels]
        _drop_engine_modules()
        return False


def _pypi_wheel(package, version=None):
    url = f"https://pypi.org/pypi/{package}/{version + '/' if version else ''}json"
    with urllib.request.urlopen(url, timeout=30) as r:
        data = json.load(r)
    wheel = next(u for u in data["urls"] if u["filename"].endswith("-none-any.whl"))
    return data["info"], wheel


def _fetch_wheel(wheel, engine_dir):
    with urllib.request.urlopen(wheel["url"], timeout=60) as r:
        content = r.read()
    if hashlib.sha256(content).hexdigest() != wheel["digests"]["sha256"]:
        raise RuntimeError(f"Descarga dañada: {wheel['filename']}")
    (engine_dir / wheel["filename"]).write_bytes(content)
    return wheel["filename"]


def update_engine(engine_dir=None):
    """Descarga de PyPI el último yt-dlp (y su yt-dlp-ejs exacto). Devuelve la versión."""
    engine_dir = Path(engine_dir or ENGINE_DIR)
    engine_dir.mkdir(parents=True, exist_ok=True)
    info, wheel = _pypi_wheel("yt-dlp")
    names = [_fetch_wheel(wheel, engine_dir)]
    for requirement in info["requires_dist"] or []:
        match = re.match(r"yt-dlp-ejs==([\w.]+)", requirement)
        if match:
            names.append(_fetch_wheel(
                _pypi_wheel("yt-dlp-ejs", match.group(1))[1], engine_dir))
            break
    # current.json se escribe al final: una descarga a medias nunca queda activa.
    (engine_dir / "current.json").write_text(json.dumps(names))
    return info["version"]
