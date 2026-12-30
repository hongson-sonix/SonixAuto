"""«Nguồn khác» cho kênh TikTok và Trang Facebook đăng qua API (Shopee, YouTube, Facebook đăng tay: xem core/vq.py, cùng cách làm).

Thư mục gốc CHƯA UP app tạo là cố định. Nguồn khác = 1 thư mục trên máy bác tự trỏ, dùng thay CHƯA UP: không chuyển, không xoá file,
nhớ video đã đăng / lỗi / bỏ. Xoá đường dẫn thì quay về CHƯA UP. Lưu trong sonix.db để giao diện và bộ đăng cùng ghi không đè nhau.
loai = "tiktok" | "facebook"."""
import re
import time
from pathlib import Path

from . import db
from .config import FOLDER_TODO, VIDEO_EXTS


def _bang(c):
    c.execute("CREATE TABLE IF NOT EXISTS nguon_khac (loai TEXT, ten TEXT, thu_muc TEXT, tu_video TEXT DEFAULT '', PRIMARY KEY (loai, ten))")
    # nhom: 'tm' = thư mục từng làm nguồn khác (video duyệt từ đó không bao giờ bị chuyển), 'xong' = video đã đăng / lỗi / bỏ
    c.execute("CREATE TABLE IF NOT EXISTS nguon_khac_nho (loai TEXT, ten TEXT, nhom TEXT, gia_tri TEXT, PRIMARY KEY (loai, ten, nhom, gia_tri))")


def _chuan(d) -> str:
    return str(d).rstrip("\\/").lower()


def lay(loai, ten) -> tuple:
    """(thư mục nguồn khác hoặc None, «bắt đầu từ video»)."""
    with db.conn() as c:
        _bang(c)
        r = c.execute("SELECT thu_muc, tu_video FROM nguon_khac WHERE loai=? AND ten=?", (loai, ten)).fetchone()
    return (Path(r[0]), r[1] or "") if r and r[0] else (None, "")


def dat(loai, ten, f, goc=None) -> bool:
    """Đặt nguồn khác. Trỏ vào thư mục gốc / CHƯA UP của chính kênh thì coi như không dùng nguồn khác."""
    f = str(f or "").strip().strip('"')
    if not f:
        return False
    if goc and _chuan(f) in (_chuan(goc), _chuan(Path(goc) / FOLDER_TODO)):
        bo(loai, ten)
        return True
    cu, tu = lay(loai, ten)
    with db.conn() as c:
        _bang(c)
        c.execute("INSERT OR REPLACE INTO nguon_khac VALUES (?,?,?,?)", (loai, ten, f, tu if cu and _chuan(cu) == _chuan(f) else ""))
        c.execute("INSERT OR IGNORE INTO nguon_khac_nho VALUES (?,?,'tm',?)", (loai, ten, _chuan(f)))
    return True


def dat_tu(loai, ten, tu):
    with db.conn() as c:
        _bang(c)
        c.execute("UPDATE nguon_khac SET tu_video=? WHERE loai=? AND ten=?", (tu or "", loai, ten))


def bo(loai, ten):
    """Xoá đường dẫn: lần sau lấy từ CHƯA UP. Việc đã duyệt / đã lên lịch và phần nhớ để nguyên."""
    with db.conn() as c:
        _bang(c)
        c.execute("DELETE FROM nguon_khac WHERE loai=? AND ten=?", (loai, ten))


def doi_ten(loai, cu, moi):
    with db.conn() as c:
        _bang(c)
        for b in ("nguon_khac", "nguon_khac_nho"):
            c.execute(f"UPDATE OR IGNORE {b} SET ten=? WHERE loai=? AND ten=?", (moi, loai, cu))


def _nho(loai, ten, nhom) -> set:
    with db.conn() as c:
        _bang(c)
        return {r[0] for r in c.execute("SELECT gia_tri FROM nguon_khac_nho WHERE loai=? AND ten=? AND nhom=?", (loai, ten, nhom))}


def ma(p) -> str:
    """Nhận ra video bằng tên + dung lượng (đổi chỗ file vẫn nhận ra)."""
    p = Path(p)
    try:
        return f"{p.name.lower()}|{p.stat().st_size}"
    except OSError:
        return p.name.lower()


def giu_nguyen(loai, ten, path) -> bool:
    """Video nằm trong thư mục đang / từng làm nguồn khác của kênh: file gốc của bác, không được chuyển (kể cả đã xoá đường dẫn)."""
    return _chuan(Path(path).parent) in _nho(loai, ten, "tm")


def nho_xong(loai, ten, path, xong=True):
    """Ghi nhớ video đã đăng / lỗi / bỏ. xong=False: bỏ nhớ (bài bị xoá trên mạng, cần đăng lại)."""
    with db.conn() as c:
        _bang(c)
        c.execute("INSERT OR IGNORE INTO nguon_khac_nho VALUES (?,?,'xong',?)" if xong else
                  "DELETE FROM nguon_khac_nho WHERE loai=? AND ten=? AND nhom='xong' AND gia_tri=?", (loai, ten, ma(path)))


def _natural(p: Path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.stem)]


def ds(d) -> list:
    """Mọi video nằm thẳng trong thư mục, xếp theo số trong tên."""
    try:
        return sorted([p for p in Path(d).iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS], key=_natural)
    except OSError:
        return []


def video_moi(loai, ten, min_age=20) -> list:
    """Video trong nguồn khác chưa đăng, chưa vào hàng chờ của kênh này."""
    d, tu = lay(loai, ten)
    if d is None:
        return []
    v = ds(d)
    names = [p.name for p in v]
    if tu in names:
        v = v[names.index(tu):]
    xong = _nho(loai, ten, "xong")
    pf = ("facebook", "fbpage") if loai == "facebook" else (loai, loai)
    with db.conn() as c:
        co = db.DuongDan(r[0] for r in c.execute("SELECT video_path FROM jobs WHERE platform IN (?,?) AND channel=?", (*pf, ten)))
    out, now = [], time.time()
    for p in v:
        try:
            if str(p) in co or now - p.stat().st_mtime < min_age or ma(p) in xong:
                continue
        except OSError:
            continue
        out.append(p)
    return out
