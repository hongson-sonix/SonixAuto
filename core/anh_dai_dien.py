"""Ảnh đại diện thật của nick, Fanpage, kênh TikTok, YouTube, Shopee, lưu ở data/avatar để hiện trên thẻ cho dễ nhận.

Trang: Facebook cho lấy công khai theo mã Trang, không cần đăng nhập. Nick: lấy lúc đăng nhập và lúc app đọc Facebook.
TikTok, YouTube: lấy công khai theo @tên / mã kênh. Shopee: lấy kèm lúc đăng nhập và lúc đăng video.
Mọi nền tảng: vừa đăng nhập xong là lấy ảnh ngay (khi_dang_nhap). Thêm nền tảng mới thì gọi hàm này."""
import base64
import html
import io
import json
import re
import time

from .config import DATA_DIR, slug

DIR = DATA_DIR / "avatar"
HAN = 7 * 86400  # 7 ngày lấy lại 1 lần, phòng khi bác đổi ảnh
_thu = {}  # tên -> lần thử gần nhất (lỗi mạng thì 30 phút sau mới thử lại, không làm chậm màn hình)
_nho = {}

# Ảnh trên trang facebook.com đang mở: góc phải là ảnh của nick, «Ảnh đại diện của X» là ảnh Trang trong danh sách Trang
JS = """() => { const nick = [], trang = {};
  for (const e of document.querySelectorAll('svg image')) {
    const u = e.getAttribute('xlink:href') || e.getAttribute('href') || ''; if (!u.startsWith('http')) continue;
    const l = (e.closest('svg').getAttribute('aria-label') || '').trim(), a = e.closest('a');
    const m = ((a && a.getAttribute('aria-label')) || '').match(/^Ảnh đại diện của (.+)$/);
    if (l === 'Trang cá nhân của bạn') nick.push(u); else if (m) trang[m[1].trim()] = u;
  }
  return {nick: nick[0] || '', trang}; }"""


def tep(loai, ten):
    return DIR / f"{loai}_{slug(ten)}.jpg"


def _cu(f) -> bool:
    try:
        return time.time() - f.stat().st_mtime > HAN
    except OSError:
        return True


def luu(loai, ten, url) -> bool:
    """Tải ảnh về, thu nhỏ 160px. loai: nick | trang."""
    import requests
    from PIL import Image
    try:
        r = requests.get(url, timeout=6)
        r.raise_for_status()
        im = Image.open(io.BytesIO(r.content)).convert("RGB")
        im.thumbnail((160, 160))
        f = tep(loai, ten)
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        im.save(tmp, "JPEG", quality=88)
        tmp.replace(f)
        return True
    except Exception:
        return False


def _lay_trang(ten, ma) -> bool:
    import requests
    try:
        d = requests.get(f"https://graph.facebook.com/{ma}/picture", params={"type": "large", "redirect": "false"}, timeout=6).json().get("data") or {}
    except Exception:
        return False
    return bool(d.get("url")) and not d.get("is_silhouette") and luu("trang", ten, d["url"])


_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36",
       "Accept-Language": "vi"}


def _lay_tiktok(ten, ma) -> bool:
    """ma: @tên kênh TikTok (không có @)."""
    import requests
    try:
        t = requests.get(f"https://www.tiktok.com/@{ma}", headers=_UA, timeout=8).text
        m = re.search(r'"uniqueId":"' + re.escape(ma) + r'"[^{}]*?"avatar(?:Larger|Medium)":("[^"]+")', t, re.I)
        return bool(m) and luu("tiktok", ten, json.loads(m.group(1)))
    except Exception:
        return False


def _lay_youtube(ten, ma) -> bool:
    """ma: mã kênh UC..."""
    import requests
    try:
        t = requests.get(f"https://www.youtube.com/channel/{ma}", headers=_UA, timeout=8).text
        m = re.search(r'property="og:image" content="([^"]+)"', t)
        return bool(m) and luu("youtube", ten, html.unescape(m.group(1)))
    except Exception:
        return False


def _cap_nhat(loai, ham, ds) -> int:
    """ds: [(tên, mã)]. Lấy ảnh còn thiếu hoặc đã cũ, chạy song song."""
    from concurrent.futures import ThreadPoolExecutor
    can = [(t, str(m)) for t, m in dict(ds).items() if m and _cu(tep(loai, t)) and time.time() - _thu.get((loai, t), 0) > 1800]
    if not can:
        return 0
    for t, _ in can:
        _thu[(loai, t)] = time.time()
    with ThreadPoolExecutor(8) as ex:
        return sum(ex.map(lambda x: ham(*x), can))


def cap_nhat_trang(ds) -> int:
    return _cap_nhat("trang", _lay_trang, [(t, m) for t, m in ds if str(m or "").isdigit()])


def cap_nhat_tiktok(kenhs) -> int:
    return _cap_nhat("tiktok", _lay_tiktok, [(c["name"], str(c.get("handle") or "").strip().lstrip("@")) for c in kenhs])


def _ma_yt(u) -> str:
    return (re.findall(r"UC[\w-]{22}", str(u or "")) or [""])[0]


def cap_nhat_youtube(accs) -> int:
    return _cap_nhat("youtube", _lay_youtube, [(a["name"], _ma_yt(a.get("url")) or a.get("ma_kenh")) for a in accs])


