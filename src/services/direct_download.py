"""Descarga en partes paralelas de archivos .mp4 enlazados directamente."""
import concurrent.futures
import os
import threading
from urllib.parse import unquote, urlsplit

import requests
from yt_dlp.utils import sanitize_filename

PARTS = 8
MAX_FAILURES = 5  # seguidas, por parte
RETRY_WAIT_S = 2
CHUNK = 256 * 1024
TIMEOUT = (10, 30)


def is_direct_mp4(url):
    return urlsplit(url).path.lower().endswith(".mp4")


def _headers(url, start, end):
    parts = urlsplit(url)
    return {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Referer": f"{parts.scheme}://{parts.netloc}/",
        "Accept-Encoding": "identity",
        "Range": f"bytes={start}-{end}",
    }


def _remote_size(url):
    """Tamaño del archivo, o 0 si el servidor no permite pedirlo por partes."""
    with requests.get(url, headers=_headers(url, 0, 0), stream=True, timeout=TIMEOUT) as r:
        total = r.headers.get("Content-Range", "").rpartition("/")[2]
        is_page = r.headers.get("Content-Type", "").startswith("text/")
        return int(total) if r.status_code == 206 and total.isdigit() and not is_page else 0


def _free_path(folder, name):
    stem, ext = os.path.splitext(name)
    path, n = os.path.join(folder, name), 1
    while os.path.exists(path):
        path, n = os.path.join(folder, f"{stem} ({n}){ext}"), n + 1
    return path


def download_direct(url, folder, progress_hook):
    """Devuelve la ruta final, o None si el servidor no admite partes."""
    size = _remote_size(url)
    if not size:
        return None
    name = sanitize_filename(unquote(urlsplit(url).path.rpartition("/")[2]))
    dest = _free_path(folder, name)
    part_file = f"{dest}.{threading.get_ident()}.part"
    step = -(-size // PARTS)
    ranges = [(s, min(s + step, size) - 1) for s in range(0, size, step)]
    done = [0] * len(ranges)
    stop = threading.Event()

    def fetch(i):
        start, end = ranges[i]
        length, failures = end - start + 1, 0
        while done[i] < length and not stop.is_set():
            try:
                with requests.get(url, headers=_headers(url, start + done[i], end),
                                  stream=True, timeout=TIMEOUT) as r:
                    r.raise_for_status()
                    if r.status_code != 206:
                        raise OSError("El servidor dejó de aceptar descargas por partes")
                    with open(part_file, "r+b") as f:
                        f.seek(start + done[i])
                        for data in r.iter_content(CHUNK):
                            data = data[:length - done[i]]
                            f.write(data)
                            done[i] += len(data)
                            failures = 0
                            if stop.is_set():
                                return
                if done[i] < length:
                    raise OSError("Conexión cortada")
            except OSError:  # incluye requests.RequestException
                failures += 1
                if failures >= MAX_FAILURES:
                    raise
                stop.wait(RETRY_WAIT_S)

    try:
        with open(part_file, "wb") as f:
            f.truncate(size)
        with concurrent.futures.ThreadPoolExecutor(len(ranges)) as pool:
            try:
                pending = {pool.submit(fetch, i) for i in range(len(ranges))}
                while pending:
                    finished, pending = concurrent.futures.wait(pending, timeout=0.3)
                    for future in finished:
                        future.result()
                    # El hook lanza DownloadCancelled si el usuario cancela.
                    progress_hook({"status": "downloading", "total_bytes": size,
                                   "downloaded_bytes": sum(done),
                                   "info_dict": {"title": os.path.splitext(name)[0]}})
            finally:
                stop.set()
        os.replace(part_file, dest)
        return dest
    finally:
        if os.path.exists(part_file):
            os.remove(part_file)
