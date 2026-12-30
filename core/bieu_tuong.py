"""Tô màu thư mục video trên Windows cho dễ nhìn: mỗi nền tảng 1 màu, thư mục kênh có ảnh đại diện, CHƯA UP xanh dương, ĐÃ UP xanh lá, VIDEO LỖI đỏ.

Cách làm: mỗi thư mục có file ẩn desktop.ini trỏ tới biểu tượng .ico app tự vẽ trong data/bieu_tuong. Không đụng video. Thư mục bác tự đổi
biểu tượng (desktop.ini không phải của app) thì để nguyên. Chỉ ghi lại khi có thay đổi."""
import hashlib
import io
import sys
import threading
from pathlib import Path

from .config import DATA_DIR, FOLDER_DONE, FOLDER_ERR, FOLDER_TODO, slug

DIR = DATA_DIR / "bieu_tuong"
DAU = "[SonixAuto]"
LON = {"TIKTOK": ("#161823", "not"), "FACEBOOK": ("#1877F2", "f"), "SHOPEE": ("#EE4D2D", "tui"), "YOUTUBE": ("#E62117", "phat"),
       "KHO VIDEO": ("#7C3AED", "phat"), "REUP DOUYIN": ("#0F9AA8", "lap"), "NHẠC NỀN": ("#D6408F", "not"), "ẢNH BÌA": ("#C98A0B", "anh")}
CON = {FOLDER_TODO: ("#3B82F6", "len"), FOLDER_DONE: ("#22A45D", "tich"), FOLDER_ERR: ("#DC3545", "loi"),
       "ẢNH BÀI ĐĂNG": ("#C98A0B", "anh"), "ẢNH": ("#C98A0B", "anh")}
AVATAR = {"TIKTOK": ("tiktok",), "SHOPEE": ("shopee",), "YOUTUBE": ("youtube",), "FACEBOOK": ("trang", "nick")}


def _sang(mau, k):
    r, g, b = (int(mau[i:i + 2], 16) for i in (1, 3, 5))
    return tuple(int(x + (255 - x) * k) for x in (r, g, b)) + (255,)


def _hinh(d, kieu):
    """Hình trắng giữa thư mục (khung 512)."""
    W = "white"
    if kieu == "not":
        d.ellipse((168, 332, 248, 402), fill=W)
        d.rectangle((224, 200, 248, 368), fill=W)
        d.polygon([(224, 196), (336, 222), (336, 270), (224, 244)], fill=W)
    elif kieu == "f":
        d.rounded_rectangle((232, 206, 278, 412), 8, fill=W)
        d.rectangle((196, 280, 320, 320), fill=W)
        d.rounded_rectangle((232, 196, 328, 238), 20, fill=W)
    elif kieu == "tui":
        d.rounded_rectangle((166, 262, 346, 406), 18, fill=W)
        d.arc((206, 196, 306, 326), 180, 360, fill=W, width=20)
    elif kieu == "phat":
        d.polygon([(200, 204), (200, 400), (356, 302)], fill=W)
    elif kieu == "lap":
        d.arc((166, 208, 346, 388), 30, 320, fill=W, width=30)
        d.polygon([(306, 190), (370, 262), (288, 278)], fill=W)
    elif kieu == "anh":
        d.rounded_rectangle((156, 216, 356, 390), 18, outline=W, width=20)
        d.polygon([(178, 372), (236, 292), (274, 338), (304, 306), (336, 372)], fill=W)
        d.ellipse((276, 244, 312, 280), fill=W)
    elif kieu == "len":
        d.polygon([(256, 194), (346, 296), (166, 296)], fill=W)
        d.rectangle((228, 290, 284, 404), fill=W)
    elif kieu == "tich":
        d.line([(170, 304), (236, 372), (346, 236)], fill=W, width=44, joint="curve")
    elif kieu == "loi":
        d.rounded_rectangle((232, 196, 280, 338), 16, fill=W)
        d.ellipse((228, 358, 284, 412), fill=W)


