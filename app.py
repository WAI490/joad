#!/usr/bin/env python3
"""JOAD (Jack of All Downloads) — بک‌اند ساده با yt-dlp.

اجرا:  pip install -r requirements.txt
       python app.py
بعد مرورگر را باز کن: http://localhost:5000
"""
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import urllib.request
from urllib.parse import urljoin

from flask import Flask, jsonify, request, send_file

app = Flask(__name__)

TMP = os.path.join(tempfile.gettempdir(), "video-downloader")
os.makedirs(TMP, exist_ok=True)

# کوکی‌های یوتیوب (اختیاری): محتوای cookies.txt را در متغیر YTDLP_COOKIES بگذارید؛ هرگز در ریپو کامیت نمی‌شود
COOKIES_PATH = os.path.join(tempfile.gettempdir(), "cookies.txt")
_cookies = os.environ.get("YTDLP_COOKIES", "").strip()
if _cookies:
    try:
        with open(COOKIES_PATH, "w", encoding="utf-8") as f:
            f.write(_cookies)
    except Exception:
        pass
HAS_COOKIES = os.path.exists(COOKIES_PATH)

# پلاگین توکن یوتیوب (در داکر نصب می‌شود؛ اگر نباشد نادیده گرفته می‌شود)
PLUGIN_DIR = "/app/yt-dlp-plugins" if os.path.isdir("/app/yt-dlp-plugins") else None

