import os
import requests
import yt_dlp
from yt_dlp.utils import DownloadCancelled
import spotipy
from spotipy.oauth2 import SpotifyClientCredentials, SpotifyOauthError

from src.runtime import deno_path, ffmpeg_path
from src.services.direct_download import download_direct, is_direct_mp4

FFMPEG_MISSING_MESSAGE = (
    "FFmpeg no encontrado. La conversión a MP3 y la unión de "
    "video+audio requieren FFmpeg (https://ffmpeg.org/download.html).")


def ffmpeg_available():
    return ffmpeg_path() is not None


class YtdlpLogger:
    def __init__(self, log_hook=None):
        self.log_hook = log_hook

    def debug(self, msg):
        if self.log_hook:
            try:
                self.log_hook(f"[DEBUG] {msg}")
            except Exception:
                pass

    def info(self, msg):
        if self.log_hook:
            try:
                self.log_hook(f"[INFO] {msg}")
            except Exception:
                pass

    def warning(self, msg):
        if self.log_hook:
            try:
                self.log_hook(f"[WARNING] {msg}")
            except Exception:
                pass

    def error(self, msg):
        if self.log_hook:
            try:
                self.log_hook(f"[ERROR] {msg}")
            except Exception:
                pass


class SpotifyProvider:
    def authenticate(self, client_id, client_secret):
        credentials = SpotifyClientCredentials(
            client_id=client_id,
            client_secret=client_secret,
        )
        return spotipy.Spotify(client_credentials_manager=credentials)

    @staticmethod
    def search_tracks(spotify_api, query, limit=5):
        """Busca tracks en Spotify. Devuelve [] ante errores de red/auth."""
        try:
            search_results = spotify_api.search(q=query, type='track', limit=limit)
        except (spotipy.SpotifyException, SpotifyOauthError, requests.RequestException) as e:
            print(f"[WARNING] Búsqueda en Spotify falló: {e}")
            return []
        results = []
        for item in (search_results or {}).get('tracks', {}).get('items', []):
            if not item or not item.get('name'):
                continue
            artists = item.get('artists') or []
            images = (item.get('album') or {}).get('images') or []
            results.append({
                'type': 'song',
                'title': item['name'],
                'artist': artists[0].get('name', '') if artists else '',
                'url': (item.get('external_urls') or {}).get('spotify', ''),
                'cover_url': images[0].get('url') if images else None,
                'result_id': item.get('id'),
                'source': 'Spotify',
            })
        return results


