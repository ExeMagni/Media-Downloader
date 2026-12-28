import threading
import concurrent.futures
import os
from uuid import uuid4
from src.services.media_providers import SpotifyProvider, YouTubeProvider, DownloadCancelled
from src.services.application_state import ApplicationStateService
from src.services.download_use_cases import DownloadUseCaseService
from src.services.search_use_cases import SearchUseCaseService
from src.services.config_service import ConfigService

CANCEL_MESSAGE = "Descarga cancelada por el usuario o cierre de la aplicación."

# Default max workers: scale with CPU but bounded
DEFAULT_MAX_WORKERS = min(32, max(4, (os.cpu_count() or 1) * 5))


class MusicDownloaderController:
    def __init__(self, model, client_id=None, client_secret=None, max_workers: int = None,
                 enable_spotify: bool = True, enable_cover: bool = True, enable_youtube: bool = True,
                 config_service: ConfigService = None):
        self.model = model
        self.spotify_api = None
        # config service for persistence
        self._config_service = config_service or ConfigService()
        # feature flags
        self.enable_spotify = enable_spotify
        self.enable_cover = enable_cover
        self.enable_youtube = enable_youtube
        # Limit concurrent download tasks to avoid saturating the system.
        # Enforce at most 5 concurrent downloads by default (can still be overridden by max_workers arg).
        requested = max_workers or DEFAULT_MAX_WORKERS
        self.max_workers = min(requested, 5)
        # semaphore to limit concurrent external processes (ffmpeg/yt-dlp)
        self._download_semaphore = threading.BoundedSemaphore(self.max_workers)
        self._spotify_provider = SpotifyProvider()
        self._youtube_provider = YouTubeProvider()
        self._download_use_cases = DownloadUseCaseService(
            model=self.model,
            youtube_provider=self._youtube_provider,
        )
        self._state_service = ApplicationStateService(cache_ttl_seconds=300)
        self._search_use_cases = SearchUseCaseService(
            model=self.model,
            state_service=self._state_service,
            youtube_provider=self._youtube_provider,
            spotify_provider=self._spotify_provider,
        )
        self._cancel_requested = False
        self._client_id = client_id
        self._client_secret = client_secret

        # Only authenticate Spotify if enabled and credentials provided
        self._ensure_spotify_api()

    def authenticate_spotify(self, client_id, client_secret):
        self.spotify_api = self._spotify_provider.authenticate(
            client_id=client_id,
            client_secret=client_secret,
        )

    def _ensure_spotify_api(self):
        """Autentica Spotify de forma perezosa cuando está habilitado y hay claves."""
        if self.spotify_api is None and self.enable_spotify and self.has_spotify_credentials():
            self.authenticate_spotify(self._client_id, self._client_secret)

    def has_spotify_credentials(self):
        return bool(self._client_id and self._client_secret)

    def set_spotify_credentials(self, client_id, client_secret):
        self._config_service.save_spotify_credentials(client_id, client_secret)
        self._client_id = client_id
        self._client_secret = client_secret
        self.spotify_api = None
        self._ensure_spotify_api()

    def get_default_download_path(self):
        path = self._config_service.get("default_download_path") or ""
        return path if path and os.path.isdir(path) else ""

    def set_default_download_path(self, path):
        self._config_service.set("default_download_path", path or "")

    def get_preferred_format(self):
        return self._normalize_format(self._config_service.get("format"))

    def set_preferred_format(self, format_selected: str):
        self._config_service.set("format", self._normalize_format(format_selected))

    @staticmethod
    def _normalize_format(format_selected: str):
        return "mp4" if str(format_selected).lower() == "mp4" else "mp3"

    @staticmethod
    def _build_display_item(result: dict, format_selected: str):
        fmt = MusicDownloaderController._normalize_format(format_selected)
        fmt_label = "MP4" if fmt == "mp4" else "MP3"
        artist = result.get("artist", "")
        title = result.get("title", "")
        return {
            "artist": artist,
            "title": title,
            "format": fmt,
            "display": f"({fmt_label}) " + " - ".join(p for p in (artist, title) if p),
            "youtube_url": result.get("youtube_url", ""),
            "result_id": result.get("result_id")
        }

    @staticmethod
    def _ensure_result_ids(results):
        normalized = []
        for result in results or []:
            item = dict(result)
            if not item.get("result_id"):
                item["result_id"] = str(uuid4())
            normalized.append(item)
        return normalized

    @staticmethod
    def _result_signature(item: dict):
        return (
            (item.get("title") or "").strip().lower(),
            (item.get("artist") or "").strip().lower(),
            (item.get("url") or "").strip().lower(),
            (item.get("youtube_url") or "").strip().lower(),
        )

    def _merge_unique_results(self, base_results, extra_results):
        merged = list(base_results or [])
        seen = {self._result_signature(item) for item in merged}
        for item in extra_results or []:
            signature = self._result_signature(item)
            if signature in seen:
                continue
            seen.add(signature)
            merged.append(item)
        return merged

    @staticmethod
    def _looks_like_url(text: str):
        lowered = (text or "").strip().lower()
        return lowered.startswith("http://") or lowered.startswith("https://")

    def search_from_inputs(self, query: str, artist: str, title: str):
        query = (query or "").strip()
        artist = (artist or "").strip()
        title = (title or "").strip()

        if not (query or artist or title):
            raise ValueError(
                "Ingrese un término de búsqueda, canción o artista.")

        # URLs deben buscarse tal cual para no romper detección de YouTube/Spotify.
        if self._looks_like_url(query):
            results = self.search(query)
            results = self._ensure_result_ids(results)
            self._state_service.set_last_results(results)
            return list(results)

        combined_query = " ".join(
            part for part in [query, artist, title] if part)
        results = []

        # Si hay artista y canción, mantenemos la búsqueda específica y además
        # combinamos términos para ampliar cobertura de resultados.
        if artist and title:
            results = self._merge_unique_results(
                results,
                self.search_by_artist_title(artist, title),
            )

        if combined_query:
            results = self._merge_unique_results(
                results, self.search(combined_query))

        results = self._ensure_result_ids(results)
        self._state_service.set_last_results(results)
        return list(results)

    def add_result_to_download_queue(self, result_index: int, format_selected: str):
        results = self._state_service.get_last_results()
        if result_index < 0 or result_index >= len(results):
            raise IndexError("Índice de resultado inválido.")
        result = results[result_index]

        if result.get("youtube_url"):
            try:
                self.model.fetch_youtube_metadata(result)
            except Exception:
                pass

        queue_item = self._build_display_item(result, format_selected)
        self._state_service.add_to_download_queue(queue_item)
        return dict(queue_item)

    def is_direct_video_url(self, text: str):
        """URL descargable sin buscar (las playlists se eligen desde los resultados)."""
        text = (text or "").strip()
        return (self._looks_like_url(text) and " " not in text
                and not self._search_use_cases._is_youtube_playlist_url(text))

    def is_youtube_url(self, text: str):
        return self._search_use_cases._is_youtube_url((text or "").strip())

    def add_url_to_download_queue(self, url: str, format_selected: str):
        """Encola una URL directa; el título real llega con el progreso."""
        url = url.strip()
        queue_item = self._build_display_item(
            {"title": url, "youtube_url": url, "result_id": str(uuid4())}, format_selected)
        self._state_service.add_to_download_queue(queue_item)
        return dict(queue_item)

    def add_all_results_to_download_queue(self, format_selected: str):
        results = self._state_service.get_last_results()

        added = []
        for result in results:
            if result.get("youtube_url"):
                try:
                    self.model.fetch_youtube_metadata(result)
                except Exception:
                    pass
            queue_item = self._build_display_item(result, format_selected)
            added.append(queue_item)

        self._state_service.extend_download_queue(added)
        return [dict(item) for item in added]

    def remove_from_download_queue(self, queue_index: int):
        return self._state_service.remove_from_download_queue(queue_index)

    def clear_download_queue(self):
        self._state_service.clear_download_queue()

    def get_download_queue_snapshot(self):
        return self._state_service.get_download_queue_snapshot()

    def get_download_queue_size(self):
        return self._state_service.get_download_queue_size()

    def clear_search_cache(self):
        return self._state_service.clear_search_cache()

    def get_search_cache_size(self):
        return self._state_service.get_search_cache_size()

    def get_search_cache_size_bytes(self):
        return self._state_service.get_search_cache_size_bytes()

    def set_cover_search_enabled(self, enabled: bool):
        self.enable_cover = bool(enabled)
        self._config_service.set("enable_cover", self.enable_cover)

    def is_cover_search_enabled(self):
        return bool(self.enable_cover)

    def set_spotify_search_enabled(self, enabled: bool):
        self.enable_spotify = bool(enabled)
        self._config_service.set("enable_spotify", self.enable_spotify)

    def is_spotify_search_enabled(self):
        return bool(self.enable_spotify)

    def set_youtube_search_enabled(self, enabled: bool):
        self.enable_youtube = bool(enabled)
        self._config_service.set("enable_youtube", self.enable_youtube)

    def is_youtube_search_enabled(self):
        return bool(self.enable_youtube)

    def get_last_results(self):
        return self._state_service.get_last_results()

    def save_search_preferences(self):
        """Persiste todas las preferencias de búsqueda actuales."""
        self._config_service.set_multiple({
            "enable_spotify": self.enable_spotify,
            "enable_cover": self.enable_cover,
            "enable_youtube": self.enable_youtube,
        })

    def load_search_preferences(self):
        """Carga preferencias de búsqueda desde config y actualiza los flags."""
        self.enable_spotify = bool(
            self._config_service.get("enable_spotify", self.enable_spotify)
        )
        self.enable_cover = bool(
            self._config_service.get("enable_cover", self.enable_cover)
        )
        self.enable_youtube = bool(
            self._config_service.get("enable_youtube", self.enable_youtube)
        )

    def cancel_all_downloads(self):
        """Solicita la cancelación de las descargas pendientes o en curso."""
        self._cancel_requested = True

    def search(self, query):
        self._ensure_spotify_api()
        return self._search_use_cases.search(
            query=query,
            enable_spotify=self.enable_spotify,
            spotify_api=self.spotify_api,
            enable_cover=self.enable_cover,
            enable_youtube=self.enable_youtube,
        )

    def search_by_artist_title(self, artist, title):
        self._ensure_spotify_api()
        return self._search_use_cases.search_by_artist_title(
            artist=artist,
            title=title,
            enable_spotify=self.enable_spotify,
            spotify_api=self.spotify_api,
            enable_cover=self.enable_cover,
        )

    def download_song(self, song_title, artist, save_path, progress_hook, format_selected, log_hook=None, youtube_url=None, result_id=None):
        if format_selected == "mp3":
            self.download_audio(song_title, artist, save_path,
                                progress_hook, log_hook=log_hook, youtube_url=youtube_url, result_id=result_id)
        elif format_selected == "mp4":
            self.download_video(song_title, artist, save_path,
                                progress_hook, log_hook=log_hook, youtube_url=youtube_url, result_id=result_id)

    def download_audio(self, song_title, artist, save_path, progress_hook, log_hook=None, youtube_url=None, result_id=None):
        # Limit concurrent downloads at process level
        try:
            with self._download_semaphore:
                self._download_use_cases.download_audio_by_title_artist(
                    song_title=song_title,
                    artist=artist,
                    youtube_url=youtube_url,
                    result_id=result_id,
                    save_path=save_path,
                    progress_hook=progress_hook,
                    log_hook=log_hook,
                )
        except Exception as e:
            if log_hook:
                try:
                    log_hook(f"[ERROR] download_audio falló: {e}")
                except Exception:
                    pass
            else:
                print(f"[ERROR] download_audio falló: {e}")
            raise

    def download_video(self, video_title, artist, save_path, progress_hook, log_hook=None, youtube_url=None, result_id=None):
        try:
            with self._download_semaphore:
                self._download_use_cases.download_video_by_title_artist(
                    video_title=video_title,
                    artist=artist,
                    youtube_url=youtube_url,
                    result_id=result_id,
                    save_path=save_path,
                    progress_hook=progress_hook,
                    log_hook=log_hook,
                )
        except Exception as e:
            if log_hook:
                try:
                    log_hook(f"[ERROR] download_video falló: {e}")
                except Exception:
                    pass
            else:
                print(f"[ERROR] download_video falló: {e}")
            raise

    def download_multiple_songs(self, song_list, save_path, progress_hook, max_workers=None, log_hook=None, per_file_hook=None, per_file_progress_hook=None, per_file_done_hook=None):
        """
        Descarga varias canciones en paralelo usando un pool de hilos.
        song_list: lista de dicts con keys 'title', 'artist', 'format'
        """
        workers = max_workers if max_workers else self.max_workers
        failed_downloads = []
        total_songs = len(song_list)
        self._cancel_requested = False

        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
            futures = []
            future_meta = {}

            def _task(idx, song):
                if self._cancel_requested:
                    raise DownloadCancelled(CANCEL_MESSAGE)
                # Notify per-file start if hook provided
                if per_file_hook:
                    try:
                        per_file_hook(idx, len(song_list),
                                      song.get('title'))
                    except Exception:
                        pass
                # Log thread info for debug
                if log_hook:
                    try:
                        log_hook(
                            f"[DEBUG] Starting download idx={idx} title={song.get('title')} thread={threading.current_thread().name}:{threading.get_ident()}")
                    except Exception:
                        pass

                # Create a per-task progress wrapper that informs the caller which index is reporting.
                def _task_progress(info):
                    # yt-dlp propaga excepciones del hook: aborta el stream en curso.
                    if self._cancel_requested:
                        raise DownloadCancelled(CANCEL_MESSAGE)
                    try:
                        if per_file_progress_hook:
                            try:
                                per_file_progress_hook(idx, info)
                            except Exception:
                                pass
                    except Exception:
                        pass
                    try:
                        progress_hook(info)
                    except Exception:
                        pass

                max_retries = 3
                for attempt in range(max_retries):
                    try:
                        return self.download_song(
                            song["title"],
                            song["artist"],
                            save_path,
                            _task_progress,
                            song["format"],
                            log_hook=log_hook,
                            youtube_url=song.get("youtube_url"),
                            result_id=song.get("result_id"),
                        )
                    except DownloadCancelled:
                        raise
                    except Exception as e:
                        if self._cancel_requested:
                            raise DownloadCancelled(CANCEL_MESSAGE) from e
                        if attempt < max_retries - 1:
                            try:
                                _task_progress({"status": "retrying"})
                            except Exception:
                                pass
                            if log_hook:
                                try:
                                    log_hook(
                                        f"[REINTENTO {attempt+1}/{max_retries}] {song.get('title')} falló por: {e}. Reintentando...")
                                except Exception:
                                    pass
                        else:
                            if log_hook:
                                try:
                                    log_hook(
                                        f"[ERROR] descarga de {song.get('title')} falló definitivamente tras {max_retries} intentos: {e}")
                                except Exception:
                                    pass
                            raise

            for idx, song in enumerate(song_list):
                future = executor.submit(_task, idx, song)
                futures.append(future)
                future_meta[future] = {
                    "idx": idx,
                    "title": song.get("title", ""),
                }

            completed = 0
            for f in concurrent.futures.as_completed(futures):
                meta = future_meta.get(f, {})
                idx = meta.get("idx", -1)
                title = meta.get("title", "")
                ok = True
                error_message = ""
                try:
                    f.result()
                except Exception as e:
                    ok = False
                    error_message = str(e)
                    failed_downloads.append(error_message)
                finally:
                    completed += 1
                    if per_file_done_hook:
                        try:
                            per_file_done_hook(
                                idx,
                                total_songs,
                                completed,
                                len(failed_downloads),
                                ok,
                                title,
                                error_message,
                            )
                        except Exception:
                            pass

        if failed_downloads:
            unique_errors = list(dict.fromkeys(failed_downloads))
            summary = "; ".join(unique_errors[:3])
            if len(unique_errors) > 3:
                summary += "; ..."
            raise RuntimeError(
                f"Fallaron {len(failed_downloads)} descargas. {summary}")
