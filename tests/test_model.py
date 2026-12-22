from src.model import MediaManager, Song


def _manager():
    m = MediaManager()
    m.add_song(Song("Shape of You", "Ed Sheeran", "https://open.spotify.com/track/1",
                    result_id="sp1", cover_url="c"))
    m.add_song(Song("Shape", "Other", "https://youtu.be/abc", "https://youtu.be/abc",
                    result_id="yt1"))
    return m


def test_search_partial_and_source_inference():
    results = _manager().search("shape")
    assert [r["source"] for r in results] == ["Spotify", "YouTube"]
    assert results[0]["cover_url"] == "c"


def test_get_song_prefers_result_id_then_exact():
    m = _manager()
    assert m.get_song("x", "y", result_id="yt1")["artist"] == "Other"
    # "shape" is a substring of both titles; the exact match must win.
    assert m.get_song("Shape", "Other")["result_id"] == "yt1"
    assert m.get_song("shape of", "ed")["result_id"] == "sp1"
    assert m.get_song("nope", "nobody") is None


def test_find_song_and_search_by_artist_title():
    m = _manager()
    assert len(m.find_song(artist="ed sheeran")) == 1
    assert len(m.search_by_artist_title("other", "shape")) == 1


def test_explicit_source_and_local_fallback():
    assert MediaManager._infer_source(Song("t", "a", "", source="Custom")) == "Custom"
    assert MediaManager._infer_source(Song("t", "a", "file:///x")) == "Local"


def test_fetch_youtube_metadata_dedups_and_fills_url():
    m = MediaManager()
    m.add_song(Song("Song", "Artist", ""))
    m.fetch_youtube_metadata({"title": "Song", "artist": "Artist",
                              "youtube_url": "https://youtu.be/z"})
    assert len(m.songs) == 1
    assert m.songs[0].youtube_url == "https://youtu.be/z"
    m.clear_media()
    assert m.songs == [] and m.search("song") == []
