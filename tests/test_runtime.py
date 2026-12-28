import json
import sys
import zipfile

from src import runtime


def test_broken_engine_falls_back(tmp_path):
    saved_path = list(sys.path)
    saved_modules = {k: v for k, v in sys.modules.items()
                     if k.split(".")[0] in ("yt_dlp", "yt_dlp_ejs")}
    with zipfile.ZipFile(tmp_path / "bad.whl", "w") as z:
        z.writestr("yt_dlp/__init__.py", "raise ImportError('roto')")
    (tmp_path / "current.json").write_text(json.dumps(["bad.whl"]))
    runtime._drop_engine_modules()
    try:
        assert runtime.activate_engine(tmp_path) is False
        assert sys.path == saved_path
        assert "yt_dlp" not in sys.modules
    finally:
        sys.modules.update(saved_modules)


def test_no_engine_downloaded(tmp_path):
    assert runtime.activate_engine(tmp_path) is False