INDEX_HTML = '''<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>JOAD</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; font-family: Tahoma, sans-serif; background: #eef0e9; color: #0e0f11; min-height: 100vh; }
  .wrap { max-width: 640px; margin: 0 auto; padding: 32px 16px; }
  h1 { text-align: right; font-size: 30px; margin: 8px 0 4px; }
  p.sub { text-align: right; color: #5b6156; margin: 0 0 24px; font-size: 14px; }
  .box { display: flex; gap: 8px; flex-wrap: wrap; }
  input { flex: 1; min-width: 200px; padding: 12px; border-radius: 10px; border: 1px solid #d5d8cc; background: #ffffff; color: #0e0f11; font-size: 15px; direction: ltr; }
  .inputwrap { position: relative; flex: 1; min-width: 200px; }
  .inputwrap input { width: 100%; padding-left: 36px; }
  .inputwrap .clear { position: absolute; top: 50%; left: 8px; transform: translateY(-50%); width: 24px; height: 24px; padding: 0; border: none; background: transparent; color: #5b6156; font-size: 18px; line-height: 1; }
  body.dark .inputwrap .clear { color: #94a3b8; }
  button { padding: 12px 20px; border: 1px solid #d8d8cf; border-radius: 10px; background: #85CED1; color: #0e0f11; font-weight: bold; font-size: 15px; cursor: pointer; }
  button:disabled { opacity: .5; cursor: default; }
  button.ghost { background: #ffffff; }
  .msg { margin-top: 14px; color: #b91c1c; font-size: 14px; min-height: 20px; }
  .card { background: #ffffff; border: 1px solid #d5d8cc; border-radius: 12px; padding: 14px; margin-top: 14px; }
  .card img { width: 100%; border-radius: 8px; display: block; }
  .card h2 { font-size: 16px; margin: 10px 0; }
  .fmt { display: flex; justify-content: space-between; align-items: center; padding: 10px 0; border-top: 1px solid #eef0e9; }
  .fmt span { font-size: 14px; }
  .fmt a { background: #85CED1; color: #0e0f11; border: 1px solid #d8d8cf; text-decoration: none; font-weight: bold; padding: 8px 14px; border-radius: 8px; font-size: 14px; }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 18px; }
  .chip { background: #ffffff; border: 1px solid #d5d8cc; border-radius: 999px; padding: 6px 12px; font-size: 13px; color: #3f443b; }
  .how { background: #ffffff; border: 1px solid #d5d8cc; border-radius: 12px; padding: 14px; margin-top: 18px; }
  .how h3 { font-size: 15px; margin: 0 0 8px; }
  .how ol { margin: 0; padding-right: 20px; font-size: 14px; color: #3f443b; }
  .how li { margin: 4px 0; }
  .hist { margin-top: 28px; }
  .hist h3 { font-size: 15px; color: #5b6156; }
  .hist-item { display: flex; justify-content: space-between; background: #ffffff; border: 1px solid #d5d8cc; border-radius: 10px; padding: 10px 12px; margin-top: 8px; font-size: 13px; color: #3f443b; }
  .hist-item button { background: none; border: 0; color: #b91c1c; padding: 0 6px; font-size: 13px; cursor: pointer; }
  .srv { margin-top: 28px; font-size: 12px; color: #5b6156; text-align: center; }
  body.dark .srv { color: #94a3b8; }
  .top { display: flex; justify-content: space-between; align-items: center; }
  .top button { padding: 8px 12px; font-size: 13px; }
  .card { position: relative; }
  .card .x { position: absolute; top: 8px; left: 8px; width: 28px; height: 28px; padding: 0; border-radius: 50%; background: #eef0e9; color: #0e0f11; border: 1px solid #d5d8cc; font-size: 16px; line-height: 1; }
  body.dark { background: #0f172a; color: #f1f5f9; }
  body.dark p.sub { color: #94a3b8; }
  body.dark input { background: #1e293b; border-color: #334155; color: #f1f5f9; }
  body.dark button.ghost { background: #1e293b; color: #f1f5f9; border-color: #334155; }
  body.dark .card { background: #1e293b; border-color: #334155; }
  body.dark .card .x { background: #0f172a; color: #f1f5f9; border-color: #334155; }
  body.dark .fmt { border-top-color: #0f172a; }
  body.dark .chip { background: #1e293b; border-color: #334155; color: #cbd5e1; }
  body.dark .how { background: #1e293b; border-color: #334155; }
  body.dark .how ol { color: #cbd5e1; }
  body.dark .hist h3 { color: #94a3b8; }
  body.dark .hist-item { background: #1e293b; border-color: #334155; color: #cbd5e1; }
  body.dark .msg { color: #fca5a5; }
</style>
</head>
<body>
<div class="wrap">
  <div class="top"><h1>دانلودر ویدیو</h1><button class="ghost" id="themeBtn" onclick="toggleTheme()">حالت تیره</button></div>
  <p class="sub">لینک هر صفحه‌ای که ویدیو، فیلم یا عکس داره رو بذار؛ از یوتیوب و اینستاگرام تا هر سایت دیگه‌ای</p>
  <div class="box">
    <div class="inputwrap"><input id="url" type="url" placeholder="https://..." oninput="toggleClear()"><button class="clear" id="clearBtn" onclick="clearUrl()" title="پاک کردن" style="display:none">×</button></div>
    <button id="go" onclick="resolve()">دریافت لینک دانلود</button>
    <button class="ghost" onclick="pasteLink()">چسباندن از حافظه موقت</button>
  </div>
  <div class="msg" id="msg"></div>
  <div id="result"></div>
  <div class="chips">
    <span class="chip">یوتیوب</span>
    <span class="chip">اینستاگرام</span>
    <span class="chip">تیک‌تاک</span>
    <span class="chip">آپارات</span>
    <span class="chip">توییتر</span>
    <span class="chip">فیسبوک</span>
    <span class="chip">ویمیو</span>
    <span class="chip">دیلی‌موشن</span>
    <span class="chip">ساندکلاود</span>
    <span class="chip">پینترست</span>
    <span class="chip">+ صدها سایت دیگر با موتور yt-dlp</span>
  </div>
  <div class="how">
    <h3>این دانلودر چطور کار می‌کند؟</h3>
    <ol>
      <li>لینک صفحه‌ای که ویدیو، فیلم یا عکس دارد را وارد کنید.</li>
      <li>روی «دریافت لینک دانلود» بزنید.</li>
      <li>کیفیت موردنظرتان را انتخاب کنید و دانلود کنید.</li>
    </ol>
  </div>
  <div class="hist">
    <h3>تاریخچه</h3>
    <div id="hist"></div>
  </div>
  <div class="srv" id="srvinfo" style="display:none"></div>
</div>
<script>
window.addEventListener('error', function(e) { var m = document.getElementById('msg'); if (m) m.textContent = 'خطای صفحه: ' + (e.message || 'نامشخص'); });
let hist = [];
try { hist = JSON.parse(localStorage.getItem('dl-hist') || '[]') || []; } catch (e) { hist = []; }
function saveHist(title, url) {
  hist.unshift({ title, url, at: new Date().toLocaleString('fa-IR') });
  try { localStorage.setItem('dl-hist', JSON.stringify(hist.slice(0, 20))); } catch (e) {}
  renderHist();
}
function delHist(i) { hist.splice(i, 1); try { localStorage.setItem('dl-hist', JSON.stringify(hist)); } catch (e) {} renderHist(); }
function renderHist() {
  document.getElementById('hist').innerHTML = hist.map((h, i) =>
    '<div class="hist-item"><span>' + h.title + '</span><span>' + h.at + ' <button onclick="delHist(' + i + ')">حذف</button></span></div>'
  ).join('') || '<div style="color:#5b6156;font-size:13px">هنوز لینکی وارد نکرده‌اید...</div>';
}
renderHist();
fetch('/api/ip').then(r => r.json()).then(d => {
  if (d.ip) {
    const el = document.getElementById('srvinfo');
    el.style.display = '';
    el.textContent = 'آی‌پی سرور: ' + d.ip + (d.country ? ' (' + d.country + (d.region ? '، ' + d.region : '') + ')' : '');
  }
}).catch(() => {});
function applyTheme(dark) {
  document.body.classList.toggle('dark', !!dark);
  document.getElementById('themeBtn').textContent = dark ? 'حالت روشن' : 'حالت تیره';
}
let savedTheme = '';
try { savedTheme = localStorage.getItem('dl-theme') || ''; } catch (e) { savedTheme = ''; }
applyTheme(savedTheme === 'dark');
function toggleTheme() {
  const dark = !document.body.classList.contains('dark');
  applyTheme(dark);
  try { localStorage.setItem('dl-theme', dark ? 'dark' : 'light'); } catch (e) {}
}
function closeCard() { document.getElementById('result').innerHTML = ''; }
function toggleClear() { document.getElementById('clearBtn').style.display = document.getElementById('url').value ? '' : 'none'; }
function clearUrl() { document.getElementById('url').value = ''; toggleClear(); document.getElementById('url').focus(); }
toggleClear();
async function pasteLink() {
  const msg = document.getElementById('msg');
  try {
    const t = await navigator.clipboard.readText();
    if (t) { document.getElementById('url').value = t.trim(); msg.textContent = ''; toggleClear(); }
    else { msg.textContent = 'حافظه موقت خالی است'; }
  } catch (e) { msg.textContent = 'دسترسی به حافظه موقت ممکن نیست؛ لینک را دستی بچسبانید'; }
}
async function resolve() {
  const url = document.getElementById('url').value.trim();
  const msg = document.getElementById('msg');
  const result = document.getElementById('result');
  if (!url) { msg.textContent = 'اول لینک را وارد کنید'; return; }
  msg.textContent = 'در حال بررسی لینک…';
  result.innerHTML = '';
  document.getElementById('go').disabled = true;
  try {
    const r = await fetch('/api/resolve', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url }) });
    const d = await r.json();
    if (!d.ok) { msg.textContent = 'نشد: ' + d.error; return; }
    msg.textContent = '';
    saveHist(d.title, url);
    const fmts = (d.formats || []).map(f => {
      const dl = f.direct_url
        ? ('/api/download?url=' + encodeURIComponent(url) + '&format_id=direct&file=' + encodeURIComponent(f.direct_url) + '&title=' + encodeURIComponent(d.title))
        : ('/api/download?url=' + encodeURIComponent(url) + '&format_id=' + encodeURIComponent(f.format_id) + '&title=' + encodeURIComponent(d.title));
      const size = f.filesize ? ' — ' + (f.size_approx ? 'حدود ' : '') + (f.filesize / 1048576).toFixed(1) + ' مگابایت' : ' — حجم نامشخص';
      return '<div class="fmt"><span>' + f.label + size + '</span><a href="' + dl + '" download>دانلود</a></div>';
    }).join('');
    result.innerHTML = '<div class="card"><button class="x" onclick="closeCard()" title="بستن">×</button>' + (d.thumbnail ? '<img src="' + d.thumbnail + '" onerror="this.remove()">' : '') + '<h2>' + d.title + '</h2>' + (fmts || '<p>فرمتی پیدا نشد</p>') + '</div>';
  } catch (e) {
    msg.textContent = 'خطا در ارتباط با سرور';
  } finally {
    document.getElementById('go').disabled = false;
  }
}
document.getElementById('url').addEventListener('keydown', e => { if (e.key === 'Enter') resolve(); });
</script>
</body>
</html>'''

