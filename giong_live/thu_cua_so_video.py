"""Thử thật trên Windows: mở cửa sổ video, nhỏ/to tiếng, Kid TE đổi nguồn nghe rồi trả lại. Không nạp giọng.
Chạy: python thu_cua_so_video.py <file video>"""
import ctypes
import sys
import tempfile
import threading
import time
from pathlib import Path

import giong_live as g

g.CONG = 8796
g.FILE_CAI_DAT = Path(tempfile.mkdtemp()) / "c.json"
A = g.APP


def nguon():
    return g.kidte("/api/live/sources")["channels"]["tiktok"]


if len(sys.argv) > 2:  # thử hộp chọn file: tự bấm Hủy sau 1,5 giây
    def huy():
        time.sleep(1.5)
        h = ctypes.windll.user32.FindWindowW(None, "Chọn video để live")
        print("thay hop chon:", bool(h))
        ctypes.windll.user32.PostMessageW(h, 0x10, 0, 0)
    threading.Thread(target=huy, daemon=True).start()
    print("chon file:", g.chon_file_video())
w = g.MayChu(("127.0.0.1", g.CONG), g.Web)
threading.Thread(target=w.serve_forever, daemon=True).start()
try:
    g.MayChu(("127.0.0.1", g.CONG), g.Web)
    print("LOI: mo duoc hai ban")
except OSError:
    print("chan ban thu hai: dung")
truoc = nguon()["settings"]
A.luu({"video": [sys.argv[1]]})
try:
    A.mo_video()
    t = time.time()
    while not A.video.song() and time.time() - t < 15:
        time.sleep(0.2)
    print("mo sau %.1fs" % (time.time() - t), A.video.trang, A.loi)
    A.video.dang_noi = True
    time.sleep(1)
    print("dang noi", A.video.trang)
    A.video.dang_noi = False
    time.sleep(12)
    print("noi xong", A.video.trang)
    n = nguon()
    print("kidte nghe", n["settings"]["mode"], n["settings"]["process_name"], n["health"].get("state"),
          n["health"].get("reason"), n["health"].get("device"))
finally:
    A.dong_video()
sau = nguon()["settings"]
print("tra lai kidte:", sau == truoc, sau["mode"], sau["process_name"])
