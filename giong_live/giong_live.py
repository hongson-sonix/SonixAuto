"""Giọng Live: đọc câu trả lời khách bằng giọng chủ shop, chạy CẠNH Kid TE (không sửa file nào của Kid TE).

Bình luận mới (Kid TE ghi lại) -> bộ não Kid TE soạn câu -> OmniVoice đọc -> nhỏ tiếng video, phát giọng, to lại.
Chạy bằng Python của bộ OmniVoice. Giao diện: http://127.0.0.1:8795
"""
import atexit
import importlib.util
import json
import os
import re
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.request
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

GOC = Path(__file__).resolve().parent
sys.path.insert(0, str(GOC / "thu_vien"))
CONG = 8795
KIDTE = "http://127.0.0.1:8793"
FILE_CAI_DAT = GOC / "cai_dat.json"
FILE_AM_LUONG = GOC / "am_luong_goc.json"  # còn file này = lần trước tắt ngang khi đang nhỏ tiếng
MAC_DINH = {
    "file_doc": r"D:\Sonix Auto\core\giong_cua_toi_doc.py",
    "thu_muc_giong": r"D:\OmniVoice\giong_son",
    "toc_do": 1.05,
    "so_buoc": 16,             # 16 nhanh, 32 kỹ hơn nhưng chậm hơn
    "nguon_video": "obs64.exe",  # chương trình đang phát video, sẽ được nhỏ tiếng
    "muc_nho": 15,             # % âm lượng còn lại khi đang trả lời
    "cho_toi_da": 3,           # số câu xếp hàng
    "qua_han": 60,             # bình luận cũ hơn số giây này thì bỏ
    "tu_ghim": True,
    "video": [],               # các file video phát lần lượt rồi lặp lại
    "kidte_cu": None,          # nguồn nghe cũ của Kid TE, để trả lại khi đóng cửa sổ video
    # mã sản phẩm -> các từ khách hay gọi. Sửa được trên giao diện.
    "tu_khoa": {
        "1735265643204216780": "tc01, tc 01, kích rễ, giâm cành",
        "1736657375805474764": "top bo, bo tri one",
        "1737113996754782156": "đạm cá, đạm cá amino",
        "1735265608668055500": "đạm cá 5 lít, đạm cá can, can đạm cá",
        "1735265643204347852": "combo đạm cá, combo humic",
        "1735265643203758028": "bám dính",
        "1736657927047972812": "sâu đất, sùng đất",
        "1735265643203823564": "humic",
        "1732092468247889868": "bọ trĩ, nofara, no fa ra",
        "1735265643204413388": "nano đồng, rong rêu, nấm hồng",
        "1735265643205068748": "canxi, canxi bo",
        "1737114974649878476": "humic diamon, humic bột",
        "1735017888122111948": "npk 33, mig 38, 33-11-11",
        "1735265608667596748": "furagin, nấm khuẩn",
        "1735265643204151244": "amino siêu xanh",
        "1735265608667924428": "nano kali, kali bo",
        "1735265608667072460": "magie",
        "1735265643204020172": "nano lân",
    },
}


# ------------------------------------------------------------------ chữ
def sua_loi_doc(s: str) -> str:
    """Đổi ký hiệu trong câu chat thành chữ đọc được (số và đơn vị do giong_cua_toi_doc lo)."""
    s = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200d]", " ", s)
    s = re.sub(r"(?<=\d)\s*[–—-]\s*(?=\d)", " đến ", s)
    s = re.sub(r"\bTC\s*0?1\b", "tê xê không một", s, flags=re.I)
    s = re.sub(r"\bNPK\b", "en pê ca", s, flags=re.I)
    s = re.sub(r"\bBVTV\b", "bảo vệ thực vật", s, flags=re.I)
    s = re.sub(r"\bTik\s*Tok\b", "tích tóc", s, flags=re.I)
    s = re.sub(r"\s*/\s*lần\b", " một lần", s, flags=re.I)
    s = re.sub(r"(?<=[\w%])\s*/\s*(?=\d)", " cho ", s)
    return re.sub(r"\s+", " ", s).strip()


