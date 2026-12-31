"""Tự tắt máy khi xong hết việc (nút ở đầu Trang chủ). Bộ đăng chạy nền gọi kiem_tra() mỗi vòng.

Chỉ tắt khi: bác vừa bấm bật nút (hoặc từ lúc mở bộ đăng đã làm việc gì đó), giờ không còn việc nào,
và bác không đụng chuột / phím CHO_PHUT phút. Mở máy lên mà chưa làm gì thì không tự tắt."""
import subprocess
import sys
import time
from datetime import datetime, timedelta

from . import db

KHOA = "tat_may_xong"        # settings: True = tự tắt máy khi xong hết việc
KHOA_LUC = "tat_may_luc"      # settings: lúc bác bấm bật (giây)
CHO_PHUT = 5                 # hết việc + không ai đụng máy chừng này phút thì tắt
CHO_DANG_GIO = 4             # video TikTok kẹt không lên được quá chừng này giờ thì thôi, không chờ nữa
_co_viec = False             # nhớ trong bộ đăng: mở máy lại là tính lại từ đầu, không tự tắt khi chưa làm gì
_mo_luc = time.time()       # lúc bộ đăng mở
_da_nhan = 0.0               # lần bấm bật đã tính rồi
_ranh_tu = _cho_dang_tu = 0.0
_ly_do_cu = ""


def bat(S: dict) -> bool:
    v = S.get(KHOA)
    if v is None:  # bản trước: mỗi kênh 1 nút tự tắt máy riêng ở Edit Video → Tự động
        return any(c.get("tat_may") for c in (S.get("edit_lenh") or {}).values())
    return bool(v)


def ghi_viec():
    """Bộ đăng vừa làm xong 1 việc (đăng / tải video lên kênh nào cũng tính)."""
    global _co_viec
    _co_viec = True


def _viec_nen() -> str:
    from . import edit_job
    for f in edit_job.JOB_DIR.glob("*.pid"):
        if not f.stem.startswith("reup_dang_nhap") and edit_job.dang_chay(f.stem):
            return f"đang chạy: {edit_job.VIEC.get(f.stem.rsplit('_', 1)[0], f.stem)}"
    return ""


def _hen_hom_nay(S: dict, now: datetime) -> str:
    """Việc phải có máy mở mới làm được, hẹn trong hôm nay."""
    from . import fb_post, tu_dong, vq
    if tu_dong.lenh_toi_han(S, now) or tu_dong.lenh_sap_toi(S, now):
        return "còn lệnh dựng video hẹn hôm nay"
    tu, den = (now - timedelta(hours=12)).strftime(db.TIME_FMT), now.strftime("%Y-%m-%d 23:59")
    trong = lambda x: tu <= (x or "") <= den  # noqa: E731
    v = vq.con_viec(S, now)
    if v:
        return v
    if any(trong(j.get("scheduled_at")) for j in db.list_jobs(["pending"], "facebook")):
        return "còn video Facebook hẹn hôm nay"
    if any(x.get("trang_thai") == "chờ" and trong(x.get("chay_luc")) for x in fb_post.lich()):
        return "còn bài Facebook hẹn hôm nay"
    return ""


def _cho_dang(S: dict, now: datetime, bo=()) -> str:
    """Video TikTok đang phân tích / chưa tải lên để hẹn giờ (chỉ tính tới ngày mai, bỏ kênh đang bị dừng)."""
    from . import tu_dong
    mai = (now + timedelta(days=1)).strftime("%Y-%m-%d")
    n = 0
    for j in db.list_jobs(["analyzing", "draft", "pending", "running"], "tiktok"):
        if j["channel"] in bo or j["status"] == "draft" and not (j.get("tu_dong") and tu_dong.da_xac_nhan(S, j["channel"])):
            continue
        n += j["status"] != "pending" or not j.get("scheduled_at") or j["scheduled_at"][:10] <= mai
    return f"còn {n} video TikTok chưa tải lên" if n else ""


def _khong_dung_may() -> float:
    """Số giây bác chưa đụng chuột / phím."""
    if sys.platform != "win32":
        return 1e9
    import ctypes

    class LII(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    x = LII(ctypes.sizeof(LII), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(x)):
        return 0.0
    return ((ctypes.windll.kernel32.GetTickCount() - x.dwTime) & 0xFFFFFFFF) / 1000


def tat(log=print):
    """Tắt Windows sau 2 phút. Hủy: bấm tắt nút trên Trang chủ, hoặc Win+R gõ  shutdown /a"""
    log("Tự tắt máy: xong hết việc, máy TẮT sau 2 phút (hủy: tắt nút «Tự tắt máy khi xong» ở Trang chủ)")
    if sys.platform == "win32":
        r = subprocess.run(["shutdown", "/s", "/t", "120", "/c", "Sonix Auto: đã làm xong hết việc, máy tắt sau 2 phút. "
                        "Muốn hủy: tắt nút Tự tắt máy khi xong ở Trang chủ."], creationflags=0x08000000, capture_output=True)
        if r.returncode:
            log(f"! Windows không nhận lệnh tắt máy (mã {r.returncode}): {(r.stderr or b'').decode('utf-8', 'replace').strip()[:150]}")


def huy():
    """Hủy lệnh tắt máy đang đếm ngược (nếu có)."""
    if sys.platform == "win32":
        subprocess.run(["shutdown", "/a"], creationflags=0x08000000, capture_output=True)


def kiem_tra(S: dict, log=print, bo=(), now=None) -> bool:
    """Trả về True khi vừa ra lệnh tắt máy. bo = các kênh đang bị dừng (video của kênh đó không tính)."""
    global _co_viec, _ranh_tu, _cho_dang_tu, _ly_do_cu, _da_nhan
    if not bat(S):
        _co_viec, _ranh_tu, _cho_dang_tu, _ly_do_cu = False, 0.0, 0.0, ""
        return False
    now, gio = now or datetime.now(), time.time()
    luc = float(S.get(KHOA_LUC) or 0)
    if luc > max(_mo_luc, _da_nhan):  # bác vừa bấm bật: việc đã xong từ trước cũng tắt
        _da_nhan, _co_viec = luc, True
    ban = _viec_nen()
    cho = "" if ban else _cho_dang(S, now, bo)
    if ban or not cho:
        _cho_dang_tu = 0.0
    else:
        _cho_dang_tu = _cho_dang_tu or gio
        if gio - _cho_dang_tu > CHO_DANG_GIO * 3600:
            cho = ""
    _co_viec = _co_viec or bool(ban or cho)
    ly = ban or cho or _hen_hom_nay(S, now)
    if ly:
        _ranh_tu = 0.0
    elif _co_viec:
        _ranh_tu = _ranh_tu or gio
        if gio - _ranh_tu >= CHO_PHUT * 60 and _khong_dung_may() >= CHO_PHUT * 60:
            _co_viec, _ranh_tu = False, 0.0
            tat(log)
            return True
        ly = f"xong hết việc, chờ {CHO_PHUT} phút không ai dùng máy rồi tắt"
    else:
        ly = "đang bật, chờ có việc (từ lúc mở bộ đăng chưa làm việc nào)"
    if ly.split(":")[0] != _ly_do_cu:
        _ly_do_cu = ly.split(":")[0]
        log(f"Tự tắt máy: {ly}")
    return False
