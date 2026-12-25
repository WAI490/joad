import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Config:
    bot_token: str = field(default_factory=lambda: os.getenv("BOT_TOKEN", ""))
    max_file_mb: int = field(default_factory=lambda: int(os.getenv("MAX_FILE_MB", "49")))
    max_duration_sec: int = field(default_factory=lambda: int(os.getenv("MAX_DURATION_SEC", "1800")))
    concurrency: int = field(default_factory=lambda: int(os.getenv("CONCURRENCY", "2")))
    cookies_file: str = field(default_factory=lambda: os.getenv("YTDLP_COOKIES_FILE", ""))
    # Full cookies.txt contents (PaaS env var); written to disk at runtime.
    cookies_content: str = field(default_factory=lambda: os.getenv("YTDLP_COOKIES", ""))
    cookies_b64: str = field(default_factory=lambda: os.getenv("YTDLP_COOKIES_B64", ""))
    proxy: str = field(default_factory=lambda: os.getenv("YTDLP_PROXY", ""))
    # Only behind a TLS-intercepting proxy whose CA yt-dlp cannot read.
    no_check_certificates: bool = field(
        default_factory=lambda: os.getenv("YTDLP_NO_CHECK_CERTIFICATES", "") == "1")
    db_path: Path = field(default_factory=lambda: Path(os.getenv("DB_PATH", "data/joadbot.db")))
    download_dir: Path = field(default_factory=lambda: Path(os.getenv("DOWNLOAD_DIR", "data/downloads")))
    admin_ids: set = field(default_factory=lambda: {
        int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()
    })
    bot_name: str = field(default_factory=lambda: os.getenv("BOT_NAME", "جود | JOAD"))
