"""Chrome của kênh: mỗi kênh 1 cửa sổ Chrome thật (hồ sơ riêng của kênh), mở 1 lần rồi để đó.

Tool gắn vào cửa sổ đang mở (cổng điều khiển chỉ mở trên máy này 127.0.0.1), mỗi việc mở 1 tab mới, xong đóng tab,
KHÔNG tắt Chrome. Bác đăng nhập / xem bài / xác minh ngay trong cửa sổ đó như Chrome bình thường.
Chrome (từ bản 136) không cho điều khiển hồ sơ Chrome chính của máy, nên mỗi kênh dùng hồ sơ riêng (thư mục
data/profiles/<kênh>, chính là hồ sơ tool đang dùng, đã có sẵn đăng nhập).
"""
import json
import subprocess
import sys
import time
import urllib.request

from .config import DATA_DIR, profile_dir, slug

PORTS = DATA_DIR / "chrome_kenh.json"
BASE_PORT = 9310
URL_START = "https://www.tiktok.com/tiktokstudio"


def enabled(settings) -> bool:
    return bool(settings.get("chrome_kenh", True))


def port_for(channel) -> int:
    """Mỗi kênh 1 cổng cố định (lưu lại để lần sau vẫn đúng cổng)."""
    try:
        m = json.loads(PORTS.read_text(encoding="utf-8"))
    except Exception:
        m = {}
    key = slug(channel)
    if key not in m:
        used = set(m.values())
        p = BASE_PORT
        while p in used:
            p += 1
        m[key] = p
        PORTS.parent.mkdir(parents=True, exist_ok=True)
        PORTS.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    return int(m[key])


def info(channel) -> dict:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port_for(channel)}/json/version", timeout=2) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return {}


def is_open(channel) -> bool:
    return bool(info(channel))


AN_DIR = DATA_DIR / "chrome_an"  # đánh dấu Chrome đang chạy ẩn kiểu cửa sổ ngoài màn hình


def _an_flag(channel):
    return AN_DIR / f"{slug(channel)}.an"


def _an_ngoai_man_hinh(channel) -> bool:
    """Facebook: không chạy kiểu headless (trình duyệt tự xưng «HeadlessChrome», Facebook đọc được ngay),
    mà mở cửa sổ Chrome bình thường đặt ra ngoài màn hình."""
    return str(channel).startswith("fb_")


def is_hidden(channel) -> bool:
    """Chrome của kênh đang chạy ẩn (tool mở để đăng, không có cửa sổ)."""
    i = info(channel)
    return "Headless" in (i.get("Browser", "") + i.get("User-Agent", "")) or _an_flag(channel).exists()


def args(settings, channel, url=URL_START) -> list:
    return [f"--remote-debugging-port={port_for(channel)}", f"--user-data-dir={profile_dir(settings, channel)}",
            "--no-first-run", "--no-default-browser-check", "--lang=vi-VN", url]


def close_chrome(channel, wait=10) -> bool:
    """Tắt Chrome của kênh (dùng khi cần đổi từ chạy ẩn sang có cửa sổ)."""
    try:
        _an_flag(channel).unlink(missing_ok=True)
    except Exception:
        pass
    if not is_open(channel):
        return True
    code = ("from playwright.sync_api import sync_playwright\n"
            "with sync_playwright() as p:\n"
            f"    b = p.chromium.connect_over_cdp('http://127.0.0.1:{port_for(channel)}', timeout=15000)\n"
            "    b.new_browser_cdp_session().send('Browser.close')\n")
    try:
        subprocess.run([sys.executable, "-c", code], timeout=40, capture_output=True,
                       creationflags=0x08000000 if sys.platform == "win32" else 0)
    except Exception:
        pass
    end = time.time() + wait
    while time.time() < end and is_open(channel):
        time.sleep(0.5)
    time.sleep(1.5)  # đợi Chrome nhả hồ sơ
    return not is_open(channel)


