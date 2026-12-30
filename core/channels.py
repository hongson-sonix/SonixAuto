"""Thư mục theo kênh:  <gốc>\\TIKTOK\\<Kênh>\\CHƯA UP | ĐÃ UP | VIDEO LỖI   và   <gốc>\\NHẠC NỀN"""
import shutil
import time
from datetime import datetime
from pathlib import Path

from .config import (AUDIO_EXTS, FOLDER_COVER, FOLDER_DONE, FOLDER_ERR, FOLDER_MUSIC, FOLDER_TODO, VIDEO_EXTS)


def _vu():
    """video_utils bản mới (app đang chạy có thể còn giữ bản cũ chưa có la_ngang -> nạp lại)."""
    from . import video_utils as vu
    if not hasattr(vu, "doc_truoc"):
        import importlib
        vu = importlib.reload(vu)
    return vu


TIKTOK = "TIKTOK"


def ten_thu_muc(name) -> str:
    """Tên thư mục của kênh / nick / Trang: in hoa hết. Tên hiện trong app giữ nguyên."""
    return str(name).strip().upper()


def ten_dung_rieng(name) -> bool:
    """Tên trùng thư mục lớn của app: không coi <gốc>/<tên> là thư mục kênh cũ."""
    return str(name).strip().upper() in (TIKTOK, "FACEBOOK", "SHOPEE", "YOUTUBE", "KHO VIDEO", "REUP DOUYIN", FOLDER_MUSIC.upper(), FOLDER_COVER.upper())


def channel_dir(root, name) -> Path:
    """<gốc>/TIKTOK/<TÊN KÊNH>. Kênh chưa gom được (thư mục cũ <gốc>/<kênh> đang bận) thì vẫn dùng chỗ cũ, lần mở app sau gom (core/gom_kenh.py)."""
    moi, cu = Path(root) / TIKTOK / ten_thu_muc(name), Path(root) / name
    return cu if not ten_dung_rieng(name) and not moi.is_dir() and cu.is_dir() else moi


def ensure_structure(root, channels) -> list:
    """Tạo thư mục còn thiếu. Trả về danh sách thư mục vừa tạo."""
    created = []
    if not root:
        return created
    dirs = [Path(root) / FOLDER_MUSIC, Path(root) / FOLDER_COVER]
    for ch in channels:
        for sub in (FOLDER_TODO, FOLDER_DONE, FOLDER_ERR):
            dirs.append(channel_dir(root, ch["name"]) / sub)
    for d in dirs:
        if not d.exists():
            d.mkdir(parents=True, exist_ok=True)
            created.append(str(d))
    return created


