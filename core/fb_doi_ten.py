"""Fanpage đổi tên trên Facebook: app nhận Trang theo MÃ (không đổi), thấy tên mới thì tự đổi theo ở mọi chỗ.

Không đụng video: thư mục tên cũ còn video chờ đăng thì vẫn dùng tiếp. Thư mục tên cũ rỗng (không còn file nào) thì xoá cho khỏi lặp."""
from pathlib import Path

from . import db
from .config import FOLDER_TODO, VIDEO_EXTS, save_settings


def ten_moi(S) -> dict:
    """{mã Trang: tên hiện tại} theo lần đọc của các nick; nhiều nick cùng thấy 1 Trang thì lấy lần đọc mới nhất."""
    from . import fb_nick
    luc = {}
    for n in fb_nick.nicks(S):
        f = fb_nick.OUT_DIR / fb_nick.slug(n["name"]) / "ket_qua.json"  # chỉ đổi khi «Đọc thử» đủ
        t = f.stat().st_mtime if f.exists() else 0
        ov = fb_nick.overview(n["name"])
        ds = [(ov.get("trang_id"), (ov.get("trang_fanpage") or {}).get("page"))]
        ds += [(x.get("id"), (x.get("trang_fanpage") or {}).get("page")) for x in ov.get("trang_khac") or []]
        for ma, ten in ds:
            if ma and ten and t >= luc.get(str(ma), (0, ""))[0]:
                luc[str(ma)] = (t, " ".join(ten.split()))
    return {k: v[1] for k, v in luc.items()}


def _doi_viec(pf, cu, moi):
    with db.conn() as c:
        c.execute("UPDATE jobs SET channel=? WHERE platform=? AND channel=?", (moi, pf, cu))
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='kho_dich'").fetchone():
            c.execute("UPDATE OR IGNORE kho_dich SET name=? WHERE pf=? AND name=?", (moi, pf, cu))
            c.execute("DELETE FROM kho_dich WHERE pf=? AND name=?", (pf, cu))


def _con_video(d: Path) -> bool:
    try:
        return any(p.is_file() and p.suffix.lower() in VIDEO_EXTS for p in d.iterdir())
    except OSError:
        return False


def _xoa_rong(S, cu):
    """Xoá thư mục FACEBOOK/<TÊN CŨ> nếu bên trong không còn file nào và không nick / Trang nào dùng."""
    from . import fbq, thu_muc
    d = fbq.goc_mac_dinh(cu, S.get("root_folder") or "")
    try:
        dung = {str(thu_muc.fb_dir(S, n)).lower() for n in thu_muc.ten_facebook(S)}
        dung |= {str(x.get("folder") or "").lower() for x in (S.get("vq_acc") or []) + (S.get("facebook_pages") or [])}
        if not d or not Path(d).is_dir() or str(d).lower() in dung:
            return
        ds = sorted(Path(d).rglob("*"))
        if any(not x.is_dir() for x in ds):
            return
        for x in reversed(ds):
            x.rmdir()  # rmdir chỉ xoá được thư mục rỗng
        Path(d).rmdir()
    except OSError:
        pass


def dong_bo(S) -> list:
    """Đổi tên theo Facebook. Trả về [(tên cũ, tên mới)]. Không có gì đổi thì không ghi cài đặt."""
    from . import fbq, vq
    ten, ra, luu = ten_moi(S), [], False
    if not ten:
        return ra
    for p in S.get("facebook_pages") or []:  # Trang có mã kết nối
        moi, cu = ten.get(str(p.get("page_id") or "")), p.get("name")
        if not (moi and cu) or moi == cu or any(o is not p and o.get("name") == moi for o in S["facebook_pages"]):
            continue
        goc = fbq.base(p)
        if goc and not (p.get("folder") or "").strip() and _con_video(Path(goc) / FOLDER_TODO):
            p["folder"] = str(goc)  # thư mục tên cũ còn video chờ: dùng tiếp
        p["name"] = moi
        _doi_viec("facebook", cu, moi)
        from . import nguon_khac
        nguon_khac.doi_ten("facebook", cu, moi)
        ra.append((cu, moi))
        luu = True
    for a in list(S.get("vq_acc") or []):  # Trang đăng bằng trình duyệt
        if a.get("pf") != "fbpage":
            continue
        moi, cu = ten.get(str(a.get("asset") or "")), a.get("name")
        if not (moi and cu) or moi == cu:
            continue
        if not (a.get("folder") or "").strip():
            d = vq.folder(S, dict(a, nguon="rieng"), FOLDER_TODO)
            if _con_video(d):  # thư mục tên cũ còn video chờ: dùng tiếp, không chuyển file
                a["folder"] = str(d.parent)
        b = vq.acc(S, "fbpage", moi)
        if b is not None:  # đã có mục tên mới: gộp việc sang, bỏ mục tên cũ
            if a.get("folder") and not (b.get("folder") or "").strip():
                b["folder"] = a["folder"]
            S["vq_acc"].remove(a)
        else:
            a["name"] = moi
        _doi_viec("fbpage", cu, moi)
        if (cu, moi) not in ra:
            ra.append((cu, moi))
        luu = True
    if luu:
        save_settings(S)
        for cu, _ in ra:
            _xoa_rong(S, cu)
    return ra
