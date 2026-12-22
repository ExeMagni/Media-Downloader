import json

from src.services.config_service import ConfigService


def test_defaults_when_file_missing(tmp_path):
    cfg = ConfigService(str(tmp_path / "cfg.json"))
    assert cfg.get_all() == ConfigService.DEFAULT_SETTINGS
    assert cfg.get("default_download_path") == ""


def test_merge_with_defaults_and_persist(tmp_path):
    path = tmp_path / "cfg.json"
    path.write_text(json.dumps({"enable_spotify": True}))
    cfg = ConfigService(str(path))
    assert cfg.get("enable_spotify") is True
    assert cfg.get("enable_youtube") is True  # default preserved

    cfg.set_multiple({"enable_cover": True, "default_download_path": "D:/x"})
    reloaded = ConfigService(str(path))
    assert reloaded.get("enable_cover") is True
    assert reloaded.get("default_download_path") == "D:/x"


def test_corrupt_file_falls_back_to_defaults(tmp_path):
    path = tmp_path / "cfg.json"
    path.write_text("{not json")
    assert ConfigService(str(path)).get_all() == ConfigService.DEFAULT_SETTINGS


def test_reset_to_defaults(tmp_path):
    cfg = ConfigService(str(tmp_path / "cfg.json"))
    cfg.set("enable_youtube", False)
    cfg.reset_to_defaults()
    assert cfg.get("enable_youtube") is True


def test_spotify_credentials_roundtrip(tmp_path):
    cfg = ConfigService(str(tmp_path / "cfg.json"),
                        str(tmp_path / "s" / "sp.txt"))
    assert cfg.load_spotify_credentials() == (None, None)
    cfg.save_spotify_credentials("id", "secret")
    assert cfg.load_spotify_credentials() == ("id", "secret")


def test_spotify_credentials_incomplete_file(tmp_path):
    secrets = tmp_path / "sp.txt"
    secrets.write_text("only-id\n")
    cfg = ConfigService(str(tmp_path / "cfg.json"), str(secrets))
    assert cfg.load_spotify_credentials() == (None, None)