DIRECT_EXTS = (".mp4", ".webm", ".mkv", ".mov", ".mp3", ".m4a", ".ogg", ".wav",
               ".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".bmp")
MAX_FORMATS = 8
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"}


def safe_name(text, fallback="video"):
    text = unicodedata.normalize("NFKD", text or fallback)
    text = "".join(c for c in text if c.isalnum() or c in (" ", "-", "_", "."))
    return (text.strip() or fallback)[:80]


def is_direct_media(url):
    return url.split("?", 1)[0].lower().endswith(DIRECT_EXTS)


def head_size(url, referer=None, timeout=10):
    """حجم فایل مستقیم را با HEAD می‌خواند؛ اگر نشد None."""
    try:
        headers = dict(UA)
        if referer:
            headers["Referer"] = referer
        req = urllib.request.Request(url, headers=headers, method="HEAD")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            n = r.headers.get("Content-Length")
            return int(n) if n else None
    except Exception:
        return None


def is_youtube(url):
    u = url.lower()
    return "youtube.com" in u or "youtu.be" in u


def ytdlp_attempts(url):
    """دستورهای yt-dlp برای امتحان کردن، به ترتیب — برای یوتیوب چند راه را پشت سر هم می‌زند."""
    base = [sys.executable, "-m", "yt_dlp", "--no-playlist", "--socket-timeout", "30", "--no-warnings"]
    if PLUGIN_DIR:
        base += ["--plugin-dirs", PLUGIN_DIR]
    if not is_youtube(url):
        return [base]
    attempts = [
        base + ["--extractor-args", "youtube:player_skip=webpage"],
        base + ["--extractor-args", "youtube:player_client=android_vr,web_embedded;player_skip=webpage"],
    ]
    if PLUGIN_DIR:
        attempts.append(base + ["--extractor-args", "youtube:player_client=mweb,web;player_skip=webpage"])
    if HAS_COOKIES:
        attempts.append(base + ["--extractor-args", "youtube:player_skip=webpage", "--cookies", COOKIES_PATH])
    return attempts[:4]


def run_ytdlp_json(url):
    last_err = "خطا در yt-dlp"
    for i, args in enumerate(ytdlp_attempts(url)):
        cmd = args + ["--dump-single-json", url]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            last_err = "وقت استخراج تمام شد"
            continue
        if r.returncode == 0:
            print(f"[yt-dlp] attempt {i + 1} ok", flush=True)
            return json.loads(r.stdout)
        err = (r.stderr or r.stdout or "خطا در yt-dlp").strip()
        last_err = err.splitlines()[-1][:300] if err else "خطا در yt-dlp"
        print(f"[yt-dlp] attempt {i + 1} failed: {last_err}", flush=True)
    raise RuntimeError(last_err)


def pick_formats(info):
    """بهترین فرمت‌ها: ویدیوی ترکیبی، فقط ویدیو، و صدا — با کیفیت و حجم."""
    out, seen = [], set()
    for f in info.get("formats") or []:
        if not f.get("url") or f.get("ext") not in ("mp4", "webm", "mkv", "m4a", "mp3"):
            continue
        key = (f.get("ext"), f.get("height"), f.get("fps"), f.get("abr"))
        if key in seen:
            continue
        seen.add(key)
        out.append(f)
    combined = [f for f in out if f.get("vcodec") != "none" and f.get("acodec") != "none"]
    video_only = [f for f in out if f.get("vcodec") != "none" and f.get("acodec") == "none"]
    audio_only = [f for f in out if f.get("vcodec") == "none" and f.get("acodec") != "none"]
    combined.sort(key=lambda f: (f.get("height") or 0, f.get("filesize") or f.get("filesize_approx") or 0), reverse=True)
    video_only.sort(key=lambda f: (f.get("height") or 0, f.get("filesize") or f.get("filesize_approx") or 0), reverse=True)
    audio_only.sort(key=lambda f: (f.get("abr") or 0, f.get("filesize") or f.get("filesize_approx") or 0), reverse=True)
    chosen = (combined + video_only)[:6] + audio_only[:2]
    out = []
    for f in chosen[:MAX_FORMATS]:
        d = fmt_label(f, info.get("duration"))
        if not d.get("filesize") and f.get("url"):
            s = head_size(f["url"], referer=info.get("webpage_url"), timeout=5)
            if s:
                d["filesize"] = s
        out.append(d)
    return out


def fmt_label(f, duration=None):
    ext = (f.get("ext") or "").upper()
    size = f.get("filesize") or f.get("filesize_approx")
    approx = False
    if not size and f.get("tbr") and duration:
        size = int(f["tbr"] * 1000 * duration / 8)
        approx = True
    if f.get("vcodec") == "none":
        abr = f.get("abr")
        label = "صدا " + ext + (f" {abr:.0f} کیلوبیت" if abr else "")
    else:
        h = f.get("height")
        fps = f.get("fps")
        q = f"{h}p" if h else (f.get("format_note") or ext)
        if fps and fps > 30:
            q += f"{fps:.0f}"
        label = f"ویدیو {ext} {q}"
    return {
        "format_id": f.get("format_id"),
        "ext": f.get("ext"),
        "label": label,
        "height": f.get("height"),
        "filesize": size,
        "size_approx": approx,
        "direct_url": f.get("url"),
    }


def scrape_page_media(url):
    """Fallback برای سایت‌هایی که yt-dlp نمی‌شناسد: لینک مستقیم ویدیو و عکس را از خود صفحه درمی‌آورد."""
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as resp:
        if "text/html" not in resp.headers.get("Content-Type", ""):
            return "", []
        page = resp.read(2000000).decode("utf-8", "ignore")
    title_m = re.search(r"<title[^>]*>(.*?)</title>", page, re.I | re.S)
    title = html.unescape(title_m.group(1)).strip() if title_m else ""
    found = []

    def add(u, label):
        if not u:
            return
        u = html.unescape(u).strip()
        if u.startswith("//"):
            u = "https:" + u
        u = urljoin(url, u)
        if not u.startswith(("http://", "https://")):
            return
        if label == "ویدیو از صفحه" and not u.split("?", 1)[0].lower().endswith((".mp4", ".webm", ".mov", ".mkv", ".m3u8")):
            return
        if any(f["direct_url"] == u for f in found):
            return
        ext = u.split("?", 1)[0].rsplit(".", 1)[-1].lower() if "." in u.split("?", 1)[0].rsplit("/", 1)[-1] else ""
        found.append({"format_id": "direct", "ext": ext, "label": label,
                      "height": None, "filesize": None, "direct_url": u})

    for pat in (r'<meta[^>]+(?:property|name)=["\'](?:og:video(?::secure_url)?|og:video:url|twitter:player:stream)["\'][^>]+content=["\']([^"\']+)["\']',
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:video(?::secure_url)?|og:video:url|twitter:player:stream)["\']'):
        for m in re.finditer(pat, page, re.I):
            add(m.group(1), "ویدیو از صفحه")
    for m in re.finditer(r'<(?:video|source)[^>]+src=["\']([^"\']+)["\']', page, re.I):
        add(m.group(1), "ویدیو از صفحه")
    for pat in (r'<meta[^>]+(?:property|name)=["\'](?:og:image(?::secure_url)?|twitter:image(?::src)?)["\'][^>]+content=["\']([^"\']+)["\']',
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image(?::secure_url)?|twitter:image(?::src)?)["\']'):
        for m in re.finditer(pat, page, re.I):
            add(m.group(1), "عکس از صفحه")
    return title, found[:12]


@app.route("/")
def index():
    return INDEX_HTML


@app.route("/api/ip")
def server_ip():
    """آی‌پی خروجی و کشور سرور — برای اینکه معلوم شود سرور از کدام کشور دیده می‌شود."""
    info = {"ip": None, "country": None, "region": None, "city": None, "isp": None}
    try:
        req = urllib.request.Request("https://api.ipify.org?format=json", headers=UA)
        with urllib.request.urlopen(req, timeout=10) as r:
            info["ip"] = json.loads(r.read().decode("utf-8", "ignore")).get("ip")
    except Exception:
        pass
    if info["ip"]:
        try:
            req = urllib.request.Request(f"http://ip-api.com/json/{info['ip']}?fields=status,country,regionName,city,isp,query", headers=UA)
            with urllib.request.urlopen(req, timeout=10) as r:
                g = json.loads(r.read().decode("utf-8", "ignore"))
                if g.get("status") == "success":
                    info.update({"country": g.get("country"), "region": g.get("regionName"), "city": g.get("city"), "isp": g.get("isp")})
        except Exception:
            pass
    return jsonify(info)


@app.route("/api/resolve", methods=["POST"])
def resolve():
    data = request.get_json(force=True, silent=True) or {}
    url = (data.get("url") or "").strip()
    if not url.startswith(("http://", "https://")):
        return jsonify({"ok": False, "error": "لینک معتبر نیست"}), 400
    try:
        if is_direct_media(url):
            name = safe_name(os.path.basename(url.split("?", 1)[0]).rsplit(".", 1)[0])
            return jsonify({
                "ok": True,
                "title": name,
                "formats": [{
                    "format_id": "direct", "ext": url.split("?", 1)[0].rsplit(".", 1)[-1],
                    "label": "فایل مستقیم", "height": None,
                    "filesize": head_size(url), "direct_url": url,
                }],
            })
        try:
            info = run_ytdlp_json(url)
            formats = pick_formats(info)
            if formats:
                return jsonify({
                    "ok": True,
                    "title": info.get("title") or "ویدیو",
                    "thumbnail": info.get("thumbnail"),
                    "duration": info.get("duration"),
                    "formats": formats,
                })
        except Exception:
            if is_youtube(url):
                return jsonify({"ok": False, "error": "یوتیوب این سرور را ربات تشخیص داده و لینک یوتیوب فعلاً از اینجا باز نمی‌شود. این مشکل از سرور است نه از لینک؛ می‌توانید دوباره امتحان کنید یا ویدیو را روی دستگاه خودتان دانلود کنید."}), 200
            pass
        # سایت‌هایی که yt-dlp نمی‌شناسد: مستقیم از خود صفحه لینک دربیاور
        page_title, scraped = scrape_page_media(url)
        if scraped:
            thumb = next((f["direct_url"] for f in scraped if f["label"] == "عکس از صفحه"), None)
            return jsonify({
                "ok": True,
                "title": page_title or "محتوا",
                "thumbnail": thumb,
                "formats": scraped,
            })
        return jsonify({"ok": False, "error": "از این صفحه چیزی پیدا نشد — شاید نیاز به ورود داره یا محتوا محافظت‌شده‌ست"}), 200
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 200


def proxy_file(target, referer=None):
    """فایل مستقیم را از سرور می‌گیرد و به‌صورت دانلود به کاربر می‌دهد."""
    base = target.split("?", 1)[0]
    stem = safe_name(os.path.basename(base).rsplit(".", 1)[0] if "." in os.path.basename(base) else "file")
    ext = base.rsplit(".", 1)[-1].lower() if "." in os.path.basename(base) else "bin"
    path = os.path.join(TMP, f"{stem}.{ext}")
    headers = dict(UA)
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(target, headers=headers)
    with urllib.request.urlopen(req, timeout=300) as r:
        ct = r.headers.get("Content-Type", "")
        if ct.startswith("text/html"):
            raise RuntimeError("سرور به‌جای فایل، صفحه وب برگرداند")
        with open(path, "wb") as f:
            shutil.copyfileobj(r, f, length=1024 * 256)
    return send_file(path, as_attachment=True, download_name=os.path.basename(path))


@app.route("/api/download")
def download():
    url = (request.args.get("url") or "").strip()
    fmt = (request.args.get("format_id") or "best").strip()
    file_url = (request.args.get("file") or "").strip()
    if not url.startswith(("http://", "https://")):
        return "لینک معتبر نیست", 400
    if fmt == "direct":
        target = file_url if file_url.startswith(("http://", "https://")) else url
        if not is_direct_media(target):
            return "فایل مستقیم نیست", 400
        try:
            return proxy_file(target, referer=url)
        except Exception as e:
            # لینک مستقیم (مثلاً امضادار) منقضی شده باشد: صفحه را دوباره بخوان و لینک تازه بگیر
            try:
                _, fresh = scrape_page_media(url)
                videos = [f for f in fresh if f["label"] == "ویدیو از صفحه" and is_direct_media(f["direct_url"]) and f["direct_url"] != target]
                if videos:
                    return proxy_file(videos[0]["direct_url"], referer=url)
            except Exception:
                pass
            return "دانلود نشد: " + str(e)[:200], 502
    if is_direct_media(url):
        try:
            return proxy_file(url)
        except Exception as e:
            return "دانلود نشد: " + str(e)[:200], 502
    title = safe_name(request.args.get("title") or "video")
    out = os.path.join(TMP, f"{title}.%(ext)s")
    ok = False
    last_err = ""
    for args in ytdlp_attempts(url):
        cmd = args + ["-f", fmt, "-o", out, url]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if r.returncode == 0:
            ok = True
            break
        err = (r.stderr or r.stdout or "خطا در دانلود").strip()
        last_err = err.splitlines()[-1][:300] if err else ""
    if not ok:
        if is_youtube(url):
            return "دانلود نشد: یوتیوب این سرور را ربات تشخیص داده و فعلاً از اینجا باز نمی‌شود.", 502
        return "دانلود نشد: " + last_err, 502
    # فایل ساخته‌شده را پیدا کن
    made = [f for f in os.listdir(TMP) if f.startswith(title + ".")]
    if not made:
        return "فایل ساخته نشد", 502
    path = os.path.join(TMP, sorted(made)[-1])
    return send_file(path, as_attachment=True, download_name=os.path.basename(path))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
