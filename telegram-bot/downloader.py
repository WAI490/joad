"""Media probing and downloading with yt-dlp, gallery-dl as photo fallback."""
import ipaddress
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

URL_RE = re.compile(r"https?://[^\s<>\"']+")

PLATFORMS = [
    ("youtube", ("youtube.com", "youtu.be", "youtube-nocookie.com")),
    ("instagram", ("instagram.com", "instagr.am")),
    ("tiktok", ("tiktok.com",)),
    ("pinterest", ("pinterest.", "pin.it")),
    ("snapchat", ("snapchat.com",)),
    ("likee", ("likee.video", "l.likee.video")),
    ("vk", ("vk.com", "vkvideo.ru")),
    ("facebook", ("facebook.com", "fb.watch")),
    ("threads", ("threads.net", "threads.com")),
    ("reddit", ("reddit.com", "redd.it")),
    ("x", ("twitter.com", "x.com")),
]

TRACKING_PARAMS = {"igsh", "igshid", "si", "feature", "utm_source", "utm_medium",
                   "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid"}


@dataclass
class Format:
    quality: str          # "360", "720", "1080", "mp3"
    label: str            # "360p"
    size_mb: float | None = None


@dataclass
class MediaInfo:
    url: str
    platform: str
    title: str
    uploader: str = ""
    uploader_id: str = ""
    duration: int | None = None
    thumbnail: str = ""
    view_count: int | None = None
    like_count: int | None = None
    comment_count: int | None = None
    upload_date: str = ""
    categories: list = field(default_factory=list)
    description: str = ""
    formats: list = field(default_factory=list)
    is_photo: bool = False


def extract_url(text: str) -> str | None:
    m = URL_RE.search(text or "")
    return m.group(0).rstrip(").,") if m else None


def detect_platform(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    for name, domains in PLATFORMS:
        if any(host == d or host.endswith("." + d) or d in host for d in domains):
            return name
    return "web"


def is_safe_url(url: str) -> bool:
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    host = p.hostname.lower()
    if host in ("localhost",) or host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_global
    except ValueError:
        return True


def normalize_url(url: str) -> str:
    p = urlparse(url.strip())
    query = [(k, v) for k, v in parse_qsl(p.query) if k not in TRACKING_PARAMS]
    return urlunparse((p.scheme, p.netloc.lower(), p.path.rstrip("/") or "/", "", urlencode(query), ""))


def _cookies_path(cfg) -> str:
    """Resolve cookie file: explicit path, else env contents written to data/."""
    if cfg.cookies_file and Path(cfg.cookies_file).is_file():
        return cfg.cookies_file
    content = getattr(cfg, "cookies_content", "") or ""
    import os
    b64 = getattr(cfg, "cookies_b64", "") or "".join(
        os.getenv(f"YTDLP_COOKIES_B64_{i}", "") for i in range(1, 9))
    if b64.strip():
        import base64
        try:
            content = base64.b64decode(b64.strip()).decode()
        except Exception:
            pass
    # PaaS env fields may store escapes literally (\n / \t) instead of
    # real newlines/tabs; normalise so the cookies file stays valid.
    if "\\n" in content or "\\t" in content:
        content = content.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\\t", "\t")
    content = content.strip().strip('"').strip("'")
    if content.strip():
        try:
            path = Path(cfg.db_path).parent / "cookies.txt"
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.is_file() or path.read_text(errors="ignore") != content:
                path.write_text(content)
            return str(path)
        except OSError:
            return ""  # cookies are optional; never block startup
    return ""


def _ydl_opts(cfg, **extra):
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 20,
        "retries": 2,
        "extractor_retries": 1,
    }
    cookies = _cookies_path(cfg)
    if cookies:
        opts["cookiefile"] = cookies
    if cfg.proxy:
        opts["proxy"] = cfg.proxy
    if cfg.no_check_certificates:
        opts["nocheckcertificate"] = True
    plugin_dir = Path(__file__).parent / "vendor" / "yt-dlp-plugins"
    if plugin_dir.is_dir():
        # bgutil POT provider: YouTube 403s some android_vr formats without it.
        opts["plugin_dirs"] = [str(plugin_dir)]
    opts.update(extra)
    return opts