def _ve(mau, kieu="", anh=None):
    """Ảnh .ico của 1 thư mục (bytes)."""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((28, 76, 250, 220), 30, fill=_sang(mau, .28))
    d.rounded_rectangle((28, 116, 484, 440), 30, fill=_sang(mau, .28))
    d.rounded_rectangle((28, 160, 484, 448), 30, fill=_sang(mau, 0))
    if anh:
        n = 270
        a = Image.open(anh).convert("RGB")
        c = min(a.size)
        a = a.crop(((a.width - c) // 2, (a.height - c) // 2, (a.width + c) // 2, (a.height + c) // 2)).resize((n, n), Image.LANCZOS)
        m = Image.new("L", (n * 2, n * 2), 0)
        ImageDraw.Draw(m).ellipse((0, 0, n * 2 - 1, n * 2 - 1), fill=255)
        d.ellipse((256 - n // 2 - 12, 304 - n // 2 - 12, 256 + n // 2 + 12, 304 + n // 2 + 12), fill="white")
        im.paste(a, (256 - n // 2, 304 - n // 2), m.resize((n, n), Image.LANCZOS))
    else:
        _hinh(d, kieu)
    b = io.BytesIO()
    im.resize((256, 256), Image.LANCZOS).save(b, "ICO", sizes=[(x, x) for x in (16, 24, 32, 48, 64, 128, 256)])
    return b.getvalue()


def _ico(ten, mau, kieu="", anh=None) -> Path:
    """File .ico (vẽ 1 lần; ảnh đại diện đổi thì tên file đổi theo để Windows không giữ hình cũ)."""
    ma = hashlib.md5((f"v1{mau}{kieu}").encode() + (Path(anh).read_bytes() if anh else b"")).hexdigest()[:8]
    f = DIR / f"{ten}_{ma}.ico"
    if not f.exists():
        DIR.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_bytes(_ve(mau, kieu, anh))
        tmp.replace(f)
    return f


def _thuoc_tinh(p, them=0, bo=0):
    import ctypes
    k = ctypes.windll.kernel32
    k.GetFileAttributesW.restype = ctypes.c_uint32
    a = k.GetFileAttributesW(str(p))
    if a != 0xFFFFFFFF:
        k.SetFileAttributesW(str(p), (a | them) & ~bo)


def _gan(d: Path, ico: Path) -> bool:
    ini = d / "desktop.ini"
    nd = f"[.ShellClassInfo]\r\nIconResource={ico},0\r\n{DAU}\r\nv=1\r\n"
    if ini.exists():
        try:
            cu = ini.read_bytes().decode("utf-16")
        except Exception:
            return False  # desktop.ini của Windows / của bác: không đụng
        if DAU not in cu:
            return False
        if cu == nd:
            return False
    win = sys.platform == "win32"
    if win and ini.exists():
        _thuoc_tinh(ini, bo=0x2 | 0x4)  # file ẩn thì Windows không cho ghi đè
    ini.write_bytes(nd.encode("utf-16"))
    if win:
        import ctypes
        _thuoc_tinh(ini, them=0x2 | 0x4)
        _thuoc_tinh(d, them=0x1)  # Windows chỉ đọc desktop.ini khi thư mục có dấu này (vẫn chép, xoá file bình thường)
        ctypes.windll.shell32.SHChangeNotify(0x00002000, 0x0005, ctypes.c_wchar_p(str(d)), None)
    return True


def to_mau(S) -> int:
    """Gắn biểu tượng cho mọi thư mục trong thư mục gốc. Trả về số thư mục vừa đổi."""
    from . import anh_dai_dien
    r = Path((S.get("root_folder") or "").strip() or "?")
    if not r.is_dir():
        return 0
    n = 0
    for ten, (mau, kieu) in LON.items():
        d = r / ten
        if not d.is_dir():
            continue
        viec = [(d, slug(ten), mau, kieu, None)]
        if ten in AVATAR:
            for k in (x for x in d.iterdir() if x.is_dir()):
                anh = next((f for f in (anh_dai_dien.tep(l, k.name) for l in AVATAR[ten]) if f.exists()), None)
                viec.append((k, f"{slug(ten)}_{slug(k.name)}" if anh else slug(ten), mau, "" if anh else kieu, anh))
                viec += [(k / c, slug(c), m, h, None) for c, (m, h) in CON.items() if (k / c).is_dir()]
        for p, tep, m, h, anh in viec:
            try:
                n += _gan(p, _ico(tep, m, h, anh))
            except Exception:
                pass
    return n


def chay_nen(S):
    if sys.platform == "win32":
        threading.Thread(target=to_mau, args=(dict(S),), daemon=True, name="to-mau-thu-muc").start()