def _ngay(name: str):
    """Tên thư mục ngày '13.11.2026' -> (2026, 11, 13); không phải ngày -> None."""
    import re
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", name.strip())
    return (int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None


def todo_videos(root, name, goc=False) -> list:
    """Video chờ đăng: file nằm thẳng trong CHƯA UP (theo giờ sửa) rồi tới các thư mục ngày (vd CHƯA UP\\13.11.2026\\01.mp4,
    do Sonix Edit Video xuất ra), ngày cũ trước, trong mỗi ngày theo số thứ tự 01, 02, 03...
    Kênh có đặt «Nguồn khác» thì lấy video ở đó thay cho CHƯA UP (goc=True: chỉ xem CHƯA UP)."""
    la_ngang = _vu().la_ngang
    from . import nguon_khac
    if not goc and nguon_khac.lay("tiktok", name)[0]:
        out = nguon_khac.video_moi("tiktok", name)
        _vu().doc_truoc(out)
        return [p for p in out if not la_ngang(p)]
    d = channel_dir(root, name) / FOLDER_TODO
    if not d.is_dir():
        return []
    out = sorted([p for p in d.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS],
                 key=lambda p: p.stat().st_mtime)
    for sub in sorted((p for p in d.iterdir() if p.is_dir() and _ngay(p.name)), key=lambda p: _ngay(p.name)):
        out += sorted([p for p in sub.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS], key=lambda p: p.name)
    _vu().doc_truoc(out)
    return [p for p in out if not la_ngang(p)]  # video ngang chỉ đăng YouTube (qua Kho video), TikTok bỏ qua


def thu_muc_ngay(root, name, ngay=None) -> Path:
    """CHƯA UP\\<dd.mm.yyyy> của kênh (tạo nếu chưa có)."""
    ngay = ngay or datetime.now()
    d = channel_dir(root, name) / FOLDER_TODO / ngay.strftime("%d.%m.%Y")
    d.mkdir(parents=True, exist_ok=True)
    return d


def so_tiep(d: Path) -> str:
    """Số thứ tự kế tiếp trong thư mục ngày: 01, 02, ... Tính cả số của video đã đăng / đang xử lý từng nằm trong
    thư mục này (theo lịch sử đăng) để video mới không trùng tên video cũ. Không dùng file đếm riêng."""
    import re
    n = 0
    try:
        (d / ".sonix_so_thu_tu").unlink()  # file đếm của bản cũ: bỏ
    except OSError:
        pass
    for p in d.iterdir():
        m = re.match(r"(\d+)", p.stem)
        if m and p.suffix.lower() in VIDEO_EXTS:
            n = max(n, int(m.group(1)))
    try:
        from . import db
        goc = str(d).rstrip("\\/") + "\\"
        with db.conn() as c:
            for (vp,) in c.execute("SELECT video_path FROM jobs WHERE video_path LIKE ?", (goc.replace("%", "") + "%",)):
                p = Path(vp)
                m = re.match(r"(\d+)", p.stem)
                if m and str(p.parent).rstrip("\\/").lower() == str(d).rstrip("\\/").lower():
                    n = max(n, int(m.group(1)))
    except Exception:
        pass
    return f"{n + 1:02d}"


def music_files(root) -> list:
    d = Path(root) / FOLDER_MUSIC if root else None
    if not d or not d.is_dir():
        return []
    return sorted([p for p in d.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS])


def _unique(dst: Path) -> Path:
    if not dst.exists():
        return dst
    return dst.with_name(f"{dst.stem}_{int(time.time())}{dst.suffix}")


def move_to(video_path, root, channel, folder) -> str:
    """Chuyển video sang thư mục (ĐÃ UP / VIDEO LỖI / CHƯA UP) của kênh. Trả về đường dẫn mới."""
    src = Path(video_path)
    if not src.exists():
        return str(src)
    from . import nguon_khac
    if nguon_khac.giu_nguyen("tiktok", channel, src):  # video ở «Nguồn khác»: để nguyên chỗ cũ, chỉ ghi nhớ
        nguon_khac.nho_xong("tiktok", channel, src, xong=folder != FOLDER_TODO)
        return str(src)
    dst_dir = channel_dir(root, channel) / folder
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = _unique(dst_dir / src.name)
    shutil.move(str(src), str(dst))
    from . import db
    db.rename_video_path(str(src), str(dst))  # nơi khác (YouTube, Shopee gom từ kênh này) cũng đang chờ đăng file này: đi theo chỗ mới
    return str(dst)


def write_error_note(video_path, message):
    """Ghi file .LOI.txt cạnh video trong VIDEO LỖI (video ở «Nguồn khác» thì không ghi gì vào thư mục của bác)."""
    if Path(video_path).parent.name != FOLDER_ERR:
        return
    try:
        note = Path(video_path).with_suffix(".LOI.txt")
        note.write_text(f"{datetime.now():%d/%m/%Y %H:%M}\n{message}\n", encoding="utf-8")
    except Exception:
        pass


def drives() -> list:
    """Các ổ đĩa đang có trên máy (Windows), vd ['C:', 'F:']."""
    import os
    import string
    if os.name != "nt":
        return []
    return [f"{d}:" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]


def default_root(name="SONIX_UP_VIDEO") -> str:
    """Gợi ý thư mục gốc theo ổ có thật: ổ D nếu có, không thì ổ đang cài tool (nếu không phải C), không thì ổ đầu
    tiên khác C, cuối cùng là C."""
    from .config import BASE_DIR
    ds = drives()
    if not ds:
        return str(Path.home() / name)
    app_drive = str(BASE_DIR)[:2].upper()
    pick = "D:" if "D:" in ds else app_drive if app_drive in ds and app_drive != "C:" else \
        next((d for d in ds if d != "C:"), "C:")
    return f"{pick}\\{name}"


def check_root(path) -> str:
    """'' nếu dùng được, không thì câu báo lỗi dễ hiểu (vd ổ đĩa không có trên máy)."""
    p = str(path or "").strip()
    if not p:
        return "Chưa nhập thư mục."
    ds = drives()
    if ds and len(p) >= 2 and p[1] == ":" and f"{p[0].upper()}:" not in ds:
        return (f"Máy này không có ổ {p[0].upper()}:. Các ổ đang có: {', '.join(ds)}. "
                f"Sửa lại thư mục, ví dụ {default_root()}, hoặc bấm Chọn.")
    return ""
