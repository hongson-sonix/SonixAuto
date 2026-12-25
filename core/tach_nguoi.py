"""Tách người khỏi nền bằng AI, không cần phông xanh (mô hình RobustVideoMatting, chạy CPU trong máy, không gửi đi đâu).

Mô hình 15 MB tự tải 1 lần về data/models. Kết quả: WebM nền trong suốt, đã cắt sát người.
"""
import ctypes
import hashlib
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path
from queue import Queue

from core.config import DATA_DIR
from core.video_utils import _ffmpeg, probe

URL = "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx"
SHA = "88d4531297118f595bf2fd60f6f566aec2e559393802d1f436c380f0cbbd2828"
MO_HINH = DATA_DIR / "models" / "rvm_mobilenetv3.onnx"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _tai_mo_hinh() -> Path:
    if not MO_HINH.exists():
        try:
            d = urllib.request.urlopen(URL, timeout=60).read()
        except Exception as e:
            raise RuntimeError(f"Chưa tải được bộ tách người (15 MB), kiểm tra mạng rồi thử lại. ({str(e)[:100]})")
        if hashlib.sha256(d).hexdigest() != SHA:
            raise RuntimeError("Bộ tách người tải về bị hỏng, thử lại lần nữa.")
        MO_HINH.parent.mkdir(parents=True, exist_ok=True)
        tam = MO_HINH.with_suffix(".tam")
        tam.write_bytes(d)
        tam.replace(MO_HINH)
    return MO_HINH


def _het_toc():
    """Windows hạ tốc tiến trình chạy ngầm (đẩy sang nhân CPU yếu): AI chậm hơn chục lần. Tắt cho tiến trình này."""
    if sys.platform != "win32":
        return
    try:
        k = ctypes.WinDLL("kernel32")
        k.GetCurrentProcess.restype = ctypes.c_void_p
        t = (ctypes.c_ulong * 3)(1, 1, 0)  # PROCESS_POWER_THROTTLING_STATE: bản 1, tốc độ chạy, tắt
        k.SetProcessInformation(ctypes.c_void_p(k.GetCurrentProcess()), 4, ctypes.byref(t), ctypes.sizeof(t))
    except Exception:
        pass


def tach(vao, ra, buoc=None) -> list:
    """Tách người trong video `vao`, ghi WebM trong suốt ra `ra`. buoc(xong, tổng) để báo tiến độ.
    Trả về khung người [x, y, rộng, cao] theo tỉ lệ video gốc."""
    import numpy as np
    import onnxruntime as ort
    vao, ra = Path(vao), Path(ra)
    _het_toc()
    cai = ort.SessionOptions()
    cai.add_session_config_entry("session.set_denormal_as_zero", "1")
    cai.add_session_config_entry("session.intra_op.allow_spinning", "0")  # không giành CPU của app khác
    s = ort.InferenceSession(str(_tai_mo_hinh()), cai, providers=["CPUExecutionProvider"])
    i = probe(str(vao))
    k = min(1.0, 720 / min(i["width"], i["height"]))
    W, H = (max(2, int(i[x] * k) // 2 * 2) for x in ("width", "height"))
    tong = max(1, round(i["duration"] * 30))
    ti_le = np.array([min(1.0, 512 / max(W, H))], np.float32)
    tam = ra.with_name(ra.stem + "_tam.mp4")  # nửa trên = hình, nửa dưới = độ trong suốt
    chung = [_ffmpeg(), "-y", "-v", "error"]
    doc = subprocess.Popen([*chung, "-i", str(vao), "-vf", f"fps=30,scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=_NO_WINDOW)
    ghi = subprocess.Popen([*chung, "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H * 2}", "-r", "30", "-i", "-",
                            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "8", "-pix_fmt", "yuv444p", str(tam)],
                           stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=_NO_WINDOW)
    hang = Queue(8)

    def doc_khung():
        while True:
            d = doc.stdout.read(W * H * 3)
            hang.put(d if len(d) == W * H * 3 else None)
            if len(d) < W * H * 3:
                return
    threading.Thread(target=doc_khung, daemon=True).start()
    nho = [np.zeros((1, 1, 1, 1), np.float32)] * 4  # trí nhớ của AI qua các khung: mép không nhấp nháy
    cot, dong = np.zeros(W, bool), np.zeros(H, bool)
    n = 0
    try:
        while (d := hang.get()) is not None:
            x = (np.frombuffer(d, np.uint8).reshape(H, W, 3).transpose(2, 0, 1)[None] / 255).astype(np.float32)
            for _ in range(12 if n == 0 else 1):  # khung đầu xem nhiều lần cho AI chắc đâu là người
                hinh, mo, *nho = s.run(None, {"src": x, "r1i": nho[0], "r2i": nho[1], "r3i": nho[2], "r4i": nho[3],
                                              "downsample_ratio": ti_le})
            mo = np.clip((mo[0, 0] - 0.06) / 0.84, 0, 1)
            co = mo > 0.5
            cot |= co.sum(0) > 3
            dong |= co.sum(1) > 3
            anh = np.concatenate([hinh[0].transpose(1, 2, 0), np.repeat(mo[..., None], 3, 2)])
            ghi.stdin.write((anh * 255 + 0.5).clip(0, 255).astype(np.uint8).tobytes())
            n += 1
            if buoc and n % 15 == 0:
                buoc(min(n, tong), tong)
        ghi.stdin.close()
        if ghi.wait() or not n:
            raise RuntimeError("Không đọc được video này để tách người.")
        if not cot.any() or not dong.any():
            raise RuntimeError("AI không thấy người nào trong video này.")
        le = int(W * 0.015)
        x0, x1 = max(0, cot.argmax() - le) // 2 * 2, min(W, W - cot[::-1].argmax() + le) // 2 * 2
        y0, y1 = max(0, dong.argmax() - le) // 2 * 2, min(H, H - dong[::-1].argmax()) // 2 * 2
        w, h = int(x1 - x0), int(y1 - y0)
        p = subprocess.run([*chung, "-i", str(tam), "-filter_complex",
                            f"[0:v]split[a][b];[a]crop={w}:{h}:{x0}:{y0}[c];[b]crop={w}:{h}:{x0}:{H + y0},format=gbrp,"
                            "extractplanes=g[d];[c][d]alphamerge,format=yuva420p", "-c:v", "libvpx-vp9", "-b:v", "0", "-crf",
                            "24", "-deadline", "realtime", "-cpu-used", "7", "-row-mt", "1", "-threads", "8", "-g", "30",
                            "-auto-alt-ref", "0", "-an", str(ra)], capture_output=True, creationflags=_NO_WINDOW)
        if p.returncode:
            ra.unlink(missing_ok=True)
            raise RuntimeError("Ghi video đã tách lỗi: " + p.stderr.decode("utf-8", "ignore")[-200:])
        return [round(float(q), 5) for q in (x0 / W, y0 / H, w / W, h / H)]
    finally:
        for q in (doc, ghi):
            if q.poll() is None:
                q.kill()
            q.wait()
        tam.unlink(missing_ok=True)
