"""Giọng Live: đọc câu trả lời khách bằng giọng chủ shop, chạy CẠNH Kid TE (không sửa file nào của Kid TE).

Bình luận mới (Kid TE ghi lại) -> bộ não Kid TE soạn câu -> OmniVoice đọc -> nhỏ tiếng video, phát giọng, to lại.
Chạy bằng Python của bộ OmniVoice. Giao diện: http://127.0.0.1:8795
"""
import atexit
import importlib.util
import json
import re
import sys
import threading
import time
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
        self.khoa = threading.Lock()
        self.co_viec = threading.Event()
        self.am = AmLuong()
        self.giong = Giong()

    def luu(self, moi):
        so = {"toc_do": (0.8, 1.4), "so_buoc": (8, 32), "muc_nho": (0, 100), "cho_toi_da": (1, 10),
              "qua_han": (15, 300)}
        for k, (a, b) in so.items():
            if k in moi:
                v = min(b, max(a, float(moi[k])))
                self.S[k] = v if k == "toc_do" else int(v)
        if isinstance(moi.get("nguon_video"), str) and moi["nguon_video"].strip():
            self.S["nguon_video"] = moi["nguon_video"].strip()[:80]
        FILE_CAI_DAT.write_text(json.dumps(self.S, ensure_ascii=False, indent=1), encoding="utf-8")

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
        sp = (r.get("explain") or {}).get("product") or {}
        self.can_ghim = {"ten": sp.get("title", ""), "id": sp.get("product_id", "")} if sp.get("product_id") else None
        self.trang_thai = "Đang nói"
        nho = False
        try:
            nho = self.am.nho(self.S["nguon_video"], self.S["muc_nho"])
            phat(wav)
        finally:
            self.am.to_lai(self.S["nguon_video"])
        self.nhat_ky.appendleft({
            "hoi": viec["hoi"], "dap": dap, "sp": sp.get("title", ""),
            "ghi": f"soạn {t1 - t0:.1f}s, tạo giọng {t2 - t1:.1f}s, nói {kq['duration']:.1f}s"
                   + ("" if nho else f" · KHÔNG thấy {self.S['nguon_video']} phát tiếng nên chưa nhỏ được")})

    def xem(self):
        with self.khoa:
            cho = len(self.hang)
        return {"bat": self.bat, "san_sang": self.san_sang, "trang_thai": self.trang_thai, "loi": self.loi,
                "cho": cho, "can_ghim": self.can_ghim, "nhat_ky": list(self.nhat_ky), "cai_dat": self.S}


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
            self.headers.get("Origin", "") in ("", f"http://{h}")

    def do_GET(self):
        if not self._cua_minh():
            return self._gui(403, {"loi": "chỉ dùng trên máy này"})
        if self.path == "/":
            return self._gui(200, (GOC / "giao_dien.html").read_bytes(), "text/html; charset=utf-8")
        if self.path == "/api/xem":
            return self._gui(200, APP.xem())
        if self.path == "/api/nguon":
            import comtypes
            comtypes.CoInitialize()
            try:
                return self._gui(200, AmLuong().danh_sach())
            except Exception as e:
                return self._gui(500, {"loi": str(e)})
        self._gui(404, {"loi": "không có"})

    def do_POST(self):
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
            elif self.path == "/api/cai-dat":
                APP.luu(d)
            else:
                return self._gui(404, {"loi": "không có"})
            self._gui(200, APP.xem())
        except Exception as e:
            self._gui(400, {"loi": str(e)})


def main():
    web = ThreadingHTTPServer(("127.0.0.1", CONG), Web)  # cổng bận = đã mở sẵn, dừng ở đây
    atexit.register(lambda: APP.am.goc and APP.am.to_lai(APP.S["nguon_video"]))
    threading.Thread(target=APP.vong_noi, daemon=True).start()
    threading.Thread(target=APP.vong_nghe, daemon=True).start()
    print(f"Giọng Live: http://127.0.0.1:{CONG}", flush=True)
    try:
        web.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
