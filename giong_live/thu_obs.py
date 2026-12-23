"""Thử thật trên Windows: OBS phát, nhỏ/to tiếng, Kid TE nhận video, đổi video, chụp hình, đóng lại.
Chạy: python thu_obs.py <video 1> <video 2>. Không nạp giọng, không đụng cài đặt của app đang mở."""
import base64
import sys
import tempfile
import threading
import time
from pathlib import Path

import giong_live as g

T = Path(tempfile.mkdtemp())
g.FILE_CAI_DAT, g.FILE_AM_LUONG = T / "c.json", T / "a.json"
A = g.APP


def nguon():
    return g.kidte("/api/live/sources")["channels"]["tiktok"]


truoc = nguon()["settings"]
threading.Thread(target=A.vong_video, daemon=True).start()
try:
    A.luu({"video": [sys.argv[1]]})
    t = time.time()
    A.mo_video()
    print("mo OBS %.1fs" % (time.time() - t), A.loi)
    time.sleep(4)
    print(A.video.trang)
    v = A.video.goi("GetVideoSettings")
    print("khung", v["outputWidth"], v["outputHeight"], v["fpsNumerator"])
    h = A.video.goi("GetSourceScreenshot", sourceName=A.video.CANH, imageFormat="jpg", imageWidth=1080,
                    imageHeight=1920)["imageData"]
    Path("thu_obs.jpg").write_bytes(base64.b64decode(h.split(",", 1)[1]))
    am = lambda: [round(s.SimpleAudioVolume.GetMasterVolume(), 2) for s in A.am._cua("obs64.exe")]  # noqa: E731
    print("am", am())
    print("nho", A.am.nho("obs64.exe", 15), am())
    A.am.to_lai("obs64.exe")
    print("to lai", am())
    for _ in range(8):
        time.sleep(4)
        n = nguon()["health"]
        if n.get("state") == "locked":
            break
    print("kidte", nguon()["settings"]["process_name"], n.get("state"), n.get("reason"), n.get("video_id"))
    s = A.video.goi("GetStats")
    print("khung rot", s["renderSkippedFrames"], "/", s["renderTotalFrames"], "cpu", round(s["cpuUsage"], 1))
    if len(sys.argv) > 2:
        A.luu({"video": sys.argv[1:3][::-1]})
        time.sleep(2.5)
        print("doi video", A.video.trang)
finally:
    A.dong_video()
time.sleep(4)
print("obs con chay:", bool(A.video.dang_chay()), "| tra lai kidte:", nguon()["settings"] == truoc)
