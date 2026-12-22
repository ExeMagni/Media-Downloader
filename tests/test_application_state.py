from src.services import application_state
from src.services.application_state import ApplicationStateService


def test_queue_operations_and_snapshot_isolation():
    state = ApplicationStateService()
    state.add_to_download_queue({"title": "a"})
    state.extend_download_queue([{"title": "b"}, {"title": "c"}])
    assert state.get_download_queue_size() == 3

    snap = state.get_download_queue_snapshot()
    snap[0]["title"] = "mutated"
    assert state.get_download_queue_snapshot()[0]["title"] == "a"

    assert state.remove_from_download_queue(1) == {"title": "b"}
    assert state.remove_from_download_queue(10) is None
    assert state.remove_from_download_queue(-1) is None
    state.clear_download_queue()
    assert state.get_download_queue_size() == 0


def test_last_results_copy():
    state = ApplicationStateService()
    results = [{"title": "x"}]
    state.set_last_results(results)
    results.append({"title": "y"})
    assert state.get_last_results() == [{"title": "x"}]


def test_cache_ttl_expiry(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(application_state.time, "time", lambda: clock[0])
    state = ApplicationStateService(cache_ttl_seconds=10)
    state.set_cached_search("q", [{"title": "x"}])
    assert state.get_cached_search("q") == [{"title": "x"}]
    clock[0] += 10
    assert state.get_cached_search("q") is None
    assert state.get_search_cache_size() == 0


def test_cache_prunes_oldest_when_full(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(application_state.time, "time", lambda: clock[0])
    state = ApplicationStateService(cache_ttl_seconds=100, max_cache_entries=2)
    for key in ("a", "b", "c"):
        clock[0] += 1
        state.set_cached_search(key, [key])
    assert state.get_cached_search("a") is None
    assert state.get_cached_search("b") == ["b"]
    assert state.get_cached_search("c") == ["c"]
    assert state.clear_search_cache() == 2
    assert state.get_search_cache_size_bytes() == 0