def tu_shopee(page, ten, moi=False) -> bool:
    """Chrome đang mở Kênh người bán Shopee: lấy ảnh tài khoản ở góc phải."""
    if not moi and not _cu(tep("shopee", ten)):
        return False
    try:
        u = page.evaluate("() => { const e = document.querySelector('img.account-avatar, [class*=\"account\"] img[src*=\"/file/\"]'); return e ? e.src : ''; }")
    except Exception:
        return False
    return bool(u) and luu("shopee", ten, re.sub(r"_tn$", "", u))


def tu_trang_web(page, nick) -> int:
    """Gọi khi Chrome của nick đang mở facebook.com: lưu ảnh nick và ảnh các Trang thấy trên màn hình (chỉ khi thiếu / đã cũ)."""
    try:
        d = page.evaluate(JS)
    except Exception:
        return 0
    n = 0
    if d.get("nick") and not tep("nick", nick).exists():  # đã có thì để trang cá nhân cập nhật bản nét
        n += luu("nick", nick, d["nick"])
    for ten, u in (d.get("trang") or {}).items():
        if _cu(tep("trang", ten)):
            n += luu("trang", ten, u)
    return n


JS_TO = """() => { let to = null, w = 99;
  for (const e of document.querySelectorAll('svg image')) { const r = e.getBoundingClientRect(), u = e.getAttribute('xlink:href') || e.getAttribute('href') || '';
    if (u.startsWith('http') && r.width > w && Math.abs(r.width - r.height) < 3) { w = r.width; to = u; } }
  return to; }"""


def nick_net(page, nick, moi=False) -> bool:
    """Trang cá nhân của nick đang mở: lấy ảnh bản to cho nét (ảnh ở góc phải chỉ 40 điểm ảnh)."""
    from PIL import Image
    f = tep("nick", nick)
    try:
        if not moi and not _cu(f):
            with Image.open(f) as im:
                if im.width >= 100:
                    return False
        u = page.evaluate(JS_TO)
    except Exception:
        return False
    return bool(u) and luu("nick", nick, u)


def khi_dang_nhap(loai, ten, page=None, ma="") -> str:
    """Vừa đăng nhập xong: lấy ảnh ngay, kể cả đã có ảnh (có thể bác đổi sang tài khoản khác). Lỗi thì bỏ qua, không làm hỏng việc đăng nhập.
    Trả về mã kênh YouTube tìm thấy (loại khác: rỗng)."""
    try:
        if loai == "tiktok":
            _lay_tiktok(ten, str(ma or "").strip().lstrip("@")) if ma else None
        elif loai == "youtube":
            for _ in range(10):  # mã kênh đang đăng nhập nằm trong trang YouTube Studio (địa chỉ có khi không ghi mã)
                m = _ma_yt(page.evaluate("() => (window.ytcfg && ytcfg.get('CHANNEL_ID')) || ''")) or _ma_yt(page.url)
                if m:
                    _lay_youtube(ten, m)
                    return m
                time.sleep(1)
        elif loai in ("shopee", "nick"):
            if loai == "nick":
                page.goto("https://www.facebook.com/me", wait_until="domcontentloaded", timeout=30000)
            for _ in range(10):
                if (tu_shopee if loai == "shopee" else nick_net)(page, ten, True):
                    break
                time.sleep(1)
    except Exception:
        pass
    return ""


def uri(loai, ten) -> str:
    """Ảnh dạng nhúng thẳng vào thẻ; chưa có ảnh thì trả về rỗng (thẻ hiện chữ cái đầu)."""
    f = tep(loai, ten)
    try:
        t = f.stat().st_mtime
        if _nho.get(f, ("",))[0] != t:
            _nho[f] = (t, "data:image/jpeg;base64," + base64.b64encode(f.read_bytes()).decode())
        return _nho[f][1]
    except OSError:
        return ""


LOAI = {"fbpage": "trang", "fbnick": "nick", "facebook": "trang"}


def css(loai, tens, pills="") -> str:
    """CSS cho ảnh nhỏ cạnh tên (dùng với chip) và ảnh trên các nút chọn (pills = key của st.pills, tens đúng thứ tự nút)."""
    loai = LOAI.get(loai, loai)
    o = [".sxav{display:inline-block;width:1.7em;height:1.7em;border-radius:50%;background-size:cover;background-position:center;vertical-align:middle;margin-right:.45em}"]
    for i, t in enumerate(tens, 1):
        u = uri(loai, t)
        if u:
            o.append(f".sxav-{loai}-{slug(t)}{{background-image:url({u})}}")
            if pills:
                o.append(f'.st-key-{pills} [data-testid="stButtonGroup"] button:nth-of-type({i})::before{{content:"";width:26px;height:26px;flex:none;'
                         f"border-radius:50%;background:url({u}) center/cover;margin:-3px 8px -3px -6px}}")
    return "<style>" + "".join(o) + "</style>"


def chip(loai, ten) -> str:
    """Ảnh nhỏ đặt trước tên. Chưa có ảnh thì rỗng."""
    loai = LOAI.get(loai, loai)
    return f'<span class="sxav sxav-{loai}-{slug(ten)}"></span>' if tep(loai, ten).exists() else ""