def _available_formats(info: dict, max_mb: int) -> list:
    heights = {}
    for f in info.get("formats") or []:
        h = f.get("height")
        if not h or f.get("vcodec") in (None, "none"):
            continue
        size = f.get("filesize") or f.get("filesize_approx")
        # video-only formats need audio merged on top; add a rough audio share
        if f.get("acodec") in (None, "none") and size:
            size = int(size * 1.12)
        if h not in heights or (size and (heights[h] is None or size < heights[h])):
            heights[h] = size
    formats = []
    for h in sorted(heights):
        if h < 144:
            continue
        size_mb = round(heights[h] / 1024 / 1024, 1) if heights[h] else None
        if size_mb and size_mb > max_mb:
            continue
        formats.append(Format(quality=str(h), label=f"{h}p", size_mb=size_mb))
    if not formats and heights:
        # Every quality is over the Telegram cap (long video): offer the
        # smallest one anyway; download() compresses it to fit.
        h = min(heights)
        size_mb = round(heights[h] / 1024 / 1024, 1) if heights[h] else None
        formats.append(Format(quality=str(h), label=f"{h}p", size_mb=size_mb))
    # Keep a short menu like the reference bot: at most 4 video qualities.
    if len(formats) > 4:
        keep = {formats[0].quality, formats[-1].quality}
        for target in ("360", "720"):
            near = min(formats, key=lambda f: abs(int(f.quality) - int(target)))
            keep.add(near.quality)
        formats = [f for f in formats if f.quality in keep]
    if not formats:
        formats.append(Format(quality="best", label="ویدیو"))
    formats.append(Format(quality="mp3", label="MP3"))
    return formats


def _extract(cfg, url: str, download: bool, **extra):
    """extract_info with a YouTube attempt chain.

    YouTube bot-checks datacenter IPs per player client; android_vr often
    passes where the default web client is blocked (verified 2026-12-25).
    """
    import yt_dlp

    # (extra opts, use cookies?) — cookies break android_vr formats, so
    # try it cookie-less first, then cookie clients that pass bot-checks.
    attempts = [({}, True)]
    if detect_platform(url) == "youtube" or url.startswith("ytsearch"):
        attempts = [
            ({"extractor_args": {"youtube": {"player_client": ["android_vr"]}}}, False),
            ({"extractor_args": {"youtube": {"player_client": ["mweb"]}}}, True),
            ({}, True),
            ({"extractor_args": {"youtube": {"player_client": ["web_embedded", "tv"]}}}, False),
        ]
    last_error = None
    for attempt, use_cookies in attempts:
        try:
            opts = _ydl_opts(cfg, **{**extra, **attempt})
            if not use_cookies:
                opts.pop("cookiefile", None)
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=download)
                if download:
                    return info, ydl.prepare_filename(info)
                return info, None
        except Exception as e:  # try the next player client
            last_error = e
    raise last_error


def probe(cfg, url: str) -> MediaInfo:
    info, _ = _extract(cfg, url, download=False, skip_download=True)
    if info.get("_type") == "playlist" and info.get("entries"):
        info = next((e for e in info["entries"] if e), info)
    upload = info.get("upload_date") or ""
    if len(upload) == 8:
        upload = f"{upload[:4]}-{upload[4:6]}-{upload[6:]}"
    return MediaInfo(
        url=url,
        platform=detect_platform(url),
        title=info.get("title") or "بدون عنوان",
        uploader=info.get("uploader") or info.get("channel") or "",
        uploader_id=info.get("uploader_id") or "",
        duration=info.get("duration"),
        thumbnail=info.get("thumbnail") or "",
        view_count=info.get("view_count"),
        like_count=info.get("like_count"),
        comment_count=info.get("comment_count"),
        upload_date=upload,
        categories=info.get("categories") or [],
        description=(info.get("description") or "")[:3500],
        formats=_available_formats(info, cfg.max_file_mb),
    )


