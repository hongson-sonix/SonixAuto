"""Shopee Video và YouTube Shorts: hàng chờ video giống TikTok (quét video → AI viết nội dung → bác duyệt, xếp giờ → tới giờ tool đăng).

Mỗi tài khoản (1 kênh YouTube, 1 shop Shopee) có 1 hồ sơ Chrome riêng; bác tự đăng nhập, tool không thấy mật khẩu.
Video lấy RIÊNG từ thư mục của tài khoản, hoặc DÙNG CHUNG: chép từ thư mục 1 kênh TikTok (không đụng file gốc của TikTok).

Trạng thái video dùng tên riêng (vq_*) để bộ đăng TikTok / Facebook không đụng vào:
  vq_ai (đang chờ AI) → vq_nhap (chờ duyệt) → vq_cho (đã duyệt, chờ tới giờ) → vq_dang → vq_xong | vq_loi | vq_lo (lỡ giờ)
Cột dùng lại trong bảng jobs: cart_name = tiêu đề YouTube; caption + hashtags = mô tả.
"""
import json
import os
import random
import re
import shutil
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import db


def _vu():
    """video_utils bản mới (app đang chạy có thể còn giữ bản cũ chưa có la_ngang -> nạp lại)."""
    from . import video_utils as vu
    if not hasattr(vu, "doc_truoc"):
        import importlib
        vu = importlib.reload(vu)
    return vu
from .config import DATA_DIR, FOLDER_DONE, FOLDER_ERR, FOLDER_TODO, LOG_DIR, VIDEO_EXTS, load_settings, save_settings, slug

FMT = db.TIME_FMT
PF = {"youtube": {"ten": "YouTube", "ky": "yt_", "login": "https://studio.youtube.com/", "tối_đa": 3},
      "shopee": {"ten": "Shopee", "ky": "sp_", "login": "https://banhang.shopee.vn/", "tối_đa": 3},
      "fbpage": {"ten": "Facebook", "ky": "fbp_", "login": "https://business.facebook.com/", "tối_đa": 3},
      "fbnick": {"ten": "Facebook cá nhân", "ky": "fbn_", "login": "https://www.facebook.com/", "tối_đa": 2}}
DEFAULT_URL = {"youtube": "https://studio.youtube.com/",
               "shopee": "https://banhang.shopee.vn/creator-center/insight/video?is_from_login=true",
               "fbpage": "https://business.facebook.com/latest/home",
               "fbnick": "https://www.facebook.com/reels/create"}
OPEN = ["vq_ai", "vq_nhap", "vq_cho", "vq_dang"]
LABEL = {"vq_ai": "Đang chờ AI viết", "vq_nhap": "Chờ duyệt", "vq_cho": "Đã duyệt, chờ tới giờ", "vq_dang": "Đang đăng",
         "vq_xong": "Đã đăng", "vq_loi": "Lỗi", "vq_lo": "Lỡ giờ (chờ bác chọn)"}
DEBUG_DIR = LOG_DIR / "vq_debug"
QUA_HAN_PHUT = 180  # lỡ giờ quá 3 tiếng thì không đăng muộn


def key(pf, name) -> str:
    """Tên nội bộ của hồ sơ Chrome (khác kênh TikTok và nick Facebook).
    Trang Facebook: dùng Chrome của nick quản lý Trang (đã đăng nhập sẵn), không mở hồ sơ riêng."""
    if pf in ("fbpage", "fbnick"):
        from . import fb_nick
        if pf == "fbnick":
            return fb_nick.key(name)
        a = acc(load_settings(), pf, name) or {}
        if a.get("nick"):
            return fb_nick.key(a["nick"])
    return PF[pf]["ky"] + slug(name)


def nen_tang(pf) -> str:
    """Tên nền tảng cho AI viết nội dung và lọc hashtag."""
    return "facebook" if pf in ("fbpage", "fbnick") else pf


def dam_bao_nick(S, nick) -> dict:
    """Tạo tài khoản «Reels Facebook cá nhân» cho 1 nick (dùng Chrome của nick, thư mục FACEBOOK/<nick>)."""
    a = acc(S, "fbnick", nick)
    if a is None:
        S.setdefault("vq_acc", []).append({"pf": "fbnick", "name": nick, "url": DEFAULT_URL["fbnick"], "nguon": "rieng", "folder": "",
                                          "kenh": "", "giai_doan": ["ĐÃ UP"], "times": "19:30", "per_day": 1,
                                          "logged_in": True, "login_at": "", "nick": nick})
        a = S["vq_acc"][-1]
        save_settings(S)
    return a


def dam_bao_trang(S, name, nick, asset="", page_id="") -> dict:
    """Tạo/cập nhật tài khoản «Trang Facebook đăng bằng trình duyệt» (dùng Chrome của nick quản lý Trang)."""
    a = acc(S, "fbpage", name)
    if a is None:
        S.setdefault("vq_acc", []).append({"pf": "fbpage", "name": name, "url": DEFAULT_URL["fbpage"], "nguon": "rieng", "folder": "",
                                          "kenh": "", "giai_doan": ["ĐÃ UP"], "times": "11:30", "per_day": 2,
                                          "logged_in": True, "login_at": "", "nick": nick, "asset": asset, "page_id": page_id})
        a = S["vq_acc"][-1]
        save_settings(S)
    elif (nick and a.get("nick") != nick) or (asset and a.get("asset") != asset):
        a.update(nick=nick or a.get("nick", ""), asset=asset or a.get("asset", ""), logged_in=True)
        save_settings(S)
    return a


# ---------------- tài khoản ----------------
def accounts(S, pf) -> list:
    return [a for a in S.get("vq_acc", []) if a.get("pf") == pf and a.get("name")]


def acc(S, pf, name):
    return next((a for a in accounts(S, pf) if a["name"] == name), None)


def add_acc(S, pf, name, url="") -> str:
    name = " ".join((name or "").split())
    if not name:
        return "Bác nhập tên tài khoản (tự đặt) rồi bấm Thêm."
    if acc(S, pf, name) or any(key(pf, a["name"]) == key(pf, name) for a in accounts(S, pf)):
        return f"Đã có tài khoản tên «{name}»."
    S.setdefault("vq_acc", []).append({"pf": pf, "name": name, "url": url.strip() or DEFAULT_URL[pf], "nguon": "rieng", "folder": "",
                                      "kenh": "", "giai_doan": ["ĐÃ UP"], "times": "11:30, 19:30", "per_day": PF[pf]["tối_đa"],
                                      "logged_in": False, "login_at": ""})
    a = S["vq_acc"][-1]
    a["folder"] = str(goc(S, a))
    tao_thu_muc(S, a)
    save_settings(S)
    return ""


def set_acc(S, pf, name, **kw):
    a = acc(S, pf, name)
    if a is not None:
        a.update(kw)
        save_settings(S)


def remove_acc(S, pf, name, delete_profile=False):
    S["vq_acc"] = [a for a in S.get("vq_acc", []) if not (a.get("pf") == pf and a.get("name") == name)]
    save_settings(S)
    try:
        from . import chrome_kenh
        chrome_kenh.close_chrome(key(pf, name))
    except Exception:
        pass
    if delete_profile:
        from .config import PROFILES_DIR
        shutil.rmtree(PROFILES_DIR / slug(key(pf, name)), ignore_errors=True)


def goc(S, a) -> Path:
    """Thư mục mặc định của tài khoản, giống TikTok: <thư mục gốc>/SHOPEE|YOUTUBE/<TÊN TÀI KHOẢN> (in hoa)."""
    nhom = "FACEBOOK" if a["pf"] in ("fbpage", "fbnick") else PF[a["pf"]]["ten"].upper()
    from .channels import ten_thu_muc
    return Path(S.get("root_folder") or DATA_DIR) / nhom / ten_thu_muc(a["name"])


def la_ngoai(a) -> bool:
    """Tài khoản lấy video từ 1 thư mục bất kỳ (ổ khác, thư mục cũ...): không chuyển file, tool tự nhớ video đã đăng."""
    return a.get("nguon") == "ngoai" and bool((a.get("thu_muc_ngoai") or "").strip())


def thu_muc_ngoai(a) -> Path:
    return Path((a.get("thu_muc_ngoai") or "").strip().strip('"'))


def kenh_cua_thu_muc(S, f) -> str:
    """Thư mục là thư mục kênh / CHƯA UP của 1 kênh TikTok trong app -> tên kênh, không thì ''."""
    from . import channels
    r = S.get("root_folder") or ""
    x = str(Path(str(f or "").strip() or ".")).lower()
    for c in (S.get("channels") or []) if r else []:
        g = channels.channel_dir(r, c.get("name"))
        if x in (str(g).lower(), str(g / FOLDER_TODO).lower()):
            return c.get("name")
    return ""


def _doi_sang_gom(S, a, k):
    """Nguồn khác trỏ vào CHƯA UP của kênh TikTok: TikTok đăng xong chuyển file sang ĐÃ UP là mất video -> đổi thành gom kênh (theo cả 2 thư mục).
    Video cũ trong ĐÃ UP và video trước «Đăng từ video» trước giờ không lấy thì vẫn không lấy (bác bỏ dấu trong «Bỏ qua» nếu muốn đăng)."""
    from . import channels
    g = channels.channel_dir(S.get("root_folder") or "", k)
    cho = sorted(ds_ngoai(g / FOLDER_TODO), key=_natural)
    ten = [p.name for p in cho]
    tu = a.get("tu_video") or ""
    bo = list(ds_ngoai(g / FOLDER_DONE)) + (cho[:ten.index(tu)] if tu in ten else [])
    if k not in (a.get("kenh_gom") or []):
        co = _known(a["pf"], a["name"])
        set_acc(S, a["pf"], a["name"], kenh_gom=[*(a.get("kenh_gom") or []), k],
                bo_qua=list(dict.fromkeys([*(a.get("bo_qua") or []), *(ma_video(p) for p in bo if str(p) not in co)])))
    bo_nguon_khac(S, a)


def tro_thu_muc(S, a, f) -> bool:
    """Bác đặt «Nguồn khác» = 1 thư mục trên máy: lấy video đúng trong đó, giữ nguyên file, tool nhớ đã đăng tới đâu. Lưu luôn.
    Trỏ vào thư mục gốc / CHƯA UP của chính kênh này thì coi như không dùng nguồn khác."""
    f = str(f or "").strip().strip('"')
    if not f:
        return False
    d, g = Path(f), goc(S, a)
    if d in (g, g / FOLDER_TODO):
        bo_nguon_khac(S, a)
        return True
    k = kenh_cua_thu_muc(S, f)
    if k:
        _doi_sang_gom(S, a, k)
        return True
    kw = {"nguon": "ngoai", "thu_muc_ngoai": f, "folder": str(g)}
    if f != (a.get("thu_muc_ngoai") or ""):
        kw["tu_video"] = ""
    set_acc(S, a["pf"], a["name"], **kw)
    return True


def bo_nguon_khac(S, a):
    """Xoá đường dẫn nguồn khác: lần duyệt sau lấy từ CHƯA UP. Video đã đăng / đã lên lịch / đang chờ duyệt để nguyên; vẫn nhớ video đã đăng."""
    set_acc(S, a["pf"], a["name"], nguon="rieng", thu_muc_ngoai="", tu_video="", folder=str(goc(S, a)))


def ghim_goc(S):
    """Thư mục gốc của mọi tài khoản cố định theo tên (CHƯA UP app tạo sẵn). Máy cũ từng đặt thư mục riêng ở chỗ khác:
    còn video trong đó thì chuyển thành «Nguồn khác» để không mất video, không thì bỏ."""
    r = S.get("root_folder") or ""
    if not r or not Path(r).is_dir():
        return
    for a in list(S.get("vq_acc") or []):
        k = kenh_cua_thu_muc(S, a.get("thu_muc_ngoai")) if a.get("pf") in PF and la_ngoai(a) else ""
        if k:
            _doi_sang_gom(S, a, k)
        if a.get("pf") not in PF or not (a.get("folder") or "").strip():
            continue
        g, b = goc(S, a), folder(S, a, FOLDER_DONE).parent
        if b != g and not la_ngoai(a) and ds_ngoai(b / FOLDER_TODO):
            tro_thu_muc(S, a, str(b / FOLDER_TODO))
        elif a["folder"] != str(g):
            set_acc(S, a["pf"], a["name"], folder=str(g))


def thu_muc_con(d) -> list:
    """Thư mục con có video: [(đường dẫn, số video)]. Dùng khi bác trỏ vào thư mục cha không có video."""
    try:
        ds = [(x, len(ds_ngoai(x))) for x in sorted(Path(d).iterdir()) if x.is_dir()]
    except OSError:
        return []
    return [(x, n) for x, n in ds if n]


def ma_video(p) -> str:
    """Nhận ra video bằng tên + dung lượng (đổi chỗ file vẫn nhận ra)."""
    p = Path(p)
    try:
        return f"{p.name.lower()}|{p.stat().st_size}"
    except OSError:
        return p.name.lower()


def ds_ngoai(d) -> list:
    """Video trong thư mục ngoài, xếp theo số trong tên (1, 2, 3 ... 10, 11)."""
    try:
        return sorted([p for p in Path(d).iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS], key=_natural)
    except OSError:
        return []


def folder(S, a, sub=FOLDER_TODO) -> Path:
    """Thư mục làm việc của tài khoản (CHƯA UP / ĐÃ UP / VIDEO LỖI)."""
    if sub == FOLDER_TODO and la_ngoai(a):
        return thu_muc_ngoai(a)
    if (a.get("folder") or "").strip():
        base = Path(a["folder"].strip().strip('"'))
        if base.name.upper() in ("CHƯA UP", "ĐÃ UP", "VIDEO LỖI"):  # bác trỏ thẳng vào thư mục CHƯA UP -> dùng thư mục cha
            base = base.parent
        elif base.name.upper() in (PF[a["pf"]]["ten"].upper(), "FACEBOOK"):  # trỏ vào thư mục SHOPEE/YOUTUBE/FACEBOOK -> thêm tên tài khoản
            base = goc(S, a)
    else:
        base = goc(S, a)
    return base / sub