class YouTubeProvider:
    def __init__(self):
        self._base_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
        }

    def _common_options(self):
        deno = deno_path()
        return {
            **({"js_runtimes": {"deno": {"path": deno}}} if deno else {}),
            "nocheckcertificate": True,
            "geo_bypass": True,
            "http_headers": self._base_headers,
            # Do not force a specific YouTube client; yt-dlp's default
            # client selection is more resilient to frequent YouTube changes.
            "retries": 10,
            "fragment_retries": 10,
        }

    @staticmethod
    def _thumbnail(entry):
        thumbnails = entry.get("thumbnails") or [{}]
        return entry.get("thumbnail") or thumbnails[-1].get("url") or ""

    @staticmethod
    def _emit_log(log_hook, level, message):
        if not log_hook:
            return
        try:
            log_hook(f"[{level}] {message}")
        except Exception:
            pass

    def _download_with_fallbacks(self, url, base_opts, log_hook=None):
        # YouTube can reject some stream URLs (HTTP 403) depending on the
        # active player client. Try multiple profiles before failing.
        attempts = [
            ("default", {}),
            (
                "android-tv-client",
                {"extractor_args": {"youtube": {
                    "player_client": ["android", "tv"]}}},
            ),
            (
                "android-tv-client + chrome-cookies",
                {
                    "extractor_args": {"youtube": {"player_client": ["android", "tv"]}},
                    "cookiesfrombrowser": ("chrome",),
                },
            ),
            (
                "android-tv-client + edge-cookies",
                {
                    "extractor_args": {"youtube": {"player_client": ["android", "tv"]}},
                    "cookiesfrombrowser": ("edge",),
                },
            ),
        ]

        last_error = None
        for label, overrides in attempts:
            ydl_opts = {**base_opts, **overrides}
            self._emit_log(
                log_hook,
                "INFO",
                f"Intentando descarga con perfil: {label}",
            )
            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    ydl.download([url])
                self._emit_log(
                    log_hook,
                    "INFO",
                    f"Descarga completada con perfil: {label}",
                )
                return
            except DownloadCancelled:
                raise
            except Exception as exc:
                last_error = exc
                self._emit_log(
                    log_hook,
                    "WARNING",
                    f"Perfil {label} falló: {exc}",
                )

        if last_error:
            raise last_error
        raise RuntimeError("No se pudo iniciar la descarga")

    def search_video_metadata(self, url, include_cover=True):
        ydl_opts = {
            "quiet": True,
            "skip_download": True,
            **self._common_options(),
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
        return {
            "artist": info.get("uploader", ""),
            "title": info.get("title", ""),
            "cover_url": info.get("thumbnail", "") if include_cover else "",
            "youtube_url": url,
            "source": "YouTube",
        }

    def search_text_metadata(self, query, limit=10, include_cover=True):
        search_query = f"ytsearch{max(1, int(limit))}:{query}"
        ydl_opts = {
            "quiet": True,
            "skip_download": True,
            "default_search": "auto",
            # Solo la lista: extraer cada video por completo tarda varios segundos.
            "extract_flat": True,
            **self._common_options(),
        }
        results = []
        seen = set()
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(search_query, download=False)
            entries = info.get("entries", []) if isinstance(info, dict) else []
            for entry in entries:
                if not entry:
                    continue
                title = entry.get("title") or ""
                artist = entry.get("uploader") or entry.get("channel") or ""
                youtube_url = entry.get("webpage_url") or entry.get("url")
                if not youtube_url and entry.get("id"):
                    youtube_url = f"https://www.youtube.com/watch?v={entry['id']}"
                key = (title.strip().lower(), (artist or "").strip(
                ).lower(), (youtube_url or "").strip().lower())
                if key in seen:
                    continue
                seen.add(key)
                results.append({
                    "title": title,
                    "artist": artist,
                    "youtube_url": youtube_url or "",
                    "cover_url": self._thumbnail(entry) if include_cover else "",
                    "source": "YouTube",
                })
        return results

    def search_playlist_metadata(self, playlist_url):
        ydl_opts = {
            "quiet": True,
            "skip_download": True,
            "ignoreerrors": True,
            "extract_flat": True,
            "cachedir": False,
            "no_warnings": True,
        }
        results = []
        seen = set()
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(playlist_url, download=False)
            entries = info.get("entries", [])

            for entry in entries:
                if not entry:
                    continue
                title = entry.get("title") or ""
                webpage = entry.get("webpage_url") or entry.get("url")
                key = (title.lower(), (webpage or "").lower())
                if key in seen:
                    continue
                seen.add(key)
                results.append({
                    "title": title,
                    "artist": "",
                    "youtube_url": webpage or "",
                    "source": "YouTube",
                })
        return results

    def resolve_youtube_url(self, title, artist):
        query = f"ytsearch1:{artist} {title}"
        ydl_opts = {
            "quiet": True,
            "skip_download": True,
            "default_search": "auto",
            "extract_flat": True,
            **self._common_options(),
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(query, download=False)
            entries = info.get("entries") if isinstance(info, dict) else info
            if entries and len(entries) > 0:
                entry = entries[0]
                if "webpage_url" in entry:
                    return entry["webpage_url"]
                if "url" in entry and entry["url"].startswith("http"):
                    return entry["url"]
                if "id" in entry:
                    return f"https://www.youtube.com/watch?v={entry['id']}"
        return None

    def download_audio(self, url, save_path, progress_hook, log_hook=None):
        if not ffmpeg_available():
            self._emit_log(log_hook, "ERROR", FFMPEG_MISSING_MESSAGE)
            raise RuntimeError(FFMPEG_MISSING_MESSAGE)
        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": os.path.join(save_path, "%(title)s.%(ext)s"),
            "progress_hooks": [progress_hook],
            "ffmpeg_location": ffmpeg_path(),
            "writethumbnail": True,
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                },
                # Tags ID3 (título/artista) y carátula embebida.
                {"key": "FFmpegMetadata"},
                {"key": "EmbedThumbnail"},
            ],
            "quiet": True,
            "noplaylist": True,
            **self._common_options(),
        }
        if log_hook:
            ydl_opts["logger"] = YtdlpLogger(log_hook)
        self._download_with_fallbacks(
            url=url, base_opts=ydl_opts, log_hook=log_hook)

    def download_video(self, url, save_path, progress_hook, log_hook=None):
        if is_direct_mp4(url):
            path = download_direct(url, save_path, progress_hook)
            if path:
                self._emit_log(log_hook, "INFO", f"Guardado: {path}")
                return
        if not ffmpeg_available():
            self._emit_log(log_hook, "WARNING", FFMPEG_MISSING_MESSAGE)
        ydl_opts = {
            "format": "bestvideo+bestaudio/best",
            # Igual que `yt-dlp -t mp4`: H.264 + AAC, que abre en cualquier reproductor.
            # YouTube da H.264 hasta 1080p; más resolución solo existe en VP9/AV1.
            "format_sort": ["vcodec:h264", "lang", "quality", "res", "fps",
                            "hdr:12", "acodec:aac"],
            "merge_output_format": "mp4",
            "postprocessors": [
                {"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}],
            "ffmpeg_location": ffmpeg_path(),
            "outtmpl": os.path.join(save_path, "%(title)s.%(ext)s"),
            "progress_hooks": [progress_hook],
            "quiet": True,
            "noplaylist": True,
            **self._common_options(),
        }
        if log_hook:
            ydl_opts["logger"] = YtdlpLogger(log_hook)
        self._download_with_fallbacks(
            url=url, base_opts=ydl_opts, log_hook=log_hook)
