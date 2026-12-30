"""Ảnh đại diện thật của nick và Fanpage, lưu ở data/avatar để hiện trên thẻ cho dễ nhận.

Trang: Facebook cho lấy công khai theo mã Trang, không cần đăng nhập. Nick: lấy kèm lúc app đọc Facebook (không mở thêm trang)."""
import base64
import io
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


def cap_nhat_trang(ds) -> int:
    """ds: [(tên Trang, mã Trang)]. Lấy ảnh còn thiếu hoặc đã cũ, chạy song song."""
    from concurrent.futures import ThreadPoolExecutor
    can = [(t, str(m)) for t, m in dict(ds).items() if str(m or "").isdigit() and _cu(tep("trang", t)) and time.time() - _thu.get(t, 0) > 1800]
    if not can:
        return 0
    for t, _ in can:
        _thu[t] = time.time()
    with ThreadPoolExecutor(8) as ex:
        return sum(ex.map(lambda x: _lay_trang(*x), can))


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


def nick_net(page, nick) -> bool:
    """Trang cá nhân của nick đang mở: lấy ảnh bản to cho nét (ảnh ở góc phải chỉ 40 điểm ảnh)."""
    from PIL import Image
    f = tep("nick", nick)
    try:
        if not _cu(f):
            with Image.open(f) as im:
                if im.width >= 100:
                    return False
        u = page.evaluate(JS_TO)
    except Exception:
        return False
    return bool(u) and luu("nick", nick, u)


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
