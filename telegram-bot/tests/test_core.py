import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from db import DB
from downloader import detect_platform, extract_url, is_safe_url, normalize_url


def test_extract_url():
    assert extract_url("ببین https://www.instagram.com/reel/abc/?igsh=xyz عالیه") == \
        "https://www.instagram.com/reel/abc/?igsh=xyz"
    assert extract_url("سلام") is None


def test_platforms():
    assert detect_platform("https://youtu.be/abc") == "youtube"
    assert detect_platform("https://www.instagram.com/reel/x") == "instagram"
    assert detect_platform("https://vm.tiktok.com/x") == "tiktok"
    assert detect_platform("https://pin.it/x") == "pinterest"
    assert detect_platform("https://vkvideo.ru/video-1_2") == "vk"
    assert detect_platform("https://example.com/v") == "web"


def test_normalize_strips_tracking():
    assert normalize_url("https://www.instagram.com/reel/abc/?igsh=xyz&utm_source=share") == \
        "https://www.instagram.com/reel/abc"


def test_safe_url():
    assert is_safe_url("https://www.youtube.com/watch?v=x")
    assert not is_safe_url("http://localhost:8080/admin")
    assert not is_safe_url("http://127.0.0.1/x")
    assert not is_safe_url("file:///etc/passwd")


def test_cache_roundtrip(tmp_path):
    db = DB(tmp_path / "t.db")
    assert db.cache_get("https://youtu.be/x", "360") is None
    db.cache_put("https://youtu.be/x", "360", "FILEID", "video", "عنوان")
    row = db.cache_get("https://youtu.be/x", "360")
    assert row["file_id"] == "FILEID"
    db.bump_user(42)
    s = db.stats()
    assert s["users"] == 1 and s["downloads"] == 1 and s["cached"] == 1