def nen_tra_loi(x: dict, bay_gio: float, qua_han: float) -> str:
    """'' nếu bình luận nên trả lời bằng giọng, ngược lại là lý do bỏ qua."""
    if x.get("is_host"):
        return "bình luận của shop"
    if x.get("ai_enabled"):
        return "Kid TE đang tự trả lời bằng chữ"
    if x.get("reply_text"):
        return "đã trả lời"
    chu = re.sub(r"[\W_]+", "", re.sub(r"@\S+", "", x.get("text") or ""))
    if len(chu) < 2:
        return "không có nội dung"
    try:
        t = datetime.fromisoformat(str(x.get("ts")).replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
    except ValueError:
        return "không rõ giờ"
    return "bình luận cũ" if bay_gio - t.timestamp() > qua_han else ""


def khong_dau(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d"))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " " + re.sub(r"[\W_]+", " ", s).strip() + " "


def tim_san_pham(hoi: str, tu_khoa: dict, san_pham: list) -> dict:
    """Sản phẩm khách GỌI TÊN trong câu hỏi (nhắc trước thì lấy trước), {} nếu không nhắc.
    Không dùng sản phẩm Kid TE đoán: khách chỉ chào nó vẫn đoán ra một sản phẩm."""
    h = khong_dau(hoi)
    m = re.search(r" (?:ma|gio|so|sp|san pham)(?: so)? (\d{1,2}) (?!lit|chai|binh|goi|can|kg|ml|cay|ngay|goc)", h)
    if m:
        for sp in san_pham:
            if sp.get("bag_index") == int(m.group(1)):
                return sp
    tot = None
    for sp in san_pham:
        for tu in str(tu_khoa.get(sp["product_id"], "")).split(","):
            k = khong_dau(tu)
            vt = h.find(k) if k.strip() else -1
            if vt >= 0 and (tot is None or (vt, -len(k)) < tot[0]):
                tot = ((vt, -len(k)), sp)
    return tot[1] if tot else {}


# ------------------------------------------------------------------ Kid TE
def kidte(duong, body=None, cho=45):
    data = None if body is None else json.dumps(body).encode()
    r = urllib.request.Request(KIDTE + duong, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=cho) as f:
        return json.loads(f.read().decode("utf-8"))


# ------------------------------------------------------------------ âm lượng nguồn video
class AmLuong:
    """Nhỏ/to tiếng của đúng một chương trình trong bộ trộn âm lượng Windows."""

    def __init__(self):
        self.goc = {}

    @staticmethod
    def _phien():
        from pycaw.pycaw import AudioUtilities
        return [s for s in AudioUtilities.GetAllSessions() if s.Process]

    def danh_sach(self):
        return sorted({s.Process.name() for s in self._phien()}, key=str.lower)

    def _cua(self, ten):
        return [s for s in self._phien() if s.Process.name().lower() == ten.lower()]

    def nho(self, ten, phan_tram):
        ds = self._cua(ten)
        if not ds:
            return False
        for s in ds:
            self.goc.setdefault(s.InstanceIdentifier, s.SimpleAudioVolume.GetMasterVolume())
        FILE_AM_LUONG.write_text(json.dumps({"ten": ten, "goc": self.goc}), encoding="utf-8")
        self._truot(ds, lambda s: self.goc[s.InstanceIdentifier] * phan_tram / 100)
        return True

    def to_lai(self, ten):
        if self.goc:
            self._truot([s for s in self._cua(ten) if s.InstanceIdentifier in self.goc],
                        lambda s: self.goc[s.InstanceIdentifier])
        self.goc = {}
        FILE_AM_LUONG.unlink(missing_ok=True)

    def phuc_hoi(self):
        """Lần trước bị tắt ngang lúc đang nhỏ tiếng: trả lại âm lượng cũ."""
        if FILE_AM_LUONG.exists():
            cu = json.loads(FILE_AM_LUONG.read_text(encoding="utf-8"))
            self.goc = cu["goc"]
            self.to_lai(cu["ten"])

    @staticmethod
    def _truot(ds, dich, giay=0.35, buoc=10):
        cap = [(s.SimpleAudioVolume, s.SimpleAudioVolume.GetMasterVolume(), dich(s)) for s in ds]
        for i in range(1, buoc + 1):
            for v, a, b in cap:
                v.SetMasterVolume(max(0.0, min(1.0, a + (b - a) * i / buoc)), None)
            time.sleep(giay / buoc)


# ------------------------------------------------------------------ cửa sổ video
class CuaSoVideo:
    """Cửa sổ Edge riêng phát video. Trang video tự nhỏ tiếng khi app báo đang nói, mất liên lạc thì tự to lại."""
    KIEU = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/mp4", ".webm": "video/webm", ".mkv": "video/webm"}

    def __init__(self):
        self.p = None
        self.luc = 0.0
        self.trang = {}
        self.dang_noi = False

    @staticmethod
    def edge():
        for g in ("ProgramFiles(x86)", "ProgramFiles"):
            f = Path(os.environ.get(g, "")) / "Microsoft/Edge/Application/msedge.exe"
            if f.exists():
                return f
        raise ValueError("Máy chưa có trình duyệt Microsoft Edge")

    def mo(self):
        if self.p and self.p.poll() is None:
            raise ValueError("Cửa sổ video đang mở rồi")
        self.p = subprocess.Popen([
            str(self.edge()), f"--app=http://127.0.0.1:{CONG}/video", f"--user-data-dir={GOC / 'ho_so_video'}",
            "--window-size=540,980", "--no-first-run", "--no-default-browser-check",
            "--autoplay-policy=no-user-gesture-required", "--disable-backgrounding-occluded-windows",
            "--disable-renderer-backgrounding", "--disable-features=CalculateNativeWinOcclusion"])

    def dong(self):
        if self.p and self.p.poll() is None:
            self.p.terminate()
            self.p.wait(10)
        self.p = None

    def song(self):
        return time.time() - self.luc < 3


def chon_file_video():
    """Hộp thoại chọn file của Windows, chọn được nhiều video."""
    import ctypes as c
    from ctypes import wintypes as w

    class O(c.Structure):
        _fields_ = [("lStructSize", w.DWORD), ("hwndOwner", w.HWND), ("hInstance", w.HINSTANCE),
                    ("lpstrFilter", c.c_void_p), ("lpstrCustomFilter", c.c_void_p), ("nMaxCustFilter", w.DWORD),
                    ("nFilterIndex", w.DWORD), ("lpstrFile", c.c_void_p), ("nMaxFile", w.DWORD),
                    ("lpstrFileTitle", c.c_void_p), ("nMaxFileTitle", w.DWORD), ("lpstrInitialDir", w.LPCWSTR),
                    ("lpstrTitle", w.LPCWSTR), ("Flags", w.DWORD), ("nFileOffset", w.WORD),
                    ("nFileExtension", w.WORD), ("lpstrDefExt", w.LPCWSTR), ("lCustData", c.c_void_p),
                    ("lpfnHook", c.c_void_p), ("lpTemplateName", w.LPCWSTR), ("pvReserved", c.c_void_p),
                    ("dwReserved", w.DWORD), ("FlagsEx", w.DWORD)]
    o = O()
    o.lStructSize = c.sizeof(O)
    o.hwndOwner = c.windll.user32.GetForegroundWindow()
    loc = c.create_unicode_buffer("Video\0*.mp4;*.mov;*.m4v;*.webm;*.mkv\0")
    ten = c.create_unicode_buffer(32768)
    o.lpstrFilter, o.lpstrFile, o.nMaxFile = c.addressof(loc), c.addressof(ten), len(ten)
    o.lpstrTitle = "Chọn video để live"
    o.Flags = 0x80000 | 0x200 | 0x1000 | 0x8  # kiểu mới, chọn nhiều, file phải có, không đổi thư mục
    if not c.windll.comdlg32.GetOpenFileNameW(c.byref(o)):
        return []  # bấm Hủy
    return tach_ten_file(ten[:])


def tach_ten_file(s):
    """Windows trả "thư mục\\0file 1\\0file 2\\0\\0", hoặc một đường dẫn đủ nếu chỉ chọn một file."""
    ds = s.split("\0\0", 1)[0].split("\0")
    return ds if len(ds) == 1 else [str(Path(ds[0]) / t) for t in ds[1:]]


# ------------------------------------------------------------------ giọng
class Giong:
    def __init__(self):
        self.mod = None

    def nap(self, S):
        spec = importlib.util.spec_from_file_location("giong_doc", S["file_doc"])
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.GS = S["thu_muc_giong"]
        mod.nap()
        self.mod = mod

    def doc(self, loi, out, S):
        self.mod.SO_BUOC = int(S["so_buoc"])
        return self.mod.doc(sua_loi_doc(loi), str(out), float(S["toc_do"]), log=lambda s: None)


def phat(wav):
    import winsound
    winsound.PlaySound(str(wav), winsound.SND_FILENAME)


# ------------------------------------------------------------------ điều phối
class App:
    def __init__(self):
        self.S = dict(MAC_DINH)
        if FILE_CAI_DAT.exists():
            self.S.update(json.loads(FILE_CAI_DAT.read_text(encoding="utf-8")))
        self.bat = False
        self.trang_thai = "Đang nạp giọng…"
        self.loi = ""
        self.san_sang = False
        self.nhat_ky = deque(maxlen=40)
        self.hang = deque()
        self.da_thay = set()
        self.can_ghim = None
        self.viec_ghim = None      # việc đang chờ tiện ích Chrome lấy
        self.tien_ich_luc = 0.0    # lần cuối tiện ích Chrome hỏi việc
        self.khoa = threading.Lock()
        self.co_viec = threading.Event()
        self.am = AmLuong()
        self.giong = Giong()
        self.video = CuaSoVideo()

    def luu(self, moi):
        so = {"toc_do": (0.8, 1.4), "so_buoc": (8, 32), "muc_nho": (0, 100), "cho_toi_da": (1, 10),
              "qua_han": (15, 300)}
        for k, (a, b) in so.items():
            if k in moi:
                v = min(b, max(a, float(moi[k])))
                self.S[k] = v if k == "toc_do" else int(v)
        if isinstance(moi.get("nguon_video"), str) and moi["nguon_video"].strip():
            self.S["nguon_video"] = moi["nguon_video"].strip()[:80]
        if isinstance(moi.get("video"), list):
            ds = [str(v).strip().strip('"') for v in moi["video"] if str(v).strip()][:50]
            for v in ds:
                if Path(v).suffix.lower() not in CuaSoVideo.KIEU or not Path(v).is_file():
                    raise ValueError(f"Không thấy file video: {v}")
            self.S["video"] = ds
        if isinstance(moi.get("tu_ghim"), bool):
            self.S["tu_ghim"] = moi["tu_ghim"]
        if isinstance(moi.get("tu_khoa"), dict):
            self.S["tu_khoa"] = {str(k): str(v)[:300] for k, v in moi["tu_khoa"].items() if str(k).isdigit()}
        self._ghi()

    def _ghi(self):
        FILE_CAI_DAT.write_text(json.dumps(self.S, ensure_ascii=False, indent=1), encoding="utf-8")

    def mo_video(self):
        if not self.S["video"]:
            raise ValueError("Chọn file video trước đã")
        self.video.mo()
        try:  # Kid TE ghim theo lịch nhờ nghe tiếng video: cho nó nghe cửa sổ này
            if not self.S["kidte_cu"]:
                cu = kidte("/api/live/sources", cho=10)["channels"]["tiktok"]["settings"]
                self.S["kidte_cu"] = {"mode": cu["mode"], "process_name": cu["process_name"]}
                self._ghi()
            self._kidte_nghe({"mode": "process", "process_name": "msedge.exe"})
        except Exception as e:
            self.loi = f"Video đã mở nhưng chưa chỉnh được Kid TE nghe cửa sổ này: {e}"

    def _kidte_nghe(self, dat):
        kidte("/api/live/sources", {"platform": "tiktok", "settings": dat}, cho=10)

    def dong_video(self):
        self.video.dong()
        if self.S["kidte_cu"]:
            self._kidte_nghe(self.S["kidte_cu"])
            self.S["kidte_cu"] = None
            self._ghi()

    def vong_video(self):
        """Cửa sổ video bị đóng tay (hoặc lần trước tắt ngang) thì trả Kid TE về nguồn nghe cũ."""
        while True:
            time.sleep(3)
            mo = self.video.p and self.video.p.poll() is None
            if self.S["kidte_cu"] and not mo and not self.video.song():
                try:
                    self.dong_video()
                except Exception:
                    pass  # Kid TE chưa mở: lần sau thử lại

    def san_pham(self):
        return [{"product_id": str(x["product_id"]), "bag_index": x.get("bag_index"), "title": x.get("title", "")}
                for x in kidte("/api/workspace/products?limit=100", cho=10).get("items") or [] if x.get("product_id")]

    def ghim(self, hoi, thu):
        """Khách gọi tên sản phẩm nào thì giao tiện ích Chrome ghim. Nói thử thì chỉ hiện tên, không ghim thật."""
        sp = tim_san_pham(hoi, self.S["tu_khoa"], self.san_pham())
        if not sp:
            return ""
        that = self.S["tu_ghim"] and not thu
        self.can_ghim = {"ten": sp["title"], "id": sp["product_id"],
                         "ghi": "Đang chờ tiện ích ghim" if that else "Nói thử, không ghim thật" if thu else "Tự ghim đang tắt"}
        if that:
            self.viec_ghim = {"id": sp["product_id"], "luc": time.time()}
        return sp["title"]

    def lay_viec_ghim(self):
        self.tien_ich_luc = time.time()
        with self.khoa:
            v, self.viec_ghim = self.viec_ghim, None
        return {"id": v["id"]} if v and time.time() - v["luc"] < 20 and self.bat else {}

    def _binh_luan(self):
        return kidte("/api/workspace/conversations?limit=30", cho=10).get("items") or []

    def bat_tat(self, bat):
        if bat and not self.san_sang:
            raise ValueError("Giọng chưa nạp xong")
        if bat:
            self.da_thay = {x["id"] for x in self._binh_luan()}  # không đọc lại bình luận cũ
        with self.khoa:
            self.bat = bat
            if not bat:
                self.hang.clear()

    def them(self, viec):
        with self.khoa:
            self.hang.append(viec)
            while len(self.hang) > self.S["cho_toi_da"]:
                bo = self.hang.popleft()
                self.nhat_ky.appendleft({"hoi": bo["hoi"], "dap": "", "ghi": "Bỏ: khách hỏi dồn dập"})
        self.co_viec.set()

    def vong_nghe(self):
        while True:
            time.sleep(1.5)
            if not self.bat:
                continue
            try:
                for x in reversed(self._binh_luan()):
                    if x["id"] in self.da_thay:
                        continue
                    self.da_thay.add(x["id"])
                    if not nen_tra_loi(x, time.time(), self.S["qua_han"]):
                        self.them({"hoi": x["text"], "luc": time.time(), "thu": False})
                self.loi = ""
            except Exception as e:
                self.loi = f"Không đọc được bình luận từ Kid TE: {e}"

    def vong_noi(self):
        try:
            import comtypes
            comtypes.CoInitialize()
            self.am.phuc_hoi()
            self.giong.nap(self.S)
            self.giong.doc("Dạ em chào bác.", GOC / "tam.wav", self.S)  # chạy nóng máy
            self.san_sang, self.trang_thai = True, "Sẵn sàng"
        except Exception as e:
            self.trang_thai, self.loi = "Không nạp được giọng", f"{type(e).__name__}: {e}"
            return
        while True:
            self.co_viec.wait()
            with self.khoa:
                viec = self.hang.popleft() if self.hang else None
                if viec is None:
                    self.co_viec.clear()
                    continue
            try:
                self.tra_loi(viec)
            except Exception as e:
                self.nhat_ky.appendleft({"hoi": viec["hoi"], "dap": "", "ghi": f"Lỗi: {e}"})
            self.trang_thai = "Sẵn sàng"

    def tra_loi(self, viec):
        if not viec["thu"] and time.time() - viec["luc"] > self.S["qua_han"]:
            self.nhat_ky.appendleft({"hoi": viec["hoi"], "dap": "", "ghi": "Bỏ: chờ quá lâu"})
            return
        t0 = time.time()
        self.trang_thai = "AI đang soạn câu"
        r = kidte("/api/learning/try", {"comment": viec["hoi"]})
        dap = (r.get("reply") or "").strip()
        if not dap:
            self.nhat_ky.appendleft({"hoi": viec["hoi"], "dap": "", "ghi": "AI bỏ qua câu này"})
            return
        t1 = time.time()
        self.trang_thai = "Đang tạo giọng"
        wav = GOC / "tam.wav"
        kq = self.giong.doc(dap, wav, self.S)
        t2 = time.time()
        if not viec["thu"] and not self.bat:  # vừa bấm Tắt
            return
        try:
            sp = self.ghim(viec["hoi"], viec["thu"])
        except Exception as e:  # ghim hỏng thì vẫn phải trả lời khách
            sp, self.loi = "", f"Không tìm được sản phẩm để ghim: {e}"
        self.trang_thai = "Đang nói"
        nho = False
        try:
            if self.video.song():
                self.video.dang_noi = nho = True
                time.sleep(0.6)  # chờ trang video hỏi lại và vặn nhỏ xong
            else:
                nho = self.am.nho(self.S["nguon_video"], self.S["muc_nho"])
            phat(wav)
        finally:
            self.video.dang_noi = False
            self.am.to_lai(self.S["nguon_video"])
        self.nhat_ky.appendleft({
            "hoi": viec["hoi"], "dap": dap, "sp": sp,
            "ghi": f"soạn {t1 - t0:.1f}s, tạo giọng {t2 - t1:.1f}s, nói {kq['duration']:.1f}s"
                   + ("" if nho else f" · KHÔNG thấy {self.S['nguon_video']} phát tiếng nên chưa nhỏ được")})

    def xem(self):
        with self.khoa:
            cho = len(self.hang)
        return {"bat": self.bat, "san_sang": self.san_sang, "trang_thai": self.trang_thai, "loi": self.loi,
                "cho": cho, "can_ghim": self.can_ghim, "tien_ich": time.time() - self.tien_ich_luc < 10, "video": {"mo": self.video.song(), **self.video.trang}, "nhat_ky": list(self.nhat_ky), "cai_dat": self.S}


APP = App()


class Web(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _gui(self, ma, noi, loai="application/json; charset=utf-8"):
        b = noi if isinstance(noi, bytes) else json.dumps(noi, ensure_ascii=False).encode()
        self.send_response(ma)
        self.send_header("Content-Type", loai)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def _cua_minh(self):  # trang web lạ không gọi lén được
        h = self.headers.get("Host", "")
        return h in (f"127.0.0.1:{CONG}", f"localhost:{CONG}") and \
            self.headers.get("Origin", "") in ("", f"http://{h}") and \
            self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin")

    def _gui_video(self, so):
        ds = APP.S["video"]
        if not so.isdigit() or int(so) >= len(ds) or not Path(ds[int(so)]).is_file():
            return self._gui(404, {"loi": "không có video"})
        f = Path(ds[int(so)])
        n = f.stat().st_size
        m = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", "bytes=0-"))
        a = int(m[1]) if m else 0
        if a >= n:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{n}")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        b = min(int(m[2]) if m and m[2] else n - 1, n - 1, a + 8 * 1024 * 1024 - 1)
        with f.open("rb") as h:
            h.seek(a)
            d = h.read(b - a + 1)
        self.send_response(206)
        self.send_header("Content-Type", CuaSoVideo.KIEU[f.suffix.lower()])
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {a}-{b}/{n}")
        self.send_header("Content-Length", str(len(d)))
        self.end_headers()
        try:
            self.wfile.write(d)
        except ConnectionError:
            pass  # trình duyệt bỏ đoạn này để nhảy đoạn khác

    def do_GET(self):
        if not self._cua_minh():
            return self._gui(403, {"loi": "chỉ dùng trên máy này"})
        if self.path == "/":
            return self._gui(200, (GOC / "giao_dien.html").read_bytes(), "text/html; charset=utf-8")
        if self.path == "/video":
            return self._gui(200, (GOC / "video.html").read_bytes(), "text/html; charset=utf-8")
        if self.path.startswith("/file-video/"):
            return self._gui_video(self.path[12:].split("?")[0])
        if self.path == "/api/xem":
            return self._gui(200, APP.xem())
        if self.path == "/api/san-pham":
            try:
                return self._gui(200, APP.san_pham())
            except Exception as e:
                return self._gui(502, {"loi": f"Chưa nối được Kid TE: {e}"})
        if self.path == "/api/nguon":
            import comtypes
            comtypes.CoInitialize()
            try:
                return self._gui(200, AmLuong().danh_sach())
            except Exception as e:
                return self._gui(500, {"loi": str(e)})
        self._gui(404, {"loi": "không có"})

    def _tien_ich(self, d):
        """Tiện ích Chrome hỏi việc và báo kết quả. Trang web thường không gửi được đầu X-Giong-Live."""
        if d.get("xong") and APP.can_ghim and APP.can_ghim["id"] == str(d["xong"]):
            APP.can_ghim = {**APP.can_ghim, "ghi": "Đã ghim" if d.get("ok") else "Ghim lỗi: " + str(d.get("loi"))[:200]}
            return self._gui(200, {})
        return self._gui(200, APP.lay_viec_ghim())

    def do_POST(self):
        if self.path == "/api/ghim" and self.headers.get("X-Giong-Live") == "1" \
                and self.headers.get("Origin", "").startswith("chrome-extension://"):
            n = min(int(self.headers.get("Content-Length") or 0), 2000)
            return self._tien_ich(json.loads(self.rfile.read(n) or b"{}"))
        if not self._cua_minh():
            return self._gui(403, {"loi": "chỉ dùng trên máy này"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 20000:
                raise ValueError("quá dài")
            d = json.loads(self.rfile.read(n) or b"{}")
            if self.path == "/api/bat":
                APP.bat_tat(bool(d.get("bat")))
            elif self.path == "/api/thu":
                if not APP.san_sang:
                    raise ValueError("Giọng chưa nạp xong")
                hoi = str(d.get("hoi") or "").strip()[:300]
                if len(hoi) < 2:
                    raise ValueError("Gõ câu hỏi thử đã")
                APP.them({"hoi": hoi, "luc": time.time(), "thu": True})
            elif self.path == "/api/video-nhip":
                APP.video.luc = time.time()
                APP.video.trang = {"ten": str(d.get("ten"))[:120], "am": d.get("am"), "loi": str(d.get("loi") or "")[:200]}
                return self._gui(200, {"nho": APP.S["muc_nho"] / 100 if APP.video.dang_noi else 1, "ds": APP.S["video"]})
            elif self.path == "/api/chon-video":
                ds = chon_file_video()
                if ds:
                    APP.luu({"video": ds})
            elif self.path == "/api/mo-video":
                APP.mo_video()
            elif self.path == "/api/dong-video":
                APP.dong_video()
            elif self.path == "/api/cai-dat":
                APP.luu(d)
            else:
                return self._gui(404, {"loi": "không có"})
            self._gui(200, APP.xem())
        except Exception as e:
            self._gui(400, {"loi": str(e)})


class MayChu(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"  # trên Windows, bật cái này là hai bản mở được cùng lúc
    daemon_threads = True


def main():
    try:
        web = MayChu(("127.0.0.1", CONG), Web)
    except OSError:
        print("Giọng Live đang mở sẵn rồi, dùng cửa sổ kia nhé.", flush=True)
        return
    atexit.register(lambda: APP.am.goc and APP.am.to_lai(APP.S["nguon_video"]))
    threading.Thread(target=APP.vong_noi, daemon=True).start()
    threading.Thread(target=APP.vong_nghe, daemon=True).start()
    threading.Thread(target=APP.vong_video, daemon=True).start()
    print(f"Giọng Live: http://127.0.0.1:{CONG}", flush=True)
    try:
        web.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