def download(cfg, url: str, quality: str, out_dir: Path) -> Path:
    import yt_dlp

    out_dir.mkdir(parents=True, exist_ok=True)
    if quality == "mp3":
        fmt = "bestaudio/best"
        # Embed title/artist/album/date and the cover inside the file itself,
        # so they survive Telegram renaming the downloaded file.
        post = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
                 "preferredquality": "192"},
                {"key": "FFmpegMetadata"},
                {"key": "EmbedThumbnail", "already_have_thumbnail": False}]
    elif quality == "best":
        fmt = "best[ext=mp4]/best"
        post = [{"key": "FFmpegVideoConvertor", "preferedformat": "mp4"}]
    else:
        h = int(quality)
        fmt = (f"bestvideo[height<={h}][ext=mp4]+bestaudio[ext=m4a]"
               f"/best[height<={h}][ext=mp4]/best[height<={h}]/best")
        post = [{"key": "FFmpegVideoConvertor", "preferedformat": "mp4"}]
    info, filename = _extract(
        cfg, url, download=True,
        format=fmt,
        writethumbnail=(quality == "mp3"),
        outtmpl=str(out_dir / "%(title).80s.%(ext)s"),
        merge_output_format="mp4",
        postprocessors=post,
        # Hard safety cap only; oversized videos are compressed to the
        # Telegram limit afterwards instead of failing.
        max_filesize=600 * 1024 * 1024,
    )
    path = Path(filename)
    if quality == "mp3":
        path = path.with_suffix(".mp3")
    elif path.suffix.lower() != ".mp4" and path.with_suffix(".mp4").is_file():
        path = path.with_suffix(".mp4")
    if not path.is_file():
        candidates = sorted(out_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
        if not candidates:
            raise RuntimeError("download produced no file")
        path = candidates[0]
    if quality == "mp3":
        _square_cover(path)
    elif path.stat().st_size > cfg.max_file_mb * 1024 * 1024:
        path = _compress_to_fit(cfg, path, info.get("duration"))
    return path


def _compress_to_fit(cfg, path: Path, duration: int | None) -> Path:
    """Re-encode an oversized video so it fits the Telegram upload cap."""
    if not duration:
        probe = subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(path)], capture_output=True, text=True, timeout=30)
        duration = float(probe.stdout.strip() or 0) or 600
    target_kbps = int(cfg.max_file_mb * 1024 * 8 / duration * 0.95)
    audio_kbps = 64 if target_kbps > 200 else 48
    video_kbps = max(80, target_kbps - audio_kbps)
    height = 360 if video_kbps >= 400 else 240 if video_kbps >= 180 else 180
    tmp = path.with_suffix(".fit.mp4")
    result = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(path),
         "-vf", f"scale=-2:{height}", "-c:v", "libx264", "-preset", "veryfast",
         "-b:v", f"{video_kbps}k", "-maxrate", f"{video_kbps}k",
         "-bufsize", f"{video_kbps * 2}k",
         "-c:a", "aac", "-b:a", f"{audio_kbps}k", "-movflags", "+faststart",
         str(tmp)], capture_output=True, text=True, timeout=1800)
    if result.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 0:
        tmp.replace(path)
    else:
        tmp.unlink(missing_ok=True)
    return path


def _square_cover(path: Path) -> None:
    """Crop an embedded 16:9 YouTube thumbnail to the square album cover.

    YouTube Music art videos put the square cover in the middle with solid
    bars on the sides; center-cropping recovers the original cover.
    """
    probe = subprocess.run(
        ["ffprobe", "-v", "quiet", "-select_streams", "v",
         "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=30)
    dims = probe.stdout.strip().split(",")
    if len(dims) != 2 or dims[0] == dims[1]:
        return
    tmp = path.with_suffix(".tmp.mp3")
    result = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(path),
         "-map", "0:a", "-map", "0:v", "-c:a", "copy",
         "-vf", "crop=min(iw\\,ih):min(iw\\,ih)", "-c:v", "mjpeg",
         "-disposition:v", "attached_pic", "-map_metadata", "0",
         "-id3v2_version", "3", str(tmp)],
        capture_output=True, text=True, timeout=120)
    if result.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 0:
        tmp.replace(path)
    else:
        tmp.unlink(missing_ok=True)


def download_photos(cfg, url: str, out_dir: Path, limit: int = 10) -> list:
    """gallery-dl fallback for Instagram/Pinterest photo posts and carousels."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-m", "gallery_dl", "--dest", str(out_dir),
           "--range", f"1-{limit}", "--quiet"]
    cookies = _cookies_path(cfg)
    if cookies:
        cmd += ["--cookies", cookies]
    if cfg.proxy:
        cmd += ["--proxy", cfg.proxy]
    cmd.append(url)
    subprocess.run(cmd, timeout=180, check=True, capture_output=True, text=True)
    files = [p for p in out_dir.rglob("*") if p.is_file()
             and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".mp4")]
    return sorted(files)[:limit]
