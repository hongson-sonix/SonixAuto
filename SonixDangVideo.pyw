"""SonixDangVideo — bấm đúp biểu tượng là chạy (không hiện cửa sổ đen).

  SonixDangVideo.pyw         bật bộ đăng tự động + giao diện, mở cửa sổ app
  SonixDangVideo.pyw --nen   chỉ chạy nền (dùng khi tự bật lúc mở máy), không mở cửa sổ
"""
import os
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

from core import desktop  # noqa: E402
from core.config import DATA_DIR, HEARTBEAT_FILE, ensure_dirs, load_settings  # noqa: E402

ensure_dirs()
PY = str(Path(sys.executable).with_name("python.exe")) if sys.platform == "win32" else sys.executable
if not Path(PY).exists():
    PY = sys.executable


def runner_alive():
    try:
        return time.time() - float(HEARTBEAT_FILE.read_text()) < 90
    except Exception:
        return False


def start_runner():
    (DATA_DIR / "stop_runner.flag").unlink(missing_ok=True)
    if not runner_alive():
        if not desktop.is_up():  # tool đang tắt hẳn: lúc an toàn để đổi tên thư mục video (bản 2.5.2)
            try:
                from core import doi_thu_muc
                doi_thu_muc.chay()
            except Exception:
                pass
        subprocess.Popen([PY, str(BASE / "runner.py")], cwd=str(BASE), env=desktop.env(),
                         creationflags=desktop.no_window_flags(),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


_BAT_LUC = 0.0


def start_ui():
    global _BAT_LUC
    if desktop.is_up():
        return True
    if time.time() - _BAT_LUC < 40:  # vừa bật xong, đang chờ lên: không bật thêm cái thứ hai
        return _cho_ui()
    _BAT_LUC = time.time()
    S = load_settings()
    addr = "0.0.0.0" if S.get("lan_access") else "127.0.0.1"
    log = open(DATA_DIR / "logs" / "giao_dien.log", "a", encoding="utf-8")
    desktop.UI_MARK.write_text(str(time.time()))
    subprocess.Popen([PY, "-m", "streamlit", "run", str(BASE / "app.py"), "--server.port", str(desktop.PORT),
                      "--server.address", addr, "--server.headless", "true"],
                     cwd=str(BASE), env=desktop.env(), creationflags=desktop.no_window_flags(),
                     stdout=log, stderr=log)
    return _cho_ui()


def _cho_ui():
    for _ in range(60):
        if desktop.is_up():
            return True
        time.sleep(0.5)
    return False


def refresh_shortcuts_once():
    """Làm lại biểu tượng 1 lần: trỏ vào "Sonix Auto.exe", tên mới "Sonix Auto" (bỏ biểu tượng tên cũ)."""
    flag = DATA_DIR / "bieu_tuong_sonix_auto.flag"
    if sys.platform != "win32" or flag.exists() or not desktop.LAUNCHER_EXE.exists():
        return
    try:
        desktop.create_shortcuts()
        if desktop.is_autostart():
            desktop.set_autostart(True)
        flag.write_text("ok", encoding="utf-8")
    except Exception:
        pass


CO_DOI = "nap code moi"


def dang_doi(co) -> bool:
    """Đã có lần mở trước đang chờ thay bộ đăng. Cờ do «Tắt hẳn tool» ghi thì KHÔNG phải: mở lại tool là phải bật lại bộ đăng."""
    try:
        return co.read_text(encoding="utf-8") == CO_DOI and time.time() - co.stat().st_mtime < 1800
    except OSError:
        return False


def doi_bo_dang():
    """Bộ đăng đang chạy code cũ: nhờ nó tự dừng (đăng xong video đang dở mới dừng) rồi bật bộ mới."""
    co = DATA_DIR / "stop_runner.flag"
    co.write_text(CO_DOI, encoding="utf-8")
    het = time.time() + 1800
    chet = 0  # đọc nhịp tim đúng lúc file đang ghi thì tưởng đã dừng: phải thấy dừng 3 lần liền mới tin
    while chet < 3 and time.time() < het:
        chet = 0 if runner_alive() else chet + 1
        time.sleep(2)
    for _ in range(4):
        time.sleep(4)
        if runner_alive() and not co.exists():
            return
        start_runner()
        time.sleep(12)


def ghi_khoi_chay():
    """Ghi mỗi lần app được bật (lúc nào, bật kiểu gì), để biết lúc mở máy app có tự bật không."""
    try:
        from datetime import datetime
        with open(DATA_DIR / "logs" / "khoi_chay.log", "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%d/%m %H:%M:%S} bật app {' '.join(sys.argv[1:]) or '(mở cửa sổ)'}"
                    f" · bộ đăng {'đang chạy' if runner_alive() else 'chưa chạy'}\n")
    except Exception:
        pass


def them_lich_tu_bat_once():
    """Máy đã bật "Tự bật khi mở máy" từ bản trước: thêm tác vụ Task Scheduler dự phòng (1 lần)."""
    flag = DATA_DIR / "tu_bat_lich.flag"
    if sys.platform != "win32" or flag.exists():
        return
    try:
        if desktop.is_autostart():
            desktop.set_autostart(True)
        flag.write_text("ok", encoding="utf-8")
    except Exception:
        pass


if __name__ == "__main__":
    if "--doi-bo-dang" in sys.argv:
        doi_bo_dang()
        sys.exit(0)
    ghi_khoi_chay()
    bo_dang_cu = runner_alive() and desktop.ui_cu(desktop.RUN_MARK)
    if not bo_dang_cu:
        start_runner()
    elif not dang_doi(DATA_DIR / "stop_runner.flag"):
        subprocess.Popen([PY, str(Path(__file__).resolve()), "--doi-bo-dang"], cwd=str(BASE), env=desktop.env(),
                         creationflags=desktop.no_window_flags(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if "--nen" in sys.argv:
        start_ui()
        them_lich_tu_bat_once()
        sys.exit(0)
    import threading
    if desktop.is_up() and desktop.ui_cu() and desktop.tat_ui():  # code mới hơn giao diện đang chạy nền: nạp lại
        ui_moi = threading.Thread(target=start_ui, daemon=True)
        ui_moi.start()
        time.sleep(1)
    else:
        ui_moi = None
    threading.Thread(target=refresh_shortcuts_once, daemon=True).start()
    threading.Thread(target=them_lich_tu_bat_once, daemon=True).start()
    from core import cua_so
    if cua_so.run(start_ui):
        if ui_moi:
            ui_moi.join(5)
        os._exit(0)
    # máy không mở được cửa sổ riêng: dùng cửa sổ Chrome như trước
    if start_ui():
        desktop.open_app_window()
    else:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, "Không mở được giao diện. Xem file data\\logs\\giao_dien.log",
                                         "Sonix Auto", 0x10)
