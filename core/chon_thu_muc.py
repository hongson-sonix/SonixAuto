"""Hộp thoại chọn thư mục trên máy đang chạy tool.
Windows: gọi thẳng cửa sổ của Windows qua PowerShell (bản Python kèm theo app không có tkinter). Không được thì thử tkinter."""
import os
import subprocess
import sys
from pathlib import Path

PS1 = Path(__file__).with_suffix(".ps1")
_TK = ("import sys, tkinter as tk\nfrom tkinter import filedialog\nsys.stdout.reconfigure(encoding='utf-8')\n"
       "r=tk.Tk();r.withdraw();r.attributes('-topmost',True)\n"
       "print(filedialog.askdirectory(title=sys.argv[1],initialdir=sys.argv[2] or None,parent=r,mustexist=True))")


def chon(dang="", title="Chọn thư mục") -> tuple:
    """(thư mục đã chọn, lỗi). Bấm Huỷ thì cả hai đều rỗng. dang: thư mục mở sẵn (không còn thì mở thư mục cha)."""
    d = Path(dang) if dang else None
    while d and not d.is_dir() and d != d.parent:
        d = d.parent
    d = str(d) if d and d.is_dir() else ""
    lenh = [[sys.executable, "-c", _TK, title, d]]
    if sys.platform == "win32":
        ps = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        lenh.insert(0, [str(ps), "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-File", str(PS1)])
    loi = ""
    for x in lenh:
        try:
            r = subprocess.run(x, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace",
                               env={**os.environ, "SX_TITLE": title, "SX_DIR": d},
                               creationflags=0x08000000 if sys.platform == "win32" else 0)
        except subprocess.TimeoutExpired:
            return "", "để quá lâu không chọn"
        except OSError as e:
            loi = loi or str(e)[:150]
            continue
        if r.returncode == 0:
            f = r.stdout.strip().lstrip("\ufeff")
            return (str(Path(f)) if f else ""), ""
        loi = loi or ((r.stderr or "").strip().splitlines() or ["không mở được"])[0][:150]
    return "", loi
