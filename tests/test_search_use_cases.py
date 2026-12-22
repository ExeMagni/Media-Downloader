from src.model import MediaManager
from src.services.application_state import ApplicationStateService
from src.services.search_use_cases import SearchUseCaseService as S


class FakeYouTube:
    def __init__(self):
        self.calls = []

    def search_text_metadata(self, query, limit=10, include_cover=True):
        self.calls.append(("text", query))
        return [{"title": "T", "artist": "A", "youtube_url": "https://youtu.be/1", "source": "YouTube"}]

    def search_video_metadata(self, url, include_cover=True):
        self.calls.append(("video", url))
        return {"title": "V", "artist": "U", "youtube_url": url, "source": "YouTube"}

    def search_playlist_metadata(self, url):
        self.calls.append(("playlist", url))
        return [{"title": "P1", "artist": "", "youtube_url": "https://youtu.be/p1"}]


class FakeSpotify:
    def search_tracks(self, api, query, limit=5):
        return [{"type": "song", "title": "S", "artist": "SA", "url": "https://open.spotify.com/t/1",
                 "cover_url": None, "result_id": "sp1", "source": "Spotify"}]


def _service(spotify=None):
    yt = FakeYouTube()
    model = MediaManager()
    return S(model, ApplicationStateService(), yt, spotify), yt, model


def test_url_detection():
    assert S._is_youtube_playlist_url("https://www.youtube.com/playlist?list=PL1")
    assert not S._is_youtube_playlist_url("https://www.youtube.com/watch?v=1")
    assert S._is_youtube_url("https://youtu.be/abc")
    assert not S._is_youtube_url("https://vimeo.com/1")


def test_remove_list_parameter():
    url = "https://www.youtube.com/watch?v=abc&list=PL1&t=5"
    assert S._remove_list_parameter_if_present(url) == "https://www.youtube.com/watch?v=abc&t=5"
    plain = "https://www.youtube.com/watch?v=abc"
    assert S._remove_list_parameter_if_present(plain) == plain


def test_merge_dedups_by_result_id_then_signature():
    svc, _, _ = _service()
    merged = svc._merge_unique(
        [{"result_id": "X"}, {"title": "A ", "artist": "b"}],
        [{"result_id": "x"}, {"title": "a", "artist": "B"}, {"title": "new"}],
    )
    assert len(merged) == 3


def test_text_search_uses_cache():
    svc, yt, _ = _service()
    first = svc.search("hello")
    second = svc.search("hello")
    assert first == second
    assert yt.calls == [("text", "hello")]


def test_video_url_strips_list_param():
    svc, yt, _ = _service()
    svc.search("https://www.youtube.com/watch?v=abc&list=PL1", enable_cover=False)
    assert yt.calls == [("video", "https://www.youtube.com/watch?v=abc")]


def test_playlist_url_routes_to_playlist():
    svc, yt, _ = _service()
    results = svc.search("https://www.youtube.com/playlist?list=PL1")
    assert yt.calls[0][0] == "playlist" and results[0]["title"] == "P1"


def test_spotify_results_registered_in_model():
    svc, _, model = _service(FakeSpotify())
    results = svc.search("q", enable_spotify=True, spotify_api=object(), enable_youtube=False)
    assert [r["source"] for r in results] == ["Spotify"]
    assert model.get_song("S", "SA", result_id="sp1")["source"] == "Spotify"


def test_spotify_skipped_without_provider():
    svc, _, _ = _service()
    assert svc.search("q", enable_spotify=True, spotify_api=object(), enable_youtube=False) == []