def tao_thu_muc(S, a) -> Path:
    """Tạo sẵn CHƯA UP / ĐÃ UP / VIDEO LỖI cho tài khoản (như kênh TikTok). Trả về thư mục tài khoản."""
    base = folder(S, a, FOLDER_DONE).parent  # thư mục riêng (kể cả khi đang lấy video từ thư mục ngoài)
    for sub in (FOLDER_TODO, FOLDER_DONE, FOLDER_ERR):
        try:
            (base / sub).mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
    return base


def times_of(a) -> list:
    out = []
    for x in re.split(r"[,;\s]+", str(a.get("times") or "")):
        try:
            out.append(datetime.strptime(x.strip(), "%H:%M").strftime("%H:%M"))
        except ValueError:
            pass
    return sorted(set(out)) or ["11:30", "19:30"]


# ---------------- quét video ----------------
def _natural(p: Path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.stem)]


def _known(pf, name) -> set:
    kia = "facebook" if pf == "fbpage" else pf  # Trang: video đã đưa sang đăng qua API thì không lấy đăng tay nữa
    with db.conn() as c:
        return db.DuongDan(r[0] for r in c.execute("SELECT video_path FROM jobs WHERE platform IN (?, ?) AND channel=?", (pf, kia, name)))


def _da_chep_file(pf, name) -> Path:
    return DATA_DIR / "vq" / f"{key(pf, name)}_da_chep.json"


def _doc_da_chep(pf, name) -> set:
    try:
        return set(json.loads(_da_chep_file(pf, name).read_text(encoding="utf-8")))
    except Exception:
        return set()


def chep_chung(S, a) -> int:
    """Dùng chung: chép video mới từ thư mục kênh TikTok vào CHƯA UP của tài khoản (file gốc giữ nguyên). Trả về số file chép."""
    from . import channels
    root = S.get("root_folder")
    if not (root and a.get("kenh")):
        return 0
    da = _doc_da_chep(a["pf"], a["name"])
    dst = folder(S, a)
    dst.mkdir(parents=True, exist_ok=True)
    n = 0
    for gd in a.get("giai_doan") or [FOLDER_DONE]:
        src = channels.channel_dir(root, a["kenh"]) / gd
        if not src.is_dir():
            continue
        files = []
        for p in src.rglob("*"):
            try:
                if p.is_file() and p.suffix.lower() in VIDEO_EXTS and time.time() - p.stat().st_mtime > 30:
                    files.append(p)
            except OSError:
                pass
        for p in sorted(files, key=_natural):
            k = str(p).lower()
            if k in da:
                continue
            t = dst / f"{p.parent.name}_{p.name}" if p.parent.name != gd else dst / p.name
            i = 1
            while t.exists():
                t = t.with_name(f"{t.stem}_{i}{t.suffix}")
                i += 1
            shutil.copy2(p, t)
            da.add(k)
            n += 1
    _da_chep_file(a["pf"], a["name"]).parent.mkdir(parents=True, exist_ok=True)
    _da_chep_file(a["pf"], a["name"]).write_text(json.dumps(sorted(da), ensure_ascii=False), encoding="utf-8")
    return n


# ---------------- gom nhiều kênh TikTok vào 1 tài khoản ----------------
def kenh_gom(S, a) -> list:
    """Các kênh TikTok bác chọn đổ chung vào tài khoản này (chỉ kênh còn trong app)."""
    co = {c.get("name") for c in S.get("channels") or []}
    return [k for k in a.get("kenh_gom") or [] if k in co]


def ds_kenh(S, k) -> list:
    """Video của 1 kênh TikTok: nằm ngoài, CHƯA UP, ĐÃ UP (không lấy VIDEO LỖI), xếp theo số trong tên."""
    from . import channels
    g = channels.channel_dir(S.get("root_folder") or "", k)
    return sorted([p for d in (g, g / FOLDER_TODO, g / FOLDER_DONE) for p in ds_ngoai(d)], key=_natural)


def tim_theo_kenh(S, a):
    """Video gom từ kênh TikTok bị bác tự kéo sang thư mục khác của kênh (CHƯA UP -> ĐÃ UP): sửa đường dẫn trong hàng chờ,
    khỏi báo mất file và khỏi lấy lại video đã đăng."""
    from . import channels
    ks = [(k, str(channels.channel_dir(S.get("root_folder") or "", k)).lower()) for k in kenh_gom(S, a)]
    if not ks:
        return
    co = _known(a["pf"], a["name"])
    for j in jobs(a["pf"], a["name"]):
        p = Path(j["video_path"])
        for k, g in ks:
            if str(p).lower().startswith((g + "\\", g + "/")) and not p.exists():
                moi = next((x for x in ds_kenh(S, k) if x.name.lower() == p.name.lower() and str(x) not in co), None)
                if moi:
                    db.rename_video_path(str(p), str(moi))


def moi_theo_kenh(S, a) -> dict:
    """{kênh TikTok: [video chưa đưa vào hàng chờ của tài khoản này]}. Không chép, không chuyển file: kênh TikTok vẫn dùng bình thường."""
    ks = kenh_gom(S, a)
    if not ks:
        return {}
    tim_theo_kenh(S, a)
    busy, now = _known(a["pf"], a["name"]), time.time()
    bo = set(a.get("da_dang") or []) | set(a.get("bo_qua") or [])
    out = {}
    for k in ks:
        out[k] = []
        for p in ds_kenh(S, k):
            try:
                if str(p) not in busy and now - p.stat().st_mtime >= 20 and ma_video(p) not in bo:
                    out[k].append(p)
            except OSError:
                continue
    return out


def _xen_ke(ds) -> list:
    """Xếp xen kẽ: mỗi kênh 1 video rồi quay vòng, để kênh nào cũng lên đều."""
    return [x[i] for i in range(max([len(x) for x in ds] or [0])) for x in ds if i < len(x)]


def video_moi(S, a) -> list:
    """Video mới của tài khoản: trong CHƯA UP (hoặc Nguồn khác) + các kênh TikTok gom vào, xếp xen kẽ."""
    out = _xen_ke([_moi_thu_muc(S, a), *moi_theo_kenh(S, a).values()])
    if a["pf"] != "youtube":  # video ngang chỉ đăng YouTube
        _vu().doc_truoc(out)
        out = [p for p in out if not _vu().la_ngang(p)]
    return out


def _moi_thu_muc(S, a) -> list:
    """Video trong CHƯA UP chưa đưa vào hàng chờ của tài khoản này (xếp theo tên file)."""
    d = folder(S, a)
    if not d.is_dir():
        return []
    busy, now = _known(a["pf"], a["name"]), time.time()
    out = []
    ds = sorted([p for p in d.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS], key=_natural)
    bo = set()
    if la_ngoai(a):  # thư mục ngoài: bỏ video trước «Đăng từ video», video đã đăng / đã bỏ (tool nhớ, không chuyển file)
        ten = [p.name for p in ds]
        tu = a.get("tu_video") or ""
        if tu in ten:
            ds = ds[ten.index(tu):]
        bo = set(a.get("da_dang") or []) | set(a.get("bo_qua") or [])
    for p in ds:
        try:
            if str(p) in busy or now - p.stat().st_mtime < 20 or (bo and ma_video(p) in bo):
                continue
        except OSError:
            continue
        out.append(p)
    return out


def them_vao(S, a, paths, model="") -> int:
    """Đưa các video đã chọn vào hàng chờ AI (trạng thái vq_ai)."""
    n = 0
    for p in paths:
        db.add_job(platform=a["pf"], channel=a["name"], video_path=str(p), status="vq_ai",
                   ai_model=model or S.get("fb_ai_chon") or S.get("ai_model") or "", yt_playlists=pl_json(S, a, p))
        n += 1
    return n


# ---------------- danh sách phát (YouTube) ----------------
_NHOM_CHUA = ("TIKTOK", "YOUTUBE", "SHOPEE", "FACEBOOK", "KHO VIDEO")  # thư mục chứa thư mục con (chọn tới cấp 2)


def ds_phat(a) -> list:
    """Các danh sách phát của kênh YouTube bác thêm vào app."""
    return [x for x in (a.get("playlists") or []) if str(x).strip()]


def thu_muc_nguon(S, path) -> str:
    """Thư mục nguồn của video trong thư mục gốc: «KÉT NHIỀU CHUYỆN», «KHO VIDEO/NGUỒN KHÁC»... ('' nếu ngoài gốc)."""
    try:
        parts = Path(path).resolve().relative_to(Path(S.get("root_folder") or "").resolve()).parts
    except Exception:
        return ""
    if len(parts) < 2:
        return ""
    if parts[0].upper() in _NHOM_CHUA and len(parts) > 2:
        return parts[0] + "/" + parts[1]
    return parts[0]


def thu_muc_chon(S) -> list:
    """Các thư mục nguồn chọn được để gắn danh sách phát mặc định."""
    r = Path(S.get("root_folder") or "")
    out = []
    try:
        for d in sorted(x for x in r.iterdir() if x.is_dir()):
            if d.name.upper() in _NHOM_CHUA:
                out += [f"{d.name}/{c.name}" for c in sorted(x for x in d.iterdir() if x.is_dir())]
            elif d.name.upper() not in ("NHẠC NỀN", "ẢNH BÌA"):
                out.append(d.name)
    except OSError:
        pass
    return out


def pl_mac_dinh(S, a, path) -> list:
    """Danh sách phát mặc định của video theo thư mục nguồn (bác cài trong Cài đặt kênh YouTube)."""
    tm = thu_muc_nguon(S, path).upper()
    m = a.get("pl_thu_muc") or {}
    return [pl for pl in ds_phat(a) if tm and tm in [str(x).upper() for x in m.get(pl, [])]]


def pl_json(S, a, path) -> str:
    return json.dumps(pl_mac_dinh(S, a, path), ensure_ascii=False) if a and a.get("pf") == "youtube" else ""


def pl_cua(job) -> list:
    try:
        return [x for x in json.loads(job.get("yt_playlists") or "[]") if x]
    except Exception:
        return []


def lay_ds_phat_youtube(a) -> list:
    """Đọc tên các danh sách phát CÔNG KHAI của kênh từ trang kênh (không cần đăng nhập, không mở Chrome)."""
    import urllib.request
    m = re.search(r"/channel/(UC[\w-]+)", a.get("url") or "")
    if not m:
        raise VqError("Đường dẫn kênh trong Cài đặt chưa có mã kênh (dạng studio.youtube.com/channel/UC...).")
    u = f"https://www.youtube.com/channel/{m.group(1)}/playlists?hl=vi"
    x = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "vi"}),
                               timeout=30).read().decode("utf-8", "replace")
    ten = re.findall(r'"lockupMetadataViewModel":\{"title":\{"content":"((?:[^"\\]|\\.)+)"', x)
    out = []
    for t in ten:
        try:
            t = json.loads(f'"{t}"').strip()
        except Exception:
            t = t.strip()
        if t and t not in out:
            out.append(t)
    return out