def _an_thanh_tac_vu(pid, cho=6) -> int:
    """Cửa sổ chạy ngầm (đặt ngoài màn hình): bỏ biểu tượng khỏi thanh tác vụ Windows. Trả về số cửa sổ đã giấu."""
    if sys.platform != "win32":
        return 0
    n = 0
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.WinDLL("user32")
        u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        u.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
        u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        kieu = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        end = time.time() + cho
        while time.time() < end and not n:
            ds = []

            def _cb(h, _):
                q = wintypes.DWORD()
                u.GetWindowThreadProcessId(h, ctypes.byref(q))
                if q.value == pid and u.IsWindowVisible(h):
                    ds.append(h)
                return True
            u.EnumWindows(kieu(_cb), 0)
            for h in ds:
                ex = u.GetWindowLongPtrW(h, -20)
                u.ShowWindow(h, 0)
                u.SetWindowLongPtrW(h, -20, (ex | 0x80) & ~0x40000)  # TOOLWINDOW, bỏ APPWINDOW
                u.ShowWindow(h, 4)  # hiện lại nhưng không giành con trỏ
                n += 1
            if not n:
                time.sleep(0.3)
    except Exception:
        pass
    return n


def open_chrome(settings, channel, chrome, url=URL_START, wait=20, hidden=False) -> bool:
    """Mở Chrome của kênh (nếu chưa mở). hidden: chạy ẩn, không hiện cửa sổ. True khi đã sẵn sàng.
    Đang chạy ẩn mà cần cửa sổ (đăng nhập, bác bấm Mở) -> tắt bản ẩn rồi mở lại có cửa sổ."""
    if is_open(channel):
        if hidden or not is_hidden(channel):
            return True
        close_chrome(channel)
    if not chrome:
        return False
    flags = 0x00000008 | 0x00000200 if sys.platform == "win32" else 0  # chạy riêng, tắt tool không tắt Chrome
    extra = ["--headless=new", "--window-size=1440,900"] if hidden else []
    try:
        if hidden and _an_ngoai_man_hinh(channel):
            extra = ["--window-position=-32000,-32000", "--window-size=1440,900",
                     "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding"]
            AN_DIR.mkdir(parents=True, exist_ok=True)
            _an_flag(channel).write_text(time.strftime("%Y-%m-%d %H:%M"), encoding="utf-8")
        else:
            _an_flag(channel).unlink(missing_ok=True)
    except Exception:
        pass
    if hidden:  # chạy ngầm: tắt loa cửa sổ này (trang hay tự phát video đang tải lên); file video đăng lên vẫn đủ tiếng
        extra.append("--mute-audio")
    pr = subprocess.Popen([chrome] + extra + args(settings, channel, url), creationflags=flags,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    end = time.time() + wait
    while time.time() < end:
        if is_open(channel):
            if hidden and _an_ngoai_man_hinh(channel):
                _an_thanh_tac_vu(pr.pid)
            return True
        time.sleep(0.5)
    return False


class CdpCtx:
    """Bọc Chrome đang mở cho giống trình duyệt cũ của tool: chỉ thấy/đóng các tab tool tự mở."""

    def __init__(self, browser):
        self._b = browser
        self._c = browser.contexts[0] if browser.contexts else browser.new_context()
        self._own = []

    @property
    def pages(self):
        return [p for p in self._own if not p.is_closed()]

    def new_page(self):
        p = self._c.new_page()
        self._own.append(p)
        return p

    def close(self):
        for p in self._own:
            try:
                if not p.is_closed():
                    p.close()
            except Exception:
                pass
        try:
            self._b.close()  # chỉ ngắt kết nối, cửa sổ Chrome của kênh vẫn mở
        except Exception:
            pass

    def __getattr__(self, name):
        return getattr(self._c, name)


def connect(p, settings, channel, chrome, hidden=False):
    """Gắn vào Chrome của kênh (tự mở nếu chưa mở; hidden = chạy ẩn khi phải tự mở). CdpCtx hoặc None (cách cũ)."""
    if not enabled(settings) or not chrome:
        return None
    if not open_chrome(settings, channel, chrome, hidden=hidden):
        return None
    try:
        return CdpCtx(p.chromium.connect_over_cdp(f"http://127.0.0.1:{port_for(channel)}", timeout=20000))
    except Exception:
        return None
