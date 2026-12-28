import pytest

pytest.importorskip("yt_dlp")
pytest.importorskip("spotipy")

import spotipy  # noqa: E402

from src.controller import MusicDownloaderController  # noqa: E402
from src.model import MediaManager  # noqa: E402
from src.services import media_providers  # noqa: E402
from src.services.config_service import ConfigService  # noqa: E402
from src.services.media_providers import (  # noqa: E402
    DownloadCancelled, SpotifyProvider, YouTubeProvider)


def _controller(tmp_path):
    return MusicDownloaderController(
        MediaManager(), config_service=ConfigService(str(tmp_path / "c.json")))


def test_cancel_in_progress_hook_aborts_without_retries(tmp_path):
    ctrl = _controller(tmp_path)
    calls = []

    def fake_download(**kwargs):
        calls.append(1)
        hook = kwargs["progress_hook"]
        hook({"status": "downloading"})
        ctrl.cancel_all_downloads()
        hook({"status": "downloading"})  # must raise here
        raise AssertionError("hook did not abort the download")

    ctrl._download_use_cases.download_audio_by_title_artist = fake_download
    done = []
    songs = [{"title": "t", "artist": "a", "format": "mp3", "youtube_url": "u"}]
    with pytest.raises(RuntimeError, match="cancelada"):
        ctrl.download_multiple_songs(
            songs, str(tmp_path), lambda info: None,
            per_file_done_hook=lambda *a: done.append(a[4]))
    assert calls == [1]  # no retries after cancel
    assert done == [False]


def test_fallbacks_stop_on_cancel(monkeypatch):
    attempts = []

    class FakeYDL:
        def __init__(self, opts):
            attempts.append(opts)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def download(self, urls):
            raise DownloadCancelled("stop")

    monkeypatch.setattr(media_providers.yt_dlp, "YoutubeDL", FakeYDL)
    with pytest.raises(DownloadCancelled):
        YouTubeProvider()._download_with_fallbacks("u", {})
    assert len(attempts) == 1


def test_audio_opts_metadata_thumbnail_and_path(monkeypatch, tmp_path):
    captured = {}
    monkeypatch.setattr(media_providers, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(YouTubeProvider, "_download_with_fallbacks",
                        lambda self, url, base_opts, log_hook=None: captured.update(base_opts))
    YouTubeProvider().download_audio("u", str(tmp_path), lambda i: None)
    keys = [pp["key"] for pp in captured["postprocessors"]]
    assert keys == ["FFmpegExtractAudio", "FFmpegMetadata", "EmbedThumbnail"]
    assert captured["writethumbnail"] is True
    assert captured["outtmpl"].startswith(str(tmp_path))


def test_audio_without_ffmpeg_fails_fast(monkeypatch, tmp_path):
    monkeypatch.setattr(media_providers, "ffmpeg_available", lambda: False)
    logs = []
    with pytest.raises(RuntimeError, match="FFmpeg"):
        YouTubeProvider().download_audio("u", str(tmp_path), lambda i: None, log_hook=logs.append)
    assert logs and "FFmpeg" in logs[0]


def test_spotify_search_tracks_handles_missing_fields_and_errors():
    class Api:
        def __init__(self, payload=None, exc=None):
            self.payload, self.exc = payload, exc

        def search(self, **kwargs):
            if self.exc:
                raise self.exc
            return self.payload

    payload = {"tracks": {"items": [
        {"name": "Song", "artists": [], "album": {"images": []}, "id": "1"},
        {"name": "Other", "artists": [{"name": "Art"}],
         "album": {"images": [{"url": "img"}]}, "external_urls": {"spotify": "s"}},
        None,
    ]}}
    results = SpotifyProvider.search_tracks(Api(payload), "q")
    assert [(r["title"], r["artist"], r["cover_url"]) for r in results] == [
        ("Song", "", None), ("Other", "Art", "img")]
    err = spotipy.SpotifyException(401, -1, "bad token")
    assert SpotifyProvider.search_tracks(Api(exc=err), "q") == []


def test_spotify_lazy_auth_after_preferences_load(tmp_path):
    cfg = ConfigService(str(tmp_path / "c.json"))
    cfg.set("enable_spotify", True)
    ctrl = MusicDownloaderController(MediaManager(), "id", "secret",
                                     enable_spotify=False, config_service=cfg)
    assert ctrl.spotify_api is None
    ctrl.load_search_preferences()
    ctrl._ensure_spotify_api()
    assert ctrl.spotify_api is not None


def test_video_opts_produce_mp4(monkeypatch, tmp_path):
    captured = {}
    monkeypatch.setattr(YouTubeProvider, "_download_with_fallbacks",
                        lambda self, url, base_opts, log_hook=None: captured.update(base_opts))
    YouTubeProvider().download_video("u", str(tmp_path), lambda i: None)
    assert captured["merge_output_format"] == "mp4"
    assert captured["format_sort"][0] == "vcodec:h264"


def test_direct_url_queue_and_format_preference(tmp_path):
    ctrl = _controller(tmp_path)
    assert ctrl.is_direct_video_url(" https://youtu.be/abc ")
    assert not ctrl.is_direct_video_url("https://www.youtube.com/playlist?list=x")
    assert not ctrl.is_direct_video_url("shape of you")
    assert ctrl.is_youtube_url("https://music.youtube.com/watch?v=a")
    assert not ctrl.is_youtube_url("https://youtube.com.evil.net/watch?v=a")

    ctrl.add_url_to_download_queue("https://youtu.be/abc", "mp4")
    item = ctrl.get_download_queue_snapshot()[0]
    assert (item["youtube_url"], item["format"], item["display"]) == (
        "https://youtu.be/abc", "mp4", "(MP4) https://youtu.be/abc")

    ctrl.set_preferred_format("mp4")
    assert _controller(tmp_path).get_preferred_format() == "mp4"
