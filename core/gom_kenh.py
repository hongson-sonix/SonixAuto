"""Sắp xếp thư mục video: kênh TikTok gom vào <thư mục gốc>/TIKTOK/<TÊN KÊNH> (trước nằm thẳng ngoài thư mục gốc), cùng kiểu SHOPEE, YOUTUBE,
FACEBOOK; tên thư mục kênh / nick / Trang in hoa hết. ẢNH BÌA, NHẠC NỀN, KHO VIDEO dùng chung nên để ngoài.
REUP DOUYIN gộp vào KHO VIDEO/REUP DOUYIN.

Chạy lúc mở app, trước khi bộ đăng bật (core/doi_thu_muc.py). Chỉ chuyển trong cùng ổ, không xoá, không chép đè. Thư mục đang bị mở / bận thì
để nguyên, app vẫn dùng chỗ cũ (channels.channel_dir), lần mở sau gom tiếp. Chuyển xong sửa đường dẫn trong hàng chờ và dữ liệu."""
from pathlib import Path

from . import channels, db, nguon_khac, sua_duong_dan
from .config import load_settings, save_settings


def _gop(cu: Path, moi: Path):
    """Thư mục mới đã có sẵn: chuyển từng thứ sang, trùng tên file thì để nguyên ở chỗ cũ."""
    for x in list(cu.iterdir()):
        y = moi / x.name
        if not y.exists():
            x.rename(y)
        elif x.is_dir() and y.is_dir():
            _gop(x, y)
        elif x.name.lower() == "desktop.ini":  # biểu tượng thư mục, app tự tạo lại
            x.unlink()
    if not any(cu.iterdir()):
        cu.rmdir()


def _sua_tung_viec(cu: Path, moi: Path):
    """Mới chuyển được một phần (file đang mở): việc nào file đã sang chỗ mới thì sửa đường dẫn việc đó."""
    s = str(cu)
    with db.conn() as c:
        ds = [r[0] for r in c.execute("SELECT DISTINCT video_path FROM jobs WHERE substr(video_path, 1, ?)=?", (len(s), s))]
    for v in ds:
        if v[len(s):len(s) + 1] in ("\\", "/") and not Path(v).exists():
            m = str(moi) + v[len(s):]
            if Path(m).exists():
                db.rename_video_path(v, m)


def _con_ghi(cu: Path) -> bool:
    """Hàng chờ còn ghi đường dẫn cũ không (lần trước chuyển xong mà máy tắt ngang)."""
    s = str(cu)
    with db.conn() as c:
        return any(r[0][len(s):len(s) + 1] in ("\\", "/") for r in c.execute(
            "SELECT video_path FROM jobs WHERE substr(video_path, 1, ?)=?", (len(s), s)))


def _sua_nguon_khac(cu: Path, moi: Path):
    a, b = str(cu), str(moi)
    with db.conn() as c:
        nguon_khac._bang(c)
        for t, cot, x, y in (("nguon_khac", "thu_muc", a, b), ("nguon_khac_nho", "gia_tri", a.lower(), b.lower())):
            for (v,) in c.execute(f"SELECT DISTINCT {cot} FROM {t}").fetchall():
                if v and v.lower().startswith(a.lower()) and v[len(a):len(a) + 1] in ("", "\\", "/"):
                    c.execute(f"UPDATE OR IGNORE {t} SET {cot}=? WHERE {cot}=?", (y + v[len(x):], v))


def _cung(a: Path, b: Path) -> bool:
    """Cùng 1 thư mục (Windows không phân biệt hoa thường)."""
    try:
        return a.samefile(b)
    except OSError:
        return False


def _mot(cu: Path, moi: Path, log) -> bool:
    """Đưa thư mục cu thành moi, sửa mọi đường dẫn còn ghi cu. Trả về True nếu có đổi."""
    if str(cu) == str(moi):
        return False
    doi = False
    if cu.is_dir():
        try:
            moi.parent.mkdir(exist_ok=True)
            if _cung(cu, moi):  # chỉ khác chữ hoa thường
                if moi.name not in [x.name for x in moi.parent.iterdir()]:
                    cu.rename(moi)
                    doi = True
            elif moi.is_dir():
                _gop(cu, moi)
                doi = True
            else:
                cu.rename(moi)
                doi = True
        except OSError as e:
            log(f"Chưa đổi được {cu} (đang mở ở cửa sổ khác?): {e}")
    if moi.is_dir() and (not cu.is_dir() or _cung(cu, moi)) and (doi or _con_ghi(cu)):
        sua_duong_dan.thay(str(cu), str(moi), log)
        _sua_nguon_khac(cu, moi)
        log(f"Đã sắp xếp {cu} -> {moi}")
        return True
    if moi.is_dir() and cu.is_dir():
        _sua_tung_viec(cu, moi)
    return False


def _sua_ds_phat():
    """Danh sách phát YouTube gắn theo tên thư mục nguồn («Két Nhiều Chuyện» -> «TIKTOK/KÉT NHIỀU CHUYỆN»)."""
    S, doi = load_settings(), False
    kenh = {channels.ten_thu_muc(c.get("name") or "") for c in S.get("channels") or []}
    for a in S.get("vq_acc") or []:
        m = a.get("pl_thu_muc") or {}
        for pl, tm in m.items():
            moi = [f"{channels.TIKTOK}/{str(x).upper()}" if str(x).upper() in kenh else str(x).upper() for x in tm]
            moi = ["KHO VIDEO/REUP DOUYIN" if x == "REUP DOUYIN" else x for x in moi]
            if moi != list(tm):
                m[pl], doi = moi, True
    if doi:
        save_settings(S)


def chay(log=print) -> list:
    """Trả về các thư mục vừa sắp xếp lại."""
    S = load_settings()
    root = (S.get("root_folder") or "").strip()
    if not root or not Path(root).is_dir():
        return []
    db.init_db()
    r, hoa, ra = Path(root), channels.ten_thu_muc, []
    viec = [(r / "REUP DOUYIN", r / "KHO VIDEO" / "REUP DOUYIN")]
    for ch in S.get("channels") or []:  # kênh TikTok nằm ngoài thư mục gốc -> TIKTOK/<TÊN KÊNH>
        ten = (ch.get("name") or "").strip()
        if ten and not channels.ten_dung_rieng(ten):
            viec += [(r / ten, r / channels.TIKTOK / hoa(ten)), (r / channels.TIKTOK / ten, r / channels.TIKTOK / hoa(ten))]
    for a in S.get("vq_acc") or []:
        nhom = {"shopee": "SHOPEE", "youtube": "YOUTUBE"}.get(a.get("pf"), "FACEBOOK")
        if a.get("name"):
            viec.append((r / nhom / a["name"], r / nhom / hoa(a["name"])))
    for nhom in (channels.TIKTOK, "SHOPEE", "YOUTUBE", "FACEBOOK"):  # thư mục có thật trên máy (Trang, nick khác)
        if (r / nhom).is_dir():
            viec += [(x, r / nhom / hoa(x.name)) for x in (r / nhom).iterdir() if x.is_dir()]
    for cu, moi in viec:
        if (str(cu), str(moi)) not in ra and _mot(cu, moi, log):
            ra.append((str(cu), str(moi)))
    _sua_ds_phat()
    return ra