def anh_thu_nho(S, job) -> str:
    """Ảnh thu nhỏ cho video dài/ngang: ảnh bác tự chọn, hoặc ảnh trùng tên video (hoặc trùng số đầu, vd «01») trong thư mục ẢNH
    cạnh video, ở thư mục cha, hoặc ở thư mục nguồn."""
    if job.get("cover_by_user") and Path(job.get("cover_path") or "").exists():
        return job["cover_path"]
    p = Path(job["video_path"])
    dirs = [p.parent / "ẢNH", p.parent.parent / "ẢNH"]
    tm = thu_muc_nguon(S, p)
    if tm:
        dirs.append(Path(S["root_folder"]) / tm / "ẢNH")
    so = re.match(r"\s*(\d+)", p.stem)
    for d in dirs:
        if not d.is_dir():
            continue
        anh = [x for x in d.iterdir() if x.is_file() and x.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
        for x in anh:
            if x.stem.strip().lower() == p.stem.strip().lower():
                return str(x)
        if so:
            for x in anh:
                m2 = re.match(r"\s*(\d+)", x.stem)
                if m2 and int(m2.group(1)) == int(so.group(1)):
                    return str(x)
    return ""


def quet(S, a) -> dict:
    """Đưa video mới trong CHƯA UP vào hàng chờ AI. Dùng chung thì chép trước. Trả về {chep, them}."""
    out = {"chep": 0, "them": 0}
    if a.get("nguon") == "chung":
        out["chep"] = chep_chung(S, a)
    folder(S, a).mkdir(parents=True, exist_ok=True)
    out["them"] = them_vao(S, a, video_moi(S, a))
    return out


def jobs(pf, name, statuses=None) -> list:
    return db.list_jobs(statuses, pf, name)


# ---------------- AI viết nội dung ----------------
LUAT_TIEU_DE = """Tiêu đề video YouTube Shorts, làm người lướt qua phải tò mò và bấm xem:
- 30-60 ký tự, 1 câu, tiếng Việt có dấu, giọng miền Nam tự nhiên, dễ hiểu.
- Tạo khoảng trống tò mò: đặt câu hỏi, nêu chuyện lạ / ngược đời, hoặc hé 1 nửa kết quả. KHÔNG nói luôn lời giải.
- Nói cụ thể về con vật / cây / việc trong video, không nói chung chung.
- Phải đúng với nội dung video. KHÔNG bịa con số, kết quả hay sự việc không có trong video. Chữ trên hình hoặc tên file có câu hay thì dựa vào đó.
- KHÔNG viết kiểu nhãn chủ đề như «Mẹo chăm sóc chuối», «Mối quan hệ kiến và rệp».
- KHÔNG hashtag, KHÔNG ngoặc kép, KHÔNG viết hoa cả câu, tối đa 1 emoji và phải đúng con vật / cây trong video. Không chép lại câu đầu của mô tả.
Đổi kiểu câu giữa các video, chọn 1 kiểu hợp nhất:
  + Chuyện ngược đời: «Con kiến này đi cà kheo, chuyện có thật nha bác»
  + Hé nửa kết quả: «Chặt cụt ngọn cây này, vài bữa sau bất ngờ liền»
  + Cảnh báo: «Khoan bón phân, coi cái rễ này trước đã bác»
  + Thách đoán: «Đố bác con gì đang núp dưới lá này»
  + Câu hỏi: «Kiến bảo vệ con rệp phá cây để được gì?»"""


def _luat_td(kenh) -> str:
    """Luật tiêu đề + các tiêu đề gần đây của kênh, để AI không lặp 1 kiểu câu."""
    cu = [(j.get("cart_name") or "").strip() for j in sorted(jobs("youtube", kenh), key=lambda j: -j["id"])[:8]]
    cu = [c for c in cu if c]
    return LUAT_TIEU_DE + ("\nTiêu đề gần đây của kênh, KHÔNG mở đầu hay kết thúc giống các câu này:\n- " + "\n- ".join(cu) if cu else "")


def _gon_tieu_de(t) -> str:
    """Bỏ hashtag, ngoặc kép, xuống dòng; quá 75 ký tự thì cắt ở từ gần nhất (chừa chỗ cho hashtag)."""
    t = re.sub(r"#\S+", "", t or "").strip().strip("\"'«»“”").strip()
    t = re.sub(r"\s+", " ", t)
    return t if len(t) <= 75 else t[:75].rsplit(" ", 1)[0].rstrip(" ,.-:")


def viet_tieu_de(S, job) -> str:
    """AI viết lại riêng tiêu đề (mô tả, hashtag, giờ đăng giữ nguyên). Trả về tiêu đề mới, lỗi thì báo VqError."""
    from . import analyze, fb_post
    from .config import MODELS, NO_AI, ai_key
    model = job.get("ai_model") or ""
    if model == NO_AI or model not in MODELS or not ai_key(S, model):
        model = fb_post.fb_model(S)
    if not model or not ai_key(S, model):
        raise VqError("Chưa có API key AI, bác vào Cài đặt dán key.")
    nd = [{"type": "text", "text": f"Tên file video: {Path(job['video_path']).stem}\nMô tả đã viết: {job.get('caption') or ''}\n"
                                   f"Tiêu đề cũ (viết câu khác hẳn): {job.get('cart_name') or ''}\nCác khung hình:"}]
    for f in sorted((analyze.WORK_DIR / str(job["id"])).glob("f[0-9].jpg")):
        nd.append(analyze._img(str(f)))
    schema = {"type": "object", "properties": {"tieu_de": {"type": "string"}}, "required": ["tieu_de"], "additionalProperties": False}
    try:
        goi = analyze._gemini if str(model).startswith("gemini") else analyze._claude
        t = _gon_tieu_de(goi(nd, schema, S, model, f"Bạn viết tiêu đề cho kênh YouTube «{job['channel']}».\n" + _luat_td(job["channel"])).get("tieu_de"))
    except Exception as e:
        raise VqError(f"AI chưa viết được tiêu đề: {str(e)[:150]}")
    if not t:
        raise VqError("AI trả về tiêu đề trống, bác bấm lại.")
    db.update_job(job["id"], cart_name=t)
    return t


def gan_lai_tag(S, ids) -> tuple:
    """AI chọn lại hashtag cho các video (tiêu đề, mô tả, giờ đăng giữ nguyên). Trả về (số video xong, lỗi đầu tiên)."""
    from concurrent.futures import ThreadPoolExecutor
    from . import analyze, fb_post
    from . import caption as cap
    from .config import MODELS, NO_AI, ai_key

    def lam(i):
        j = db.get_job(i)
        m = j.get("ai_model") or ""
        if m == NO_AI or m not in MODELS or not ai_key(S, m):
            m = fb_post.fb_model(S)
        if not m or not ai_key(S, m):
            return "Chưa có API key AI, bác vào Cài đặt dán key."
        try:
            a = acc(S, j["platform"], j["channel"]) or {}
            db.update_job(i, hashtags=analyze.tag_lai(j, S, m, cap.tag_luon_gan(a.get("hashtags")), nen_tang(j["platform"])))
            return ""
        except Exception as e:
            return str(e)[:150] or type(e).__name__
    with ThreadPoolExecutor(3) as ex:
        kq = list(ex.map(lam, ids))
    return kq.count(""), next((x for x in kq if x), "")


def viet_noi_dung(S, job, log=print) -> str:
    """AI xem khung hình video và viết tiêu đề + mô tả. Trả về '' nếu ổn, hoặc nội dung lỗi."""
    from . import analyze, fb_post
    from . import caption as cap
    from .config import MODELS, NO_AI, ai_key
    pf = job["platform"]
    model = job.get("ai_model") or ""
    if model == NO_AI or model not in MODELS or not ai_key(S, model):
        model = fb_post.fb_model(S)
    a = acc(S, pf, job["channel"]) or {}
    fixed = cap.tag_luon_gan(a.get("hashtags"))
    try:  # pg={}: không lấy cài đặt của trang Facebook trùng tên (trước bị dính hashtag «reels» của trang FB)
        r = analyze.analyze_fb(job["id"], job["video_path"], job["channel"], S, model, nen_tang=nen_tang(pf), fixed=fixed, pg={},
                               luat_tieu_de=_luat_td(job["channel"]) if pf == "youtube" else "")
    except Exception as e:
        db.update_job(job["id"], status="vq_nhap", ai_note=f"Phân tích lỗi: {str(e)[:150]} → bác tự viết nội dung hoặc bấm AI viết lại")
        return f"{Path(job['video_path']).name}: {e}"
    note = r.get("ai_note", "")
    title = note.split("AI: ", 1)[1].split(" |")[0].strip() if "AI: " in note else ""
    hay = _gon_tieu_de(r.pop("tieu_de", ""))
    if pf == "youtube":
        title = (hay or title or Path(job["video_path"]).stem.replace("_", " "))[:95]
    r["cart_name"] = title
    db.update_job(job["id"], status="vq_nhap", **r)
    return ""


def phan_tich_het(S, pf, name, log=print) -> int:
    """Viết nội dung cho mọi video đang chờ AI của tài khoản, rồi xếp giờ cho video chưa có giờ."""
    n = 0
    for j in jobs(pf, name, ["vq_ai"]):
        err = viet_noi_dung(S, j, log)
        log(("✖ " + err) if err else "✔ " + Path(j["video_path"]).name)
        n += 1
    a = acc(S, pf, name)
    if a:
        xep_gio(S, a)
    return n


# ---------------- xếp giờ ----------------
def taken(pf, name, exclude=()) -> set:
    with db.conn() as c:
        rows = c.execute("SELECT id, scheduled_at FROM jobs WHERE platform=? AND channel=? AND scheduled_at!='' "
                         "AND status IN ('vq_nhap','vq_cho','vq_dang','vq_hen','vq_xong')", (pf, name)).fetchall()
    return {r[1] for r in rows if r[0] not in set(exclude)}


def next_slots(a, n, start=None, exclude=()) -> list:
    """n khung giờ trống kế tiếp, theo đúng cài đặt «Xếp lịch tự động» của tài khoản
    (khung Đăng từ - Đến, số video/ngày, cách nhau, ưu tiên giờ vàng) như TikTok.
    Khung giờ hôm nay đã qua thì lấy giờ trống còn lại trong hôm nay, không đẩy sang ngày mai."""
    from . import schedule as sch
    from .config import load_settings
    soon = datetime.now() + timedelta(minutes=30)
    start = max(start or soon, soon)
    try:
        gold = load_settings().get("golden_hours") or []
    except Exception:
        gold = []
    return sch.plan(n, start, gold, int(a.get("per_day") or PF[a["pf"]]["tối_đa"]), int(a.get("gap_min") or 120),
                    a.get("p_start") or "07:00", a.get("p_end") or "21:30", bool(a.get("golden_first", True)),
                    int(a.get("golden_per_slot") or 1), taken=taken(a["pf"], a["name"], exclude))


def nguon_tt(S, a, path) -> str:
    """Video lấy từ kênh TikTok nào (trong các kênh gom vào tài khoản này); thư mục riêng của tài khoản thì ''."""
    from . import channels
    x = str(path).lower().replace("\\", "/")
    for k in kenh_gom(S, a):
        if x.startswith(str(channels.channel_dir(S.get("root_folder") or "", k)).lower().replace("\\", "/") + "/"):
            return k
    return ""


def chia_kenh(S, a) -> dict:
    """{kênh TikTok: số video/ngày} khi tài khoản gom từ 2 kênh trở lên và đang bật «Chia đều theo kênh TikTok» (mặc định bật); không thì {}."""
    ks = kenh_gom(S, a)
    if len(ks) < 2 or not a.get("chia_kenh", True):
        return {}
    cu = a.get("kenh_ngay") or {}
    mac = max(1, int(a.get("per_day") or PF[a["pf"]]["tối_đa"]) // len(ks))
    return {k: max(1, int(cu.get(k) or mac)) for k in ks}


def xep_khung(S, a, js, start=None, p=None, dung_gio=False) -> list:
    """[(video, giờ)] theo cài đặt «Xếp lịch tự động». Đang chia theo kênh TikTok: mỗi ngày mỗi kênh chỉ đăng đúng số video đã đặt,
    kênh nào hết video thì ngày đó để trống phần của kênh đó, KHÔNG lấy video kênh khác bù vào."""
    from . import schedule as sch
    p = p or {"per_day": int(a.get("per_day") or PF[a["pf"]]["tối_đa"]), "gap_min": int(a.get("gap_min") or 120),
              "start": a.get("p_start") or "07:00", "end": a.get("p_end") or "21:30",
              "golden_first": bool(a.get("golden_first", True)), "golden_per_slot": int(a.get("golden_per_slot") or 1)}
    soon = datetime.now() + timedelta(minutes=5 if dung_gio else 30)
    start = max(start or soon, soon)
    ids = {j["id"] for j in js}
    ban = taken(a["pf"], a["name"], ids)

    def _plan(n, st, dg, bd, per):
        return sch.plan(n, st, S.get("golden_hours") or [], per, p["gap_min"], p["start"], p["end"], p["golden_first"],
                        p["golden_per_slot"], taken=bd, dung_gio=dg)
    chia = chia_kenh(S, a)
    if not chia:
        return list(zip(js, _plan(len(js), start, dung_gio, ban, p["per_day"])))
    cho = {}
    for j in js:
        cho.setdefault(nguon_tt(S, a, j["video_path"]), []).append(j)
    moi = {**chia, **({"": 1} if "" in cho else {})}  # video để riêng trong CHƯA UP của tài khoản: 1 video/ngày
    da = {}  # (ngày, kênh) -> số video đã có lịch
    for j in jobs(a["pf"], a["name"], ["vq_nhap", "vq_cho", "vq_dang", "vq_hen", "vq_xong"]):
        if j["id"] not in ids and j.get("scheduled_at"):
            k = (j["scheduled_at"][:10], nguon_tt(S, a, j["video_path"]))
            da[k] = da.get(k, 0) + 1
    out, ngay = [], start.date()
    for _ in range(400):
        if not any(cho.values()):
            break
        d = ngay.strftime("%Y-%m-%d")
        lay = _xen_ke([(cho.get(k) or [])[:max(0, n - da.get((d, k), 0))] for k, n in moi.items()])
        if lay:
            st = start if ngay == start.date() else datetime.combine(ngay, datetime.min.time())
            co = [t for t in _plan(len(lay), st, dung_gio and ngay == start.date(), ban, 99) if t.date() == ngay]
            for j, t in zip(lay, co):
                out.append((j, t))
                cho[nguon_tt(S, a, j["video_path"])].remove(j)
        ngay += timedelta(days=1)
    return out


def xep_lai(S, a, tu_ngay=None) -> int:
    """Xếp lại giờ cho các video CHỜ DUYỆT bác chưa tự đặt giờ (video đã duyệt hoặc bác tự đặt giờ thì giữ nguyên).
    tu_ngay: bắt đầu xếp từ ngày này (date); không có thì từ lịch muộn nhất / bây giờ."""
    for j in jobs(a["pf"], a["name"], ["vq_nhap"]):
        if not int(j.get("time_by_user") or 0):
            db.update_job(j["id"], scheduled_at="")
    start = datetime.combine(tu_ngay, datetime.min.time()) if tu_ngay else None
    return xep_gio(S, a, start)


def xep_gio(S, a, start=None) -> int:
    """Xếp giờ cho video chờ duyệt chưa có giờ (nối tiếp sau video có lịch muộn nhất, hoặc từ ngày `start`)."""
    todo = [j for j in jobs(a["pf"], a["name"], ["vq_nhap"]) if not j.get("scheduled_at")]
    todo.sort(key=(lambda j: j["id"]) if kenh_gom(S, a) else (lambda j: _natural(Path(j["video_path"]))))  # gom nhiều kênh: giữ thứ tự xen kẽ
    if start is None and not chia_kenh(S, a):  # chia theo kênh: xếp từ hôm nay để lấp đúng ngày kênh đó còn thiếu
        last = max(taken(a["pf"], a["name"]) or [""])
        start = datetime.strptime(last, FMT) + timedelta(minutes=1) if last else None
    ds = xep_khung(S, a, todo, start)
    for j, t in ds:
        db.update_job(j["id"], scheduled_at=t.strftime(FMT))
    return len(ds)


def xac_nhan(job_id):
    j = db.get_job(job_id)
    if j and j["status"] == "vq_nhap" and j.get("scheduled_at"):
        db.update_job(job_id, status="vq_cho")
        return True
    return False


def _chung_thu_muc(S, a) -> list:
    """Các tài khoản khác (Shopee/YouTube) dùng chung thư mục video với tài khoản này."""
    mine = folder(S, a).resolve()
    return [o for o in S.get("vq_acc", []) if (o.get("pf"), o.get("name")) != (a.get("pf"), a.get("name"))
            and folder(S, o).resolve() == mine]


def _duoc_chuyen(S, a, src) -> bool:
    """Chỉ chuyển file nằm trong thư mục app tạo cho tài khoản (CHƯA UP, VIDEO LỖI). File ở nơi khác trên máy là video gốc của bác: không đụng.
    Xét theo chỗ file đang nằm, không theo cài đặt hiện tại (bác có thể đổi thư mục sau khi đã duyệt)."""
    try:
        cha = Path(src).resolve().parent
        return any(cha == (b / s).resolve() for b in (goc(S, a), folder(S, a, FOLDER_DONE).parent) for s in (FOLDER_TODO, FOLDER_ERR, FOLDER_DONE))
    except OSError:
        return False


def move(S, a, video_path, sub) -> str:
    """Đăng xong / lỗi / bỏ: video trong CHƯA UP của tài khoản thì chuyển thư mục; video ở nơi khác thì để nguyên và nhớ là đã đăng."""
    src = Path(video_path)
    if not src.exists():
        return video_path
    ngoai_da_up = la_ngoai(a) and src.parent == thu_muc_ngoai(a) and src.parent.name.upper() != FOLDER_TODO
    if ngoai_da_up or not _duoc_chuyen(S, a, src):
        try:
            nhom = "da_dang" if sub == FOLDER_DONE else "bo_qua"
            cu = list(a.get(nhom) or [])
            if ma_video(src) not in cu:
                set_acc(S, a["pf"], a["name"], **{nhom: cu + [ma_video(src)]})
        except Exception:
            pass
        return video_path
    from . import kho
    if kho.la_cua_kho(S, video_path):  # video của Kho video chung: để nguyên cho nơi khác còn đăng
        return video_path
    if _chung_thu_muc(S, a):  # thư mục dùng chung: để nguyên video cho tài khoản kia còn đăng (mỗi bên tự nhớ video đã đăng)
        return video_path
    d = folder(S, a, sub)
    if src.parent.resolve() == d.resolve():
        return video_path
    d.mkdir(parents=True, exist_ok=True)
    dst, i = d / src.name, 1
    while dst.exists():
        dst = d / f"{src.stem}_{i}{src.suffix}"
        i += 1
    shutil.move(str(src), str(dst))
    return str(dst)


# ---------------- trình duyệt: đăng nhập và đăng ----------------
class VqError(Exception):
    pass


def _launch(p, S, k, hidden=False):
    from . import chrome_kenh, tiktok
    chrome = tiktok.chrome_exe()
    if not chrome:
        raise VqError("Máy chưa có Google Chrome.")
    chrome_kenh.open_chrome(S, k, chrome, url="about:blank", hidden=hidden)
    return tiktok.launch(p, S, k, headless=hidden)


def _page(ctx, host=""):
    """Lấy tab làm việc và tự tắt bảng «Tải lại trang web?» (Chrome hay hỏi khi đang tải video lên)."""
    pg = _page0(ctx, host)
    try:  # Chrome chạy ngầm tự xưng «HeadlessChrome» -> YouTube Studio báo trình duyệt không hỗ trợ; đổi về Chrome thường
        ua = pg.evaluate("() => navigator.userAgent")
        if "Headless" in ua:
            cdp = pg.context.new_cdp_session(pg)
            cdp.send("Network.setUserAgentOverride", {"userAgent": ua.replace("HeadlessChrome", "Chrome"), "acceptLanguage": "vi-VN,vi"})
    except Exception:
        pass
    try:
        pg.on("dialog", lambda d: d.accept())
        pg.add_init_script("window.addEventListener('beforeunload', function (e) { e.stopImmediatePropagation(); }, true);")
    except Exception:
        pass
    return pg


def _page0(ctx, host=""):
    try:
        for pg in ctx._c.pages:
            if not pg.is_closed() and (pg.url in ("about:blank", "chrome://newtab/", "chrome://new-tab-page/") or (host and host in pg.url)):
                ctx._own.append(pg)
                return pg
    except Exception:
        pass
    return ctx.new_page()


def _close(pf, name):
    try:
        from . import chrome_kenh
        chrome_kenh.close_chrome(key(pf, name))
    except Exception:
        pass


def _pause(a=2.0, b=5.0):
    time.sleep(random.uniform(a, b))


def _shot(page, pf, name, tag):
    try:
        DEBUG_DIR.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(DEBUG_DIR / f"{key(pf, name)}_{tag}.png"))
    except Exception:
        pass


def _het_dang_nhap(page, pf) -> bool:
    u = page.url.lower()
    if pf == "youtube":
        return "accounts.google" in u or "signin" in u or "servicelogin" in u
    if pf in ("fbpage", "fbnick"):
        return "/login" in u or "checkpoint" in u or "two_step" in u
    if any(k in u for k in ("/login", "signin", "sign_in", "authenticate", "/verify", "captcha")):
        return True
    try:  # Shopee chuyển sang trang đăng nhập bằng JS, có khi địa chỉ chưa đổi kịp: nhìn ô mật khẩu + nút Đăng nhập
        return bool(page.locator('input[type="password"]').count()) and not page.locator('input[type="file"]').count() \
            and bool(page.get_by_text(re.compile(r"^\s*(Đăng nhập|ĐĂNG NHẬP|Log in)\s*$")).count())
    except Exception:
        return False


def dang_nhap(S, pf, name):
    """Mở Chrome của tài khoản tới trang đăng nhập; bác tự đăng nhập xong bấm nút vàng. Trả về ok."""
    from playwright.sync_api import sync_playwright
    from . import tiktok
    a = acc(S, pf, name) or {}
    with tiktok.ProfileLock(key(pf, name)) as lock, sync_playwright() as p:
        ctx = _launch(p, S, key(pf, name))
        page = _page(ctx)
        try:
            page.goto(a.get("url") or DEFAULT_URL[pf])
            tiktok.ask_user(page, f"Đăng nhập {PF[pf]['ten']} cho tài khoản «{name}». Bác tự gõ tài khoản và mật khẩu trong cửa sổ này "
                                  f"(tool không thấy mật khẩu). Đăng nhập xong, vào được trang quản lý rồi bấm nút vàng →",
                            "✅ ĐĂNG NHẬP XONG", timeout_min=30, lock=lock)
            _pause(1.5, 2.5)
            ok = not _het_dang_nhap(page, pf)
            ma = ""
            if ok:
                from . import anh_dai_dien
                ma = anh_dai_dien.khi_dang_nhap(pf, name, page)
        finally:
            ctx.close()
            _close(pf, name)
    S2 = load_settings()
    set_acc(S2, pf, name, logged_in=bool(ok), login_at=datetime.now().strftime("%Y-%m-%d %H:%M") if ok else "",
            **({"ma_kenh": ma} if ma else {}))
    if ok and acc(S2, pf, name):
        tao_thu_muc(S2, acc(S2, pf, name))
        _bo_cho_dang_nhap(pf, name)
    return ok


def _go_text(page, text):
    """Gõ vào ô đang chọn như người: từng đoạn, nghỉ ngẫu nhiên; xuống dòng bằng Enter."""
    for i, ln in enumerate(text.split("\n")):
        if i:
            page.keyboard.press("Enter")
        j = 0
        while j < len(ln):
            n = random.randint(4, 10)
            page.keyboard.type(ln[j:j + n], delay=random.randint(25, 70))
            j += n
            if random.random() < 0.1:
                time.sleep(random.uniform(0.3, 1.0))


def _nhap(page, box, text, thay=True):
    """Bấm vào ô (contenteditable), xoá chữ cũ nếu thay=True (không thì chèn vào đầu), rồi chèn chữ bằng insert_text (ổn định hơn gõ từng phím)."""
    box.scroll_into_view_if_needed(timeout=8000)
    box.click(timeout=15000)
    time.sleep(0.6)
    if thay:
        page.keyboard.press("Control+A")
        page.keyboard.press("Delete")
    else:
        page.keyboard.press("Control+Home")
    time.sleep(0.3)
    for i, ln in enumerate(text.split("\n")):
        if i:
            page.keyboard.press("Enter")
        if ln:
            page.keyboard.insert_text(ln)
    time.sleep(0.8)
    got = (box.inner_text(timeout=5000) or "").strip()
    return text.strip()[:20] in got


def tieu_de_yt(job) -> tuple:
    """YouTube: hashtag nằm ngay sau tiêu đề, vừa trong 100 ký tự YouTube cho phép. Trả về (tiêu đề kèm hashtag, các hashtag không vừa)."""
    t = (job.get("cart_name") or "").strip()[:99]
    du = []
    for x in (job.get("hashtags") or "").split(","):
        x = x.strip().lstrip("#").replace(" ", "")
        if not x:
            continue
        if t and len(t) + 2 + len(x) <= 99:
            t += " #" + x
        else:
            du.append(x)
    return t, du


def _noi_dung(job) -> tuple:
    """(tiêu đề, mô tả) cuối cùng gửi lên nền tảng."""
    if job.get("platform") == "youtube":
        ti, du = tieu_de_yt(job)
        return ti, ((job.get("caption") or "").strip() + ("\n\n" + " ".join("#" + x for x in du) if du else "")).strip()
    tags = " ".join("#" + t.strip().lstrip("#") for t in (job.get("hashtags") or "").split(",") if t.strip())
    desc = (job.get("caption") or "").strip()
    if tags:
        desc = (desc + "\n\n" + tags).strip()
    return (job.get("cart_name") or "").strip(), desc


_TIM_O_FILE = """() => { const walk = (root) => { const el = root.querySelector('input[type=file]'); if (el) return el;
  for (const n of root.querySelectorAll('*')) { if (n.shadowRoot) { const r = walk(n.shadowRoot); if (r) return r; } } return null; };
  return walk(document); }"""


def _gan_file_cdp(page, path) -> bool:
    """Đưa thẳng đường dẫn file cho Chrome (Chrome chạy cùng máy) -> không phải truyền 40-100MB qua Playwright (hay quá giờ)."""
    cdp = page.context.new_cdp_session(page)
    try:
        r = cdp.send("Runtime.evaluate", {"expression": f"({_TIM_O_FILE})()"})
        oid = (r.get("result") or {}).get("objectId")
        if not oid:
            return False
        cdp.send("DOM.setFileInputFiles", {"files": [str(Path(path).resolve())], "objectId": oid})
        return True
    finally:
        try:
            cdp.detach()
        except Exception:
            pass


def _chon_tep(page, path, nut_re, loi):
    """Chèn file video vào trang. Ô file chưa có thì bấm nút «Chọn tệp» (chặn hộp chọn file của Windows) để trang tạo ô file."""
    errs = []
    try:
        if not page.locator('input[type="file"]').count():
            try:
                with page.expect_file_chooser(timeout=15000):
                    try:
                        page.get_by_role("button", name=nut_re).first.click(timeout=8000)
                    except Exception:
                        page.get_by_text(nut_re).first.click(timeout=8000)
            except Exception as e:
                errs.append("bấm chọn tệp: " + str(e)[:80])
            time.sleep(1)
        if _gan_file_cdp(page, path):
            return
        errs.append("không thấy ô file")
    except Exception as e:
        errs.append("cdp: " + str(e)[:100])
    try:  # cách cũ, chờ lâu hơn
        page.locator('input[type="file"]').first.set_input_files(path, timeout=180000)
        return
    except Exception as e:
        errs.append(str(e)[:100])
    raise VqError(loi + " (" + " | ".join(errs) + ")")


YT_THANG = "thg"  # YouTube Studio tiếng Việt ghi ngày dạng «12 thg 12, 2026»


def _hen_lich_youtube(page, t):
    """Bước «Chế độ hiển thị»: mở «Lên lịch», nhập ngày + giờ. Trả về t (đã kiểm tra lại trên trang).
    Không bấm Escape: Escape đóng luôn cả hộp tải lên (YouTube lưu thành bản nháp)."""
    dlg = page.locator("ytcp-uploads-dialog").first
    dlg.locator("#second-container-expand-button").first.click(timeout=15000)
    _pause(1.5, 2.5)
    ngay = f"{t.day} {YT_THANG} {t.month}, {t.year}"
    gio = f"{t:%H:%M}"
    dlg.locator("#datepicker-trigger").first.click(timeout=10000)
    _pause(1, 1.5)
    o = page.locator("ytcp-date-picker tp-yt-paper-input#textbox input, ytcp-date-picker input").first
    o.click(timeout=8000)
    o.press("Control+A")
    o.type(ngay, delay=40)
    o.press("Enter")
    _pause(1.2, 1.8)
    g = dlg.locator("ytcp-datetime-picker #time-of-day-container input, #time-of-day-container input").first
    g.click(timeout=8000)  # bấm sang ô giờ cũng đóng hộp lịch nếu còn mở
    g.press("Control+A")
    g.type(gio, delay=60)
    g.press("Enter")
    _pause(0.8, 1.2)
    try:
        g.press("Tab")  # rời ô giờ để đóng danh sách giờ gợi ý (không dùng Escape)
    except Exception:
        pass
    _pause(0.8, 1.2)
    da_ngay = page.evaluate("""() => { const e = document.querySelector('ytcp-uploads-dialog #datepicker-trigger');
        return e ? (e.innerText || '').replace(/\\s+/g, ' ').trim() : ''; }""")
    try:
        da_gio = (g.input_value(timeout=5000) or "").strip()
    except Exception:
        da_gio = ""
    chuan = lambda x: re.sub(r"\s+", " ", x).strip().lower()
    if chuan(ngay) not in chuan(da_ngay) or da_gio != gio:
        raise VqError(f"Không đặt được giờ hẹn trên YouTube (trang đang ghi «{da_ngay} {da_gio}», cần «{ngay} {gio}»).")
    return t


def _yt_tai_len(page, a, job, che_do, res):
    """Mở hộp tải lên, chèn video, điền tiêu đề / mô tả / không dành cho trẻ em."""
    base = (a.get("url") or DEFAULT_URL["youtube"]).split("?")[0].rstrip("/")
    if "/channel/" in base:
        base = base.split("/videos")[0].split("/analytics")[0].split("/content")[0]
        url = base + "/videos/upload?d=ud"
    else:
        url = "https://studio.youtube.com/"
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    _pause(5, 8)
    if _het_dang_nhap(page, "youtube"):
        raise VqError("YouTube đã đăng xuất tài khoản này. Bác vào Vườn YouTube > Tài khoản, bấm «Đăng nhập» của tài khoản này, đăng nhập xong thì app tự đăng lại.")
    if "upload" not in page.url:  # Studio không tự mở hộp tải lên -> bấm nút Tạo > Tải video lên
        try:
            page.locator("#create-icon, ytcp-button#create-icon").first.click(timeout=10000)
            _pause(1, 2)
            page.locator("#text-item-0, tp-yt-paper-item:has-text('Tải video lên'), tp-yt-paper-item:has-text('Upload video')").first.click(timeout=8000)
            _pause(2, 3)
        except Exception:
            raise VqError("Không mở được hộp tải video lên của YouTube Studio. Bác kiểm tra đường dẫn kênh trong Cài đặt.")
    _chon_tep(page, job["video_path"], re.compile(r"Chọn tệp|Chọn file|Select files", re.I), "Không chèn được video vào YouTube Studio.")
    _pause(6, 10)
    _shot(page, "youtube", a["name"], "1_tai_len")
    try:  # kênh chưa xác minh số điện thoại: YouTube giới hạn số video tải lên mỗi ngày
        if page.get_by_text(re.compile(r"giới hạn tải video lên hằng ngày|daily upload limit", re.I)).first.is_visible(timeout=2000):
            raise VqError("YouTube báo kênh đã hết lượt tải video lên trong hôm nay. Bác vào YouTube Studio bấm «Xác minh» "
                          "(xác minh số điện thoại 1 lần) để được tải nhiều hơn, hoặc đợi 24 giờ, rồi bấm «Đăng lại» cho video này.")
    except VqError:
        raise
    except Exception:
        pass
    tieu_de, mo_ta = _noi_dung(job)
    try:  # đợi màn «Chi tiết» hiện ra
        page.locator("#title-textarea #textbox, ytcp-social-suggestions-textbox#title-textarea #textbox").first.wait_for(timeout=60000)
    except Exception:
        pass
    _pause(1.5, 2.5)
    try:
        t = page.locator("#title-textarea #textbox, ytcp-social-suggestions-textbox#title-textarea #textbox").first
        if tieu_de and not _nhap(page, t, tieu_de[:99] + " ", thay=True):
            res["thieu"].append("tiêu đề")
    except Exception as e:
        res["thieu"].append("tiêu đề (" + str(e)[:60] + ")")
    try:  # mô tả: chèn lên đầu, giữ nguyên mô tả mặc định của kênh bên dưới
        if mo_ta:
            d = page.locator("#description-textarea #textbox, ytcp-social-suggestions-textbox#description-textarea #textbox").first
            if not _nhap(page, d, mo_ta[:4800] + "\n", thay=False):
                res["thieu"].append("mô tả")
    except Exception as e:
        res["thieu"].append("mô tả (" + str(e)[:60] + ")")
    try:  # bắt buộc chọn: nội dung KHÔNG dành cho trẻ em
        r = page.get_by_role("radio", name=re.compile(r"Không, nội dung này không dành cho trẻ em|No, it's not made for kids", re.I)).first
        r.scroll_into_view_if_needed(timeout=8000)
        r.click(timeout=8000, force=True)
        time.sleep(0.8)
        if r.get_attribute("aria-checked") != "true":
            raise RuntimeError("chưa chọn được")
    except Exception:
        try:
            page.locator('[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]').first.click(timeout=5000, force=True)
        except Exception:
            res["thieu"].append("chọn «không dành cho trẻ em»")
    try:  # câu hỏi nội dung AI/tổng hợp (nếu YouTube hiện): chọn Không
        page.locator('[name="VIDEO_HAS_ALTERED_CONTENT_NO"]').first.click(timeout=3000, force=True)
    except Exception:
        pass
    _yt_anh_thu_nho(page, a, job, res)
    _yt_ds_phat(page, a, pl_cua(job), res)
    _shot(page, "youtube", a["name"], "2_chi_tiet")


def _yt_anh_thu_nho(page, a, job, res):
    """Video ngang / dài hơn 3 phút (video thường, không phải Shorts): tải ảnh thu nhỏ lên nếu có ảnh trùng tên trong ẢNH."""
    from .config import load_settings
    la_video_dai = _vu().la_video_dai
    if not la_video_dai(job["video_path"]):
        return
    img = anh_thu_nho(load_settings(), job)
    if not img:
        res["ghi_chu"].append("video ngang chưa có ảnh thu nhỏ (YouTube tự lấy 1 khung hình)")
        return
    for sel in ("ytcp-thumbnails-compact-editor-uploader input[type=file]", "ytcp-thumbnail-uploader input[type=file]",
                "#still-picker input[type=file]", "input#file-loader"):
        try:
            o = page.locator(sel)
            if o.count():
                o.first.set_input_files(img, timeout=20000)
                _pause(3, 5)
                res["ghi_chu"].append("đã đặt ảnh thu nhỏ " + Path(img).name)
                return
        except Exception:
            continue
    res["ghi_chu"].append("chưa tải được ảnh thu nhỏ " + Path(img).name)


_PL_XONG = re.compile(r"^\s*(Xong|Done)\s*$", re.I)


def _yt_ds_phat(page, a, muon, res, doc_het=True):
    """Tick các danh sách phát của video trong hộp «Danh sách phát» (bước Chi tiết, hoặc trang sửa video).
    Đọc luôn tên mọi danh sách phát đang có trên YouTube để Cài đặt gợi ý. Không được thì ghi chú, vẫn đăng."""
    if not muon and not doc_het:
        return []
    try:
        page.locator("ytcp-video-metadata-playlists ytcp-dropdown-trigger, ytcp-video-metadata-playlists #basics").first.click(timeout=10000)
    except Exception:
        if muon:
            res["ghi_chu"].append("chưa mở được ô Danh sách phát (" + ", ".join(muon) + ")")
        return []
    dlg = page.locator("ytcp-playlist-dialog").first
    try:
        dlg.locator("ytcp-checkbox-group, #items").first.wait_for(timeout=10000)
        _pause(1, 2)
    except Exception:
        pass
    co = []
    try:
        co = [" ".join(t.split()) for t in dlg.locator("#items .label-text, ytcp-checkbox-group .label-text").all_inner_texts() if t.strip()]
    except Exception:
        pass
    import unicodedata
    chuan = lambda t: unicodedata.normalize("NFC", " ".join(str(t).split())).casefold()
    labs = dlg.locator("#items label, ytcp-checkbox-group label")
    try:
        ten_lab = [chuan(labs.nth(i).locator(".label-text").first.inner_text(timeout=3000)) for i in range(labs.count())]
    except Exception:
        ten_lab = []
    da, thieu = [], []
    for ten in muon:
        try:
            if chuan(ten) not in ten_lab:  # so tên ở Python: chữ hoa/thường tiếng Việt khớp chắc chắn
                thieu.append(ten)
                continue
            lab = labs.nth(ten_lab.index(chuan(ten)))
            cb = lab.locator("[role=checkbox]").first  # trạng thái nằm ở ô #checkbox bên trong (ytcp-checkbox-lit không có aria-checked)
            if (cb.get_attribute("aria-checked") or "") != "true":
                lab.locator("ytcp-checkbox-lit").first.click(timeout=5000)  # bấm ô bên trong bị lớp ngoài chặn
                _pause(0.8, 1.5)
            if (cb.get_attribute("aria-checked") or "") == "true":
                da.append(ten)
            else:
                thieu.append(ten)
        except Exception:
            thieu.append(ten)
    try:
        nut = dlg.get_by_role("button", name=_PL_XONG)
        (nut.first if nut.count() else dlg.locator(".done-button").first).click(timeout=8000)
    except Exception:
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass
    _pause(1, 2)
    if co:
        try:
            from .config import load_settings
            set_acc(load_settings(), "youtube", a["name"], pl_youtube=co)
        except Exception:
            pass
    if da:
        res["ghi_chu"].append("danh sách phát: " + ", ".join(da))
    if thieu:
        res["ghi_chu"].append("không thấy danh sách phát «" + "», «".join(thieu) + "» trên YouTube (bác tạo trên YouTube hoặc sửa tên trong Cài đặt)")
    return co


YT_XONG = re.compile(r"Đã kiểm tra xong|Không phát hiện (thấy )?vấn đề|Checks complete|No issues found", re.I)
YT_VAN_DE = re.compile(r"Đã phát hiện vấn đề|phát hiện nội dung có bản quyền|Copyright claim|Issues found", re.I)
YT_CHUA_XONG = "YouTube chưa kiểm tra xong video"
YT_CHO_KIEM_TRA = 20  # phút chờ YouTube kiểm tra xong trước khi bấm Đăng


def _mo_ban_nhap(page, a, title) -> bool:
    """Video đã có bản nháp trên kênh (lần trước tải lên mà chưa đăng xong) -> mở bản nháp đó, không tải lại."""
    base = (a.get("url") or DEFAULT_URL["youtube"]).split("?")[0].rstrip("/")
    if "/channel/" not in base or not title:
        return False
    base = base.split("/videos")[0].split("/analytics")[0].split("/content")[0]
    page.goto(base + "/videos/short", wait_until="domcontentloaded", timeout=60000)
    _pause(6, 9)
    if _het_dang_nhap(page, "youtube"):
        raise VqError("YouTube đã đăng xuất tài khoản này. Bác vào Vườn YouTube > Tài khoản, bấm «Đăng nhập» của tài khoản này, đăng nhập xong thì app tự đăng lại.")
    try:
        rows = page.locator("ytcp-video-row").filter(has_text=title[:40]).filter(has_text=re.compile(r"Bản nháp|Draft"))
        if rows.count() == 0:
            return False
        rows.first.get_by_text(re.compile(r"Chỉnh sửa bản nháp|Edit draft")).first.click(timeout=10000)
        _pause(4, 6)
        page.locator("ytcp-uploads-dialog #next-button").first.wait_for(timeout=20000)
        return True
    except Exception:
        return False


def _yt_tinh_trang(page) -> str:
    try:
        return page.evaluate("() => { const d = document.querySelector('ytcp-uploads-dialog'); return d ? d.innerText : ''; }") or ""
    except Exception:
        return ""


def _dang_youtube(page, a, job, che_do, res, hen=None):
    title = (job.get("cart_name") or "").strip()
    co_nhap = "bản nháp" in str(job.get("result") or "").lower()
    if che_do != "soan" and co_nhap and _mo_ban_nhap(page, a, title):
        res["nhap"] = True  # đã có bản nháp: mở ra đăng tiếp, không tải lại
        _shot(page, "youtube", a["name"], "2_chi_tiet")
    else:
        _yt_tai_len(page, a, job, che_do, res)
    if che_do == "soan":
        res["ok"] = True
        return
    if res["thieu"]:
        raise VqError("Chưa điền được: " + ", ".join(res["thieu"]) + ". Không tự đăng, bác dùng «Soạn sẵn» rồi điền nốt.")
    for _ in range(3):  # Chi tiết → Thành phần video → Kiểm tra → Chế độ hiển thị
        page.locator("#next-button").first.click(timeout=15000)
        _pause(2, 3.5)
    if hen:  # hẹn giờ ngay trên YouTube (tới giờ YouTube tự công khai)
        res["hen_luc"] = _hen_lich_youtube(page, hen)
    else:
        page.locator('[name="PUBLIC"]').first.click(timeout=15000)
    _pause(1.5, 2.5)
    _shot(page, "youtube", a["name"], "3_hien_thi")
    if che_do == "thu_hen":  # chỉ kiểm tra bước hẹn giờ, không bấm Lên lịch
        res["ok"] = True
        return
    done = page.locator("#done-button").first
    end = time.time() + YT_CHO_KIEM_TRA * 60
    xong = False
    while time.time() < end:  # chờ nút sáng VÀ YouTube báo «Đã kiểm tra xong, không phát hiện vấn đề» rồi mới bấm Đăng / Lên lịch
        try:
            sang = done.get_attribute("aria-disabled") in (None, "false") and not done.get_attribute("disabled")
        except Exception:
            sang = False
        tt = _yt_tinh_trang(page)
        if YT_VAN_DE.search(tt):
            raise VqError("YouTube phát hiện vấn đề với video (ví dụ bản quyền). Tool không đăng, video để ở bản nháp. "
                          "Bác mở YouTube Studio xem chi tiết rồi tự quyết.")
        if sang and YT_XONG.search(tt):
            xong = True
            break
        time.sleep(5)
    if not xong:
        raise VqError(f"{YT_CHUA_XONG} sau {YT_CHO_KIEM_TRA} phút. Video để ở bản nháp, tool tự thử lại sau ít phút (không tải lại).")
    done.click(timeout=20000)
    _pause(4, 6)
    for _ in range(3):  # bảng «Chúng tôi vẫn đang kiểm tra nội dung…» / «Đã lên lịch video»: bấm Đã hiểu / Đóng
        try:
            nut = page.get_by_role("button", name=re.compile(r"^\s*(Đã hiểu|Got it|Đóng|Close)\s*$", re.I)).first
            if not nut.is_visible():
                break
            nut.click(timeout=5000)
            _pause(2, 3)
        except Exception:
            break
    _shot(page, "youtube", a["name"], "4_xong")
    res["ok"] = True
    res["hen"] = bool(hen)
    try:
        res["link"] = page.locator('a[href*="youtu.be"], a[href*="/shorts/"], a[href*="watch?v="]').first.get_attribute("href", timeout=4000) or ""
    except Exception:
        res["link"] = ""


_NUT_TAI = re.compile(r"Đăng video|Tải video|Tải lên|Tạo video|Đăng tải|Upload|Post video|Tạo mới|Thêm video", re.I)


SHOPEE_UP = "https://banhang.shopee.vn/creator-center/video-upload/upload"
SHOPEE_MAX = 150  # Shopee: tiêu đề + hashtag tối đa 150 ký tự
SHOPEE_HEN_NGAY = 7  # hẹn lịch trước tối đa bao nhiêu ngày (xa hơn thì để tới gần mới tải lên)
YT_HEN_NGAY = 3  # YouTube: tải lên + hẹn trước 3 ngày (đủ cho Chủ nhật / ngày lễ tắt máy)
FB_HEN_NGAY = 7  # Trang Facebook: hẹn trước 7 ngày trong Business Suite
HEN_NGAY = {"shopee": SHOPEE_HEN_NGAY, "youtube": YT_HEN_NGAY, "fbpage": FB_HEN_NGAY}
SHOPEE_HEN_SOM = 20  # còn ít hơn 20 phút thì đăng ngay, không hẹn


def _shopee_text(job) -> str:
    """Shopee chỉ có 1 ô chú thích 150 ký tự: tiêu đề (hoặc dòng đầu mô tả) + hashtag."""
    ti = (job.get("cart_name") or "").strip() or (job.get("caption") or "").strip().split("\n")[0].strip()
    tags = ["#" + t.strip().lstrip("#").replace(" ", "") for t in (job.get("hashtags") or "").split(",") if t.strip()]
    text = ti[:SHOPEE_MAX]
    for t in tags:
        if len(text) + 1 + len(t) > SHOPEE_MAX:
            break
        text += " " + t
    return text.strip()


def _o_lich(page, which):
    return page.locator(f".eds-react-{which}-picker input").first


def _hen_lich_shopee(page, t):
    """Chọn ngày giờ hẹn trên Shopee như người dùng: bấm lịch tháng, bấm ô ngày, bấm giờ/phút (phút bước 5).
    Trả về giờ hẹn thật (phút làm tròn xuống bội số 5)."""
    t = t.replace(minute=t.minute - t.minute % 5, second=0, microsecond=0)
    page.get_by_text("Lên lịch đăng bài sau", exact=True).first.click(timeout=10000)
    time.sleep(1.5)
    # --- ngày ---
    page.locator(".eds-react-date-picker__input").first.click(timeout=10000)
    pop = page.locator(".eds-react-date-picker__popup").first
    pop.wait_for(state="visible", timeout=10000)
    for _ in range(14):
        thang = pop.locator(".date-box .month").first.inner_text().strip()  # "Th12"
        nam = pop.locator(".date-box .year").first.inner_text().strip()
        m = re.search(r"\d+", thang)
        cur = int(nam) * 12 + (int(m.group(0)) if m else 0)
        want = t.year * 12 + t.month
        if cur == want:
            break
        nut = ".icon-arrow-right" if cur < want else ".icon-arrow-left"
        pop.locator(nut).first.locator("xpath=..").click(timeout=5000)
        time.sleep(0.6)
    o = pop.locator(".eds-react-date-picker__table-cell:not(.out-of-range):not(.disabled)",
                    has_text=re.compile(rf"^\s*{t.day}\s*$"))
    if o.count() == 0:
        raise VqError(f"Không đặt được giờ hẹn trên Shopee: lịch không cho chọn ngày {t:%d/%m/%Y}.")
    o.first.click(timeout=5000)
    time.sleep(1)
    # --- giờ, phút (bảng giờ có nút «Xác nhận» ở chân, phải bấm mới ghi) ---
    page.evaluate("() => { const e = document.querySelector('.eds-react-time-picker'); if (e) e.scrollIntoView({block: 'start'}); }")
    time.sleep(0.6)
    page.locator(".eds-react-time-picker__input").first.click(timeout=10000)
    panel = page.locator(".eds-react-time-picker__panel").first
    panel.wait_for(state="visible", timeout=10000)
    cot = panel.locator(".eds-react-time-picker__tp-scrollbar")
    for k, v, buoc in ((0, t.hour, 1), (1, t.minute, 5)):
        c = cot.nth(k)
        b = c.locator(".time-box", has_text=re.compile(rf"^\s*{v:02d}\s*$")).first
        try:
            b.click(timeout=5000)
        except Exception:
            pass
        time.sleep(0.6)
        for _ in range(30):  # chưa nhận thì bấm mũi tên lên/xuống của cột cho tới đúng số
            sel = c.locator(".time-box.selected").first
            try:
                cur = int(sel.inner_text(timeout=2000).strip())
            except Exception:
                break
            if cur == v:
                break
            c.locator(".btn-op-time.bottom" if cur < v else ".btn-op-time.top").first.click(timeout=3000)
            time.sleep(0.35)
    ok = page.locator(".eds-react-time-picker__footer button").first
    try:
        ok.click(timeout=5000)
    except Exception:
        ok.evaluate("b => b.click()")
    time.sleep(1)
    ngay, gio = t.strftime("%d-%m-%Y"), t.strftime("%H:%M")
    got = (_o_lich(page, "date").input_value(), _o_lich(page, "time").input_value())
    if got != (ngay, gio):
        raise VqError(f"Không đặt được giờ hẹn trên Shopee (muốn {ngay} {gio}, trang đang để {got[0]} {got[1]}).")
    return t


SHOPEE_NHE_MB = 100  # video nặng hơn thì nén bản nhẹ (1080p) trước khi tải lên: file 180MB 1440p làm Chrome sập giữa chừng


def _ban_nhe(path, log=print) -> str:
    """Video quá nặng -> bản nhẹ 1080 x 1920 (giữ nguyên tiếng) trong data/vq_nhe, dùng lại nếu đã nén. Lỗi thì dùng file gốc."""
    p = Path(path)
    try:
        if p.stat().st_size < SHOPEE_NHE_MB * 1024 * 1024:
            return str(p)
        out = DATA_DIR / "vq_nhe" / f"{slug(p.stem)}_{int(p.stat().st_mtime)}.mp4"
        if out.exists() and out.stat().st_size > 1024 * 1024:
            return str(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        for f in out.parent.glob("*.mp4"):  # dọn bản nhẹ cũ quá 3 ngày
            if time.time() - f.stat().st_mtime > 3 * 86400:
                f.unlink(missing_ok=True)
        from .video_utils import _ffmpeg
        log(f"  - Video nặng {p.stat().st_size // 1048576} MB: nén bản nhẹ 1080p trước khi tải lên Shopee...")
        tam = out.with_suffix(".tam.mp4")
        r = subprocess.run([_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(p),
                            "-vf", "scale='min(1080,iw)':-2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(tam)],
                           capture_output=True, text=True, timeout=1800, creationflags=0x08000000 if os.name == "nt" else 0)
        if r.returncode or not tam.exists():
            log("  - Nén lỗi, tải file gốc: " + (r.stderr or "")[-150:])
            return str(p)
        tam.replace(out)
        log(f"  - Bản nhẹ: {out.stat().st_size // 1048576} MB")
        return str(out)
    except Exception as e:
        log(f"  - Không nén được ({str(e)[:100]}), tải file gốc")
        return str(p)


SHOPEE_DUNG_LAI = "Cho phép dùng lại nội dung của tôi"


def _dung_lai_shopee(page, bat) -> bool:
    """Gạt nút «Cho phép dùng lại nội dung của tôi» đúng ý bác. True = nút đang đúng trạng thái."""
    def tim():
        return page.evaluate("""(chu) => {
          const t = [...document.querySelectorAll('body *')].filter(e => e.offsetParent && e.children.length <= 3 && (e.innerText || '').trim().startsWith(chu)
                                                                    && (e.innerText || '').trim().length < chu.length + 5).pop();
          if (!t) return null;
          t.scrollIntoView({block: 'center'});
          const r = t.getBoundingClientRect(), y = r.top + r.height / 2;
          const s = [...document.querySelectorAll('.eds-react-switch')].map(e => { const b = e.getBoundingClientRect(); return [Math.abs(b.top + b.height / 2 - y), e]; })
                    .sort((a, b) => a[0] - b[0])[0];
          if (!s || s[0] > 25) return null;
          document.querySelectorAll('[data-sx-dl]').forEach(e => e.removeAttribute('data-sx-dl'));
          s[1].setAttribute('data-sx-dl', '1');
          return s[1].className.includes('switch--open');
        }""", SHOPEE_DUNG_LAI)
    try:
        for _ in range(3):
            v = tim()
            if v is None or v == bool(bat):
                return v is not None
            page.locator("[data-sx-dl]").first.click(timeout=5000)
            time.sleep(1.2)
        return tim() == bool(bat)
    except Exception:
        return False


_JS_DK = """(bam) => {
  const c = [...document.querySelectorAll('input[type=checkbox]')].find(e => { let p = e;
    for (let i = 0; i < 6 && p; i++, p = p.parentElement) if (/chấp nhận/i.test(p.innerText || '') && /Điều khoản dịch vụ/i.test(p.innerText || '')) return true; });
  if (!c) return null;
  if (bam && !c.checked) { c.scrollIntoView({block: 'center'}); c.click(); }
  return c.checked;
}"""


def _dieu_khoan_shopee(page, a):
    """Tài khoản mới: Shopee bắt tích «chấp nhận Điều khoản dịch vụ Shopee Video» mới cho đăng. Chỉ tích khi bác đã bấm đồng ý trong app."""
    v = page.evaluate(_JS_DK, False)
    if v is None or v:  # tài khoản cũ không có ô này, hoặc đã tích
        return
    if not a.get("dong_y_dk"):
        raise VqError(f"{CHO_DK}: tài khoản này lần đầu đăng, Shopee yêu cầu chấp nhận Điều khoản dịch vụ Shopee Video. "
                      "Bác vào Vườn Shopee bấm «Tôi đồng ý», app tự đăng tiếp.")
    page.evaluate(_JS_DK, True)
    time.sleep(1.2)
    if not page.evaluate(_JS_DK, False):
        raise VqError("Không tích được ô chấp nhận Điều khoản dịch vụ Shopee Video.")


def dong_y_dieu_khoan(S, name) -> int:
    """Bác bấm đồng ý điều khoản Shopee Video cho tài khoản: các video kẹt vì ô này quay lại hàng chờ. Trả về số video đưa lại."""
    set_acc(S, "shopee", name, dong_y_dk=True)
    n = 0
    for j in jobs("shopee", name, ["vq_cho", "vq_loi"]):
        if can_dieu_khoan(j):
            db.update_job(j["id"], status="vq_cho", result="")
            n += 1
    return n


def can_dieu_khoan(j) -> bool:
    r = str(j.get("result") or "")
    return r.startswith(CHO_DK) or (j["status"] == "vq_loi" and r.startswith("Đã bấm Đăng nhưng trang Shopee chưa chuyển đi"))


def _dang_shopee(page, a, job, che_do, res, hen=None):
    url = a.get("url") or ""
    page.goto(url if "video-upload" in url else SHOPEE_UP, wait_until="domcontentloaded", timeout=60000)
    _pause(6, 9)
    if _het_dang_nhap(page, "shopee"):
        raise VqError("Shopee đã đăng xuất tài khoản này (hoặc cần xác minh). Bác vào Vườn Shopee > Tài khoản, bấm "
                      "«Đăng nhập» của tài khoản này, đăng nhập xong thì app tự đăng lại.")
    if "video-upload" not in page.url:
        page.goto(SHOPEE_UP, wait_until="domcontentloaded", timeout=60000)
        _pause(5, 8)
    _shot(page, "shopee", a["name"], "1_vao")
    if _het_dang_nhap(page, "shopee"):
        raise VqError("Shopee đã đăng xuất tài khoản này (trang đăng nhập hiện ra). Bác vào Vườn Shopee > Tài khoản, "
                      "bấm «Đăng nhập» của tài khoản này, đăng nhập xong thì app tự đăng lại.")
    from . import anh_dai_dien
    anh_dai_dien.tu_shopee(page, a["name"])
    _chon_tep(page, _ban_nhe(job["video_path"]), re.compile(r"Chọn Video|Chọn video|Tải lên|Upload", re.I),
              "Không chèn được video vào Shopee.")
    for _ in range(150):  # chờ tải xong (tối đa ~10 phút)
        time.sleep(4)
        body = page.evaluate("() => document.body.innerText")
        if "Tải thành công" in body:
            break
        if re.search(r"Tải lên thất bại|không hỗ trợ|quá dung lượng|Upload failed", body, re.I):
            raise VqError("Shopee báo tải video lỗi: " + (re.search(r"[^\n]*(thất bại|không hỗ trợ|quá dung lượng|failed)[^\n]*", body, re.I).group(0)[:150]))
    else:
        raise VqError("Tải video lên Shopee quá 10 phút chưa xong.")
    _shot(page, "shopee", a["name"], "2_tai_len")
    text = _shopee_text(job)
    try:
        if not _nhap(page, page.locator('[class*="CaptionInput---editor"], [contenteditable="true"]').first, text):
            res["thieu"].append("tiêu đề")
        page.keyboard.press("Escape")  # đóng gợi ý hashtag nếu có
    except Exception:
        res["thieu"].append("tiêu đề")
    cho = int(job.get("sp_dung_lai") if job.get("sp_dung_lai") is not None else 1)
    if not _dung_lai_shopee(page, cho):
        if cho:  # Shopee mặc định đang bật: không tìm thấy nút thì vẫn đăng
            res["ghi_chu"].append("không thấy nút «Cho phép dùng lại nội dung» trên Shopee")
        else:
            res["thieu"].append("tắt «Cho phép dùng lại nội dung»")
    if hen:
        res["hen_luc"] = _hen_lich_shopee(page, hen)
    _shot(page, "shopee", a["name"], "3_dien")
    if che_do == "soan":
        res["ok"] = True
        return
    if res["thieu"]:
        raise VqError("Chưa điền được: " + ", ".join(res["thieu"]) + ". Không tự đăng, bác dùng «Soạn sẵn» rồi điền nốt.")
    _dieu_khoan_shopee(page, a)
    page.get_by_role("button", name=re.compile(r"^\s*Đăng\s*$")).last.click(timeout=20000)
    for _ in range(30):
        time.sleep(2)
        if "video-upload/upload" not in page.url:
            break
        body = page.evaluate("() => document.body.innerText")
        m = re.search(r"[^\n]*(không thể|thất bại|lỗi|vi phạm)[^\n]*", body, re.I)
        if m and "Tải thành công" not in m.group(0):
            _shot(page, "shopee", a["name"], "4_loi")
            raise VqError("Shopee báo: " + m.group(0)[:150])
    _shot(page, "shopee", a["name"], "4_xong")
    if "video-upload/upload" in page.url:
        raise VqError("Đã bấm Đăng nhưng trang Shopee chưa chuyển đi. Bác mở Shopee kiểm tra video đã lên/đã hẹn chưa.")
    res["ok"] = True
    res["hen"] = bool(hen)


_FB_HOOK = """() => { if (window.__fiHook) return; window.__fiHook = 1;
  const oc = HTMLInputElement.prototype.click;
  HTMLInputElement.prototype.click = function () { if (this.type === 'file') { window.__fi = this; return; } return oc.apply(this, arguments); };
}"""
FB_REELS_TRANG = "https://business.facebook.com/latest/reels_composer?asset_id={id}"
FB_REELS_CA_NHAN = "https://www.facebook.com/reels/create"


def _fb_gan_video(page, path, nut_re):
    """Facebook tạo ô chọn file ẩn (không nằm trong trang) -> bắt ô đó lúc bấm «Thêm video», đưa thẳng đường dẫn cho Chrome."""
    try:
        if _gan_file_cdp(page, path):
            return
    except Exception:
        pass
    page.evaluate(_FB_HOOK)
    try:
        page.get_by_role("button", name=nut_re).first.click(timeout=10000)
    except Exception:
        page.get_by_text(nut_re).first.click(timeout=8000)
    time.sleep(2.5)
    try:
        page.get_by_text(re.compile(r"Tải lên từ máy tính|Upload from computer", re.I)).first.click(timeout=2000)
        time.sleep(1.5)
    except Exception:
        pass
    cdp = page.context.new_cdp_session(page)
    try:
        r = cdp.send("Runtime.evaluate", {"expression": "window.__fi || document.querySelector('input[type=file]')"})
        oid = (r.get("result") or {}).get("objectId")
        if not oid:
            raise VqError("Không thấy ô tải video lên của Facebook.")
        cdp.send("DOM.setFileInputFiles", {"files": [str(Path(path).resolve())], "objectId": oid})
    finally:
        try:
            cdp.detach()
        except Exception:
            pass


def _fb_tiep(page):
    return page.get_by_role("button", name=re.compile(r"^(Tiếp|Next)$")).last


def _fb_cho_tiep(page, giay=300) -> bool:
    for _ in range(giay // 3):
        try:
            b = _fb_tiep(page)
            if b.count() and b.get_attribute("aria-disabled") != "true":
                return True
        except Exception:
            pass
        time.sleep(3)
    return False


def _hen_lich_fb(page, t):
    """Bước Chia sẻ của Business Suite: chọn «Lên lịch», điền ngày (dd/mm/yyyy) + giờ + phút, kiểm tra lại."""
    page.get_by_role("button", name=re.compile(r"^Lên lịch$")).first.click(timeout=10000)
    time.sleep(2.5)
    o_ngay = page.locator("input[placeholder='dd/mm/yyyy']").first
    o_gio = page.get_by_role("spinbutton", name=re.compile(r"^giờ$", re.I)).first
    o_phut = page.get_by_role("spinbutton", name=re.compile(r"^phút$", re.I)).first
    if not (o_ngay.count() and o_gio.count() and o_phut.count()):
        raise VqError("Không thấy ô ngày/giờ hẹn của Facebook (giờ hẹn).")
    o_ngay.click(timeout=5000)
    page.keyboard.press("Control+A")
    page.keyboard.type(t.strftime("%d/%m/%Y"), delay=70)
    page.keyboard.press("Enter")
    time.sleep(1)
    for o, v in ((o_gio, t.strftime("%H")), (o_phut, t.strftime("%M"))):
        o.click(timeout=5000)
        page.keyboard.press("Control+A")
        page.keyboard.type(v, delay=90)
        time.sleep(0.6)
    page.keyboard.press("Tab")
    time.sleep(1)
    ngay = o_ngay.input_value() or ""
    doc = "e => (e.value || e.getAttribute('aria-valuenow') || e.getAttribute('aria-valuetext') || e.innerText || '').trim()"
    gio, phut = str(o_gio.evaluate(doc)).strip(), str(o_phut.evaluate(doc)).strip()
    _shot(page, "facebook", "hen", "gio_hen")
    if not re.search(rf"(?<!\d)0?{t.day} Tháng 0?{t.month},", ngay, re.I) and t.strftime("%d/%m/%Y") not in ngay:
        raise VqError(f"Facebook chưa nhận ngày hẹn (ô ngày đang là «{ngay}»), giờ hẹn chưa đặt được.")
    if gio.lstrip("0") != t.strftime("%H").lstrip("0") or phut.lstrip("0") != t.strftime("%M").lstrip("0"):
        raise VqError(f"Facebook chưa nhận giờ hẹn (đang là {gio}:{phut}), giờ hẹn chưa đặt được.")


def _dang_fb(page, a, job, che_do, res, hen=None):
    """Reels Facebook bằng trình duyệt: Trang (Business Suite, hẹn giờ được) hoặc trang cá nhân (tới giờ mới đăng)."""
    pf = a["pf"]
    tieu_de, mo_ta = _noi_dung(job)
    text = (mo_ta if mo_ta.startswith(tieu_de) else (tieu_de + "\n" + mo_ta).strip()) if tieu_de else mo_ta
    if pf == "fbpage":
        if not a.get("asset"):
            raise VqError("Chưa có mã Trang trong Business Suite. Bấm «Đọc thử» ở nick quản lý Trang.")
        page.goto(FB_REELS_TRANG.format(id=a["asset"]), wait_until="domcontentloaded", timeout=60000)
    else:
        page.goto(FB_REELS_CA_NHAN, wait_until="domcontentloaded", timeout=60000)
    _pause(8, 11)
    if _het_dang_nhap(page, pf):
        raise VqError("Facebook đưa ra trang đăng nhập/xác minh, dừng để an toàn. Bác mở Chrome của nick kiểm tra.")
    _shot(page, pf, a["name"], "1_vao")
    _fb_gan_video(page, job["video_path"], re.compile(r"^(Thêm video|Add video)|Tải lên|Upload", re.I))
    if not _fb_cho_tiep(page):
        _shot(page, pf, a["name"], "2_loi")
        raise VqError("Facebook xử lý video quá lâu (nút Tiếp chưa mở).")
    _shot(page, pf, a["name"], "2_tai_len")
    if text:
        try:
            box = page.locator('[role="textbox"][contenteditable="true"]').first
            _nhap(page, box, text)
        except Exception:
            res["thieu"].append("mô tả")
    het, bam = time.time() + 90, 0
    while time.time() < het and bam < 5:  # Tạo -> Chỉnh sửa -> Chia sẻ (nút Tiếp có lúc khoá tạm vì Facebook còn xử lý video: đợi, không bỏ)
        if page.get_by_role("button", name=re.compile(r"^(Chia sẻ ngay|Share now)$")).count():  # đã tới bước Chia sẻ
            break
        try:
            b = _fb_tiep(page)
            if not b.count():
                if pf != "fbpage":
                    break
                time.sleep(2)
                continue
            if b.get_attribute("aria-disabled") == "true":
                time.sleep(2)
                continue
            b.click(timeout=8000)
            bam += 1
            _pause(4, 6)
        except Exception:
            bam += 1
            time.sleep(2)
    _shot(page, pf, a["name"], "3_chia_se")
    if pf == "fbpage" and hen and not page.get_by_role("button", name=re.compile(r"^(Chia sẻ ngay|Share now|Lên lịch|Schedule)$")).count():
        _shot(page, pf, a["name"], "3_loi")
        raise VqError(FB_CHUA_TOI + ". Video chưa được đăng.")
    if che_do == "soan":
        res["ok"] = True
        return
    if res["thieu"]:
        raise VqError("Chưa điền được: " + ", ".join(res["thieu"]) + ". Không tự đăng.")
    if hen and pf == "fbpage":
        _hen_lich_fb(page, hen)
        _shot(page, pf, a["name"], "4_hen")
        if che_do == "thu_hen":
            res["ok"] = True
            return
        nut = page.get_by_role("button", name=re.compile(r"^(Lên lịch|Schedule)$")).last
        nut.click(timeout=15000)
        res["hen"], res["hen_luc"] = True, hen
    else:
        try:
            page.get_by_role("button", name=re.compile(r"^(Chia sẻ ngay|Share now)$")).first.click(timeout=5000)
            time.sleep(1.5)
        except Exception:
            pass
        page.get_by_role("button", name=re.compile(r"^(Chia sẻ|Đăng|Share|Publish|Post)$")).last.click(timeout=15000)
    for _ in range(40):  # chờ Facebook tải xong và đóng ô soạn
        time.sleep(3)
        try:
            if "reels_composer" not in page.url and "reels/create" not in page.url:
                break
            if page.get_by_text(re.compile(r"Đã lên lịch|đã được lên lịch|Đã chia sẻ|đã đăng|Thước phim của bạn", re.I)).count():
                break
        except Exception:
            pass
    else:
        _shot(page, pf, a["name"], "4_loi")
        raise VqError("Bấm " + ("Lên lịch" if hen else "Chia sẻ") + " rồi nhưng Facebook chưa xác nhận. Bác kiểm tra trên Trang (Business Suite → Nội dung).")
    _shot(page, pf, a["name"], "4_xong")
    res["ok"] = True


def dang(S, job, che_do="dang", log=print, hen=None) -> dict:
    """Đăng (hoặc soạn sẵn) 1 video. Trả về {ok, loi, thieu, link}. Đăng xong chuyển file sang ĐÃ UP."""
    from playwright.sync_api import sync_playwright
    from . import tiktok
    pf, name = job["platform"], job["channel"]
    a = acc(S, pf, name)
    res = {"ok": False, "loi": "", "thieu": [], "che_do": che_do, "link": "", "ghi_chu": []}
    try:
        if not a:
            raise VqError(f"Không thấy tài khoản «{name}» trong tool.")
        if not Path(job["video_path"]).exists() and kenh_gom(S, a):
            tim_theo_kenh(S, a)
            job = dict(job, video_path=(db.get_job(job["id"]) or job)["video_path"])
        if not Path(job["video_path"]).exists():
            from . import kho
            moi = kho.tim_lai(S, job["video_path"])  # video kho bị chuyển chỗ (kênh TikTok sang ĐÃ UP...)
            if not moi:
                raise VqError("Không thấy file video: " + job["video_path"])
            job = dict(job, video_path=moi)
        hidden = che_do in ("dang", "thu_hen")
        with tiktok.ProfileLock(key(pf, name)) as lock, sync_playwright() as p:
            ctx = _launch(p, S, key(pf, name), hidden=hidden)
            page = _page(ctx, {"youtube": "studio.youtube.com", "fbpage": "business.facebook.com", "fbnick": "facebook.com"}.get(pf, "shopee.vn"))
            try:
                if pf == "youtube":
                    _dang_youtube(page, a, job, che_do, res, hen)
                elif pf in ("fbpage", "fbnick"):
                    _dang_fb(page, a, job, che_do, res, hen)
                else:
                    _dang_shopee(page, a, job, che_do, res, hen)
                if not hidden and res["ok"]:  # soạn sẵn: giữ tab mở, chờ bác tự bấm Đăng (ngắt sớm thì Chrome đóng mất tab)
                    db.update_job(job["id"], result="Đã soạn sẵn, đang chờ bác bấm Đăng trong Chrome...")
                    try:
                        tiktok.ask_user(page, "Tool đã soạn sẵn. Bác xem lại rồi tự bấm Tiếp / Đăng trên trang. "
                                              "Đăng xong (hoặc không đăng nữa) thì bấm nút vàng →", "✅ XONG, ĐÓNG TOOL", timeout_min=40, lock=lock)
                    except Exception:
                        pass
            finally:
                if hidden:
                    ctx.close()
                    _close(pf, name)
                else:  # soạn sẵn: chỉ ngắt kết nối, giữ nguyên cửa sổ Chrome để bác bấm Đăng
                    try:
                        ctx._b.close()
                    except Exception:
                        pass
    except Exception as e:
        res["loi"] = str(e)[:300]
    gc = (" · " + "; ".join(res["ghi_chu"])) if res.get("ghi_chu") else ""
    if che_do == "dang":
        if res["ok"]:
            new = move(S, a, job["video_path"], FOLDER_DONE)
            if res.get("hen"):
                db.update_job(job["id"], status="vq_hen", video_path=new,
                              result=f"Đã tải lên {PF[pf]['ten']}, hẹn đăng {res.get('hen_luc') or hen:%H:%M %d/%m} ({PF[pf]['ten']} tự đăng, không cần mở máy)." + gc)
            else:
                db.update_job(job["id"], status="vq_xong", video_path=new, result=("Đã đăng " + res.get("link", "")).strip() + gc)
        else:
            db.update_job(job["id"], status="vq_loi", result=res["loi"])
        try:
            from . import kho
            kho.don(S)  # mọi nơi đã đăng xong -> chuyển video kho sang ĐÃ ĐĂNG HẾT
        except Exception:
            pass
    else:
        thieu = (" CHƯA ĐIỀN ĐƯỢC: " + ", ".join(res["thieu"]) + " (bác điền tay).") if res["thieu"] else ""
        db.update_job(job["id"], result=("Đã soạn sẵn trong Chrome, bác bấm Đăng. " if res["ok"] else "") + thieu + res["loi"] + gc)
    return res


def claim(job_id) -> bool:
    """Giành việc: chỉ 1 tiến trình được chuyển vq_cho → vq_dang."""
    with db.conn() as c:
        cur = c.execute("UPDATE jobs SET status='vq_dang', attempts=attempts+1, updated_at=? WHERE id=? AND status='vq_cho'",
                        (db.now_str(), job_id))
        return cur.rowcount == 1


def reset_stuck():
    """Bộ đăng khởi động lại: video đang đăng dở → vq_loi để bác kiểm tra (tránh đăng trùng)."""
    with db.conn() as c:
        # lỗi cũ «không thấy nút Lên lịch» của Trang: chưa bấm đăng nên đưa lại hàng chờ, giữ giờ hẹn
        c.execute("UPDATE jobs SET status='vq_cho', result='', attempts=0, updated_at=? WHERE status='vq_loi' AND platform='fbpage' "
                  "AND scheduled_at>? AND result LIKE 'Locator.click%' AND result LIKE '%^Lên lịch$%'",
                  (db.now_str(), datetime.now().strftime(FMT)))
        c.execute("UPDATE jobs SET status='vq_loi', result='Tool bị tắt giữa chừng. Bác mở kênh xem video đã lên chưa; chưa lên thì bấm Đăng lại.' "
                  "WHERE status='vq_dang'")


HET_LUOT = "Chờ kênh mở lại lượt tải lên"
CHO_DK = "Chờ bác đồng ý điều khoản Shopee Video"  # giữ video ở hàng chờ, bác đồng ý xong tự đăng tiếp
CHO_DN = "Chờ bác đăng nhập lại"  # kênh đã đăng xuất: giữ video ở hàng chờ, đăng nhập xong tự đăng tiếp


def _cho_dang_nhap(S, j, loi):
    """Kênh đã đăng xuất: video quay về hàng chờ (không vào VIDEO LỖI), đánh dấu tài khoản cần đăng nhập lại."""
    db.update_job(j["id"], status="vq_cho", result=f"{CHO_DN}: {loi}")
    try:
        set_acc(load_settings(), j["platform"], j["channel"], logged_in=False)
    except Exception:
        pass


TRINH_DUYET_DONG = ("has been closed", "Target closed", "Browser closed", "browser has disconnected")


FB_CHUA_TOI = "Facebook chưa mở tới bước Chia sẻ / Lên lịch"


def _thu_lai_khi_dong(j, loi) -> bool:
    """Chrome bị đóng giữa chừng (bác lỡ tắt cửa sổ, Chrome tự thoát): đưa video về hàng chờ, thử lại tối đa 3 lần."""
    if (loi or "").startswith(FB_CHUA_TOI) and int(j.get("attempts") or 0) < 3:  # chưa bấm đăng nên thử lại an toàn
        db.update_job(j["id"], status="vq_cho", result="Facebook mở chậm, tool tự thử lại.")
        return True
    if not any(k in (loi or "") for k in TRINH_DUYET_DONG) or int(j.get("attempts") or 0) >= 3:
        return False
    db.update_job(j["id"], status="vq_cho", result="Cửa sổ Chrome bị đóng giữa chừng, tool tự thử lại.")
    return True


def _vao_loi(S, jid, log=print):
    """Video lỗi hẳn (không phải chờ đăng nhập / hết lượt / tự thử lại): file trong CHƯA UP chuyển sang VIDEO LỖI. File ở nguồn khác để nguyên.
    Bác bấm «Đăng lại» thì tool đăng từ VIDEO LỖI, xong chuyển sang ĐÃ UP."""
    j = db.get_job(jid)
    a = acc(S, j["platform"], j["channel"]) if j else None
    if not a or j["status"] != "vq_loi" or not _duoc_chuyen(S, a, j["video_path"]):
        return
    try:
        moi = move(S, a, j["video_path"], FOLDER_ERR)
        if moi != j["video_path"]:
            db.update_job(jid, video_path=moi)
            log(f"  → đã chuyển {Path(moi).name} sang {FOLDER_ERR}")
    except Exception as e:
        log(f"  (chưa chuyển được video sang {FOLDER_ERR}: {str(e)[:100]})")


def _bo_cho_dang_nhap(pf, name):
    """Đăng nhập lại xong: video đang chờ đăng nhập của tài khoản này được đăng tiếp."""
    with db.conn() as c:
        c.execute("UPDATE jobs SET result='', updated_at=? WHERE status='vq_cho' AND platform=? AND channel=? AND result LIKE ?",
                  (db.now_str(), pf, name, CHO_DN + "%"))
HET_LUOT_GIO = 3


def _cho_luot(j):
    """Kênh hết lượt tải lên trong ngày: không tính là lỗi, trả video về hàng chờ; bộ đăng nghỉ kênh này 3 tiếng rồi thử lại."""
    db.update_job(j["id"], status="vq_cho", video_path=j["video_path"],
                  result=f"{HET_LUOT}: {PF[j['platform']]['ten']} báo đã hết lượt tải video trong ngày. Tool tự thử lại sau {HET_LUOT_GIO} tiếng.")


def doi_lich_lo(now=None, log=print) -> int:
    """Máy tắt / mở muộn làm lỡ giờ đăng: dời cả hàng chờ của kênh đó lùi lại, giữ thứ tự, để ngày nào cũng có video.
    - Hôm nay kênh chưa có video nào -> video lỡ giờ đăng bù ngay (khung giờ sau trong ngày).
    - Hôm nay đã có video -> qua ngày mai. Các video sau lùi theo cùng số ngày."""
    now = now or datetime.now()
    hom = now.date()
    nhom = {}
    for j in db.list_jobs(["vq_cho", "vq_lo"]):
        if j.get("platform") in PF and j.get("scheduled_at"):
            nhom.setdefault((j["platform"], j["channel"]), []).append(j)
    n = 0
    for (pf, ch), js in nhom.items():
        js.sort(key=lambda x: x["scheduled_at"])
        dau = js[0]
        t0 = datetime.strptime(dau["scheduled_at"], FMT)
        if dau["status"] == "vq_cho":
            if t0 > now - timedelta(minutes=QUA_HAN_PHUT if pf != "youtube" else 30):
                continue
            if str(dau.get("result") or "").startswith(YT_CHUA_XONG) and str(dau.get("updated_at") or "") >= (now - timedelta(hours=1)).strftime(FMT):
                continue  # đang chờ YouTube kiểm tra, không phải lỡ giờ
        with db.conn() as c:  # ngày đã có video của kênh: đã đăng hôm nay hoặc đã hẹn sẵn trên kênh
            co = {r[0][:10] for r in c.execute("SELECT updated_at FROM jobs WHERE platform=? AND channel=? AND status='vq_xong' AND updated_at LIKE ?",
                                               (pf, ch, hom.strftime("%Y-%m-%d") + "%"))}
            co |= {r[0][:10] for r in c.execute("SELECT scheduled_at FROM jobs WHERE platform=? AND channel=? AND status='vq_hen' AND scheduled_at>=?",
                                                (pf, ch, hom.strftime("%Y-%m-%d")))}
        truoc_cu = truoc_moi = None
        n0 = n
        for j in js:
            t = datetime.strptime(j["scheduled_at"], FMT)
            if truoc_moi is None:
                ngay = max(t.date(), hom)
            else:  # giữ nhịp: cùng ngày cũ -> cùng ngày mới, khác ngày -> ngày trống kế tiếp (không bỏ trống ngày nào)
                ngay = max(t.date(), truoc_moi + timedelta(days=0 if t.date() == truoc_cu else 1))
            while True:
                moi = datetime.combine(ngay, t.time())
                if ngay.strftime("%Y-%m-%d") in co and (truoc_moi is None or ngay != truoc_moi or t.date() != truoc_cu):
                    ngay += timedelta(days=1)
                    continue
                if moi < now:
                    if ngay == hom and hom.strftime("%Y-%m-%d") not in co:
                        moi = max(moi, now + timedelta(minutes=3))
                    else:
                        ngay += timedelta(days=1)
                        continue
                break
            truoc_cu, truoc_moi = t.date(), ngay
            if moi.strftime(FMT) != j["scheduled_at"] or j["status"] != "vq_cho":
                ghi = j.get("result") or ""
                if j is dau:
                    ghi = f"Lỡ giờ {t:%H:%M %d/%m} (máy tắt hoặc mở muộn) → tool tự dời sang {moi:%H:%M %d/%m}."
                    if "bản nháp" in str(j.get("result") or "").lower():
                        ghi += " Đã có bản nháp trên YouTube."
                db.update_job(j["id"], status="vq_cho", scheduled_at=moi.strftime(FMT), result=ghi)
                n += 1
        if n > n0:
            log(f"↻ {PF[pf]['ten']} · {ch}: lỡ giờ, đã dời {len(js)} video lùi lại (video đầu sang {datetime.strptime(db.get_job(dau['id'])['scheduled_at'], FMT):%H:%M %d/%m}).")
    return n


def _kenh_nghi(now) -> tuple:
    """(kênh vừa lỗi: tạm không tải hẹn lịch, kênh hết lượt / đăng xuất / chờ điều khoản: tạm không đăng gì)."""
    moc = (now - timedelta(minutes=30)).strftime(FMT)
    with db.conn() as c:  # kênh vừa lỗi trong 30 phút -> tạm ngưng tải hẹn lịch (tránh lỗi dây chuyền cả loạt video)
        hen_loi = {(r[0], r[1]) for r in c.execute("SELECT DISTINCT platform, channel FROM jobs WHERE status='vq_loi' AND updated_at>=?", (moc,))}
        moc_luot = (now - timedelta(hours=HET_LUOT_GIO)).strftime(FMT)  # kênh hết lượt tải lên trong ngày -> nghỉ vài tiếng rồi thử lại
        het_luot = {(r[0], r[1]) for r in c.execute("SELECT DISTINCT platform, channel FROM jobs WHERE status='vq_cho' AND result LIKE ? AND updated_at>=?",
                                                       (HET_LUOT + "%", moc_luot))}
        het_luot |= {(r[0], r[1]) for r in c.execute("SELECT DISTINCT platform, channel FROM jobs WHERE status='vq_cho' AND result LIKE ?",
                                                        (CHO_DN + "%",))}  # kênh đã đăng xuất: chờ bác đăng nhập lại
        het_luot |= {(r[0], r[1]) for r in c.execute("SELECT DISTINCT platform, channel FROM jobs WHERE status='vq_cho' AND result LIKE ?",
                                                        (CHO_DK + "%",))}
    return hen_loi, het_luot


def con_viec(S, now=None) -> str:
    """Shopee / YouTube / Trang còn việc cần máy mở trong hôm nay? (nút Tự tắt máy hỏi). Bỏ qua kênh đang phải chờ bác."""
    now = now or datetime.now()
    gan = (now - timedelta(hours=1)).strftime(FMT)
    if any(str(j.get("updated_at") or "") >= gan for j in db.list_jobs(["vq_dang", "vq_ai"])):
        return "đang đăng / viết nội dung Shopee, YouTube"
    het_luot = _kenh_nghi(now)[1]
    n = 0
    for j in db.list_jobs(["vq_cho"]):
        k = (j.get("platform"), j.get("channel"))
        if k[0] not in PF or not j.get("scheduled_at") or k in het_luot or not acc(S, *k):
            continue
        t = datetime.strptime(j["scheduled_at"], FMT)
        som = (k[0] in HEN_NGAY and t <= now + timedelta(days=HEN_NGAY[k[0]])
               and not str(j.get("result") or "").startswith("Không hẹn được"))
        n += som or t.date() <= now.date()
    return f"còn {n} video Shopee / YouTube chưa tải lên" if n else ""


def chay_den_gio(S, log=print):
    """Bộ đăng tự động gọi mỗi vòng (mỗi lần làm 1 video).
    Shopee và YouTube: như TikTok, video đã duyệt được tải lên sớm và HẸN GIỜ ngay trên kênh (tới giờ kênh tự đăng)."""
    now = datetime.now()
    hom = now.strftime("%Y-%m-%d")
    with db.conn() as c:  # video đã hẹn trên kênh, qua giờ hẹn -> coi như đã đăng
        c.execute("UPDATE jobs SET status='vq_xong', updated_at=? WHERE status='vq_hen' AND scheduled_at!='' AND scheduled_at<=?",
                  (db.now_str(), now.strftime(FMT)))
    hen_loi, het_luot = _kenh_nghi(now)
    doi_lich_lo(now, log)
    for j in sorted(db.list_jobs(["vq_cho"]), key=lambda x: x.get("scheduled_at") or ""):
        if j.get("platform") not in PF or not j.get("scheduled_at"):
            continue
        t = datetime.strptime(j["scheduled_at"], FMT)
        a = acc(S, j["platform"], j["channel"])
        if not a or (j["platform"], j["channel"]) in het_luot:
            continue
        if str(j.get("result") or "").startswith(YT_CHUA_XONG) and str(j.get("updated_at") or "") >= (now - timedelta(minutes=10)).strftime(FMT):
            continue
        sp_hen = (j["platform"] in HEN_NGAY and t > now + timedelta(minutes=SHOPEE_HEN_SOM)
                  and t <= now + timedelta(days=HEN_NGAY[j["platform"]]) and not str(j.get("result") or "").startswith("Không hẹn được"))
        if sp_hen:
            if (j["platform"], j["channel"]) in hen_loi:
                continue
            if not claim(j["id"]):
                continue
            log(f"▶ #{j['id']} {PF[j['platform']]['ten'].upper()} · {j['channel']} · {Path(j['video_path']).name} · hẹn {t:%H:%M %d/%m}")
            r = dang(S, db.get_job(j["id"]), "dang", log, hen=t)
            ten = PF[j["platform"]]["ten"]
            if not r["ok"] and "đã đăng xuất" in r["loi"]:
                _cho_dang_nhap(S, j, r["loi"])
            elif not r["ok"] and r["loi"].startswith(CHO_DK):
                db.update_job(j["id"], status="vq_cho", result=r["loi"])
            elif not r["ok"] and _thu_lai_khi_dong(db.get_job(j["id"]), r["loi"]):
                r["thu_lai"] = True
            elif not r["ok"] and "hết lượt tải" in r["loi"]:
                _cho_luot(j)
            elif not r["ok"] and YT_CHUA_XONG in r["loi"]:
                db.update_job(j["id"], status="vq_cho", result=r["loi"])
            elif not r["ok"] and "giờ hẹn" in r["loi"]:  # kênh không nhận giờ hẹn -> để tới giờ đăng thẳng
                db.update_job(j["id"], status="vq_cho", result=f"Không hẹn được trên {ten}: " + r["loi"] + " → tới giờ tool đăng thẳng.")
            _vao_loi(S, j["id"], log)
            log("  " + (f"✔ đã hẹn trên {ten}" if r["ok"] else "✖ " + r["loi"]))
            return j, r
        if now < t:
            continue
        with db.conn() as c:
            dem = c.execute("SELECT COUNT(*) FROM jobs WHERE platform=? AND channel=? AND status='vq_xong' AND updated_at LIKE ?",
                            (j["platform"], j["channel"], hom + "%")).fetchone()[0]
        if dem >= int(a.get("per_day") or PF[j["platform"]]["tối_đa"]):
            continue
        if not claim(j["id"]):
            continue
        log(f"▶ #{j['id']} {PF[j['platform']]['ten'].upper()} · {j['channel']} · {Path(j['video_path']).name}")
        r = dang(S, db.get_job(j["id"]), "dang", log)
        if not r["ok"] and "đã đăng xuất" in r["loi"]:
            _cho_dang_nhap(S, j, r["loi"])
        elif not r["ok"] and r["loi"].startswith(CHO_DK):
            db.update_job(j["id"], status="vq_cho", result=r["loi"])
        elif not r["ok"] and _thu_lai_khi_dong(db.get_job(j["id"]), r["loi"]):
            r["thu_lai"] = True
        elif not r["ok"] and "hết lượt tải" in r["loi"]:
            _cho_luot(j)
        elif not r["ok"] and YT_CHUA_XONG in r["loi"]:
            db.update_job(j["id"], status="vq_cho", result=r["loi"])
        _vao_loi(S, j["id"], log)
        log("  " + ("✔ đã đăng" if r["ok"] else "✖ " + r["loi"]))
        return j, r
    return None


def nhan_trang_thai(j) -> str:
    """Trạng thái dễ hiểu cho thông báo Telegram."""
    ten = PF.get(j.get("platform"), {}).get("ten", "")
    st_ = j.get("status")
    if st_ == "vq_hen":
        return f"Đã tải lên và hẹn giờ trên {ten} ({ten} tự đăng)"
    if st_ == "vq_xong":
        return f"Đã đăng lên {ten}"
    return str(j.get("result") or st_ or "")[:120]
