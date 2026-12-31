"""Giao diện Shopee / YouTube làm y như TikTok: 4 tab Đăng video · Duyệt & xác nhận · Hàng chờ · Tài khoản & cài đặt."""
import html
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import streamlit as st

from . import anh_dai_dien as ad


from . import db, vq
from .config import FOLDER_DONE, FOLDER_ERR, FOLDER_TODO, slug

FMT = db.TIME_FMT
WD = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]
GHI_CHU = {
    "youtube": "Đăng video nông nghiệp lên YouTube Shorts để kéo người đăng ký (chưa bật kiếm tiền nên chưa gắn link Shopee). "
               "Tool tự chọn «không dành cho trẻ em» và để Công khai.",
    "shopee": "Đăng Shopee Video để xây kênh cho Shopee duyệt (chưa gắn giỏ hàng vì chưa mở được giỏ cho tiếp thị liên kết).",
    "fbnick": "Đăng Reels lên trang cá nhân bằng Chrome của nick, chạy ngầm. Facebook cá nhân không hẹn giờ trước được nên "
              "tới giờ tool mới đăng (máy và bộ đăng phải đang bật). Mỗi nick tối đa vài reels/ngày cho an toàn.",
    "fbpage": "Trang này chưa có mã kết nối nên tool đăng Reels bằng Chrome của nick quản lý Trang (Meta Business Suite), "
              "chạy ngầm. Video đã duyệt được tải lên sớm và hẹn giờ ngay trên Facebook, tới giờ Facebook tự đăng.",
}
BADGE = {"vq_ai": ("Đang phân tích", "#64748b"), "vq_nhap": ("Chờ duyệt", "#6d28d9"), "vq_cho": ("Chờ đăng", "#1d4ed8"),
         "vq_dang": ("Đang đăng", "#0e7490"), "vq_hen": ("Đã hẹn giờ trên kênh", "#7c3aed"), "vq_xong": ("Đã đăng", "#047857"), "vq_loi": ("Lỗi", "#be123c"),
         "vq_lo": ("Lỡ giờ", "#c2410c")}
GROUPS = {"sap": ("Sắp đăng", ["vq_cho", "vq_dang"]), "hen": ("Đã lên lịch", ["vq_hen"]), "da": ("Đã đăng", ["vq_xong"]), "loi": ("Lỗi / lỡ giờ", ["vq_loi", "vq_lo"])}


# ---------------- tiện ích ----------------
def _spawn(args):
    from . import desktop
    from .config import BASE_DIR, LOG_DIR
    out = subprocess.DEVNULL
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        out = open(LOG_DIR / "viec_phu.log", "a", encoding="utf-8")
        out.write(f"\n=== {datetime.now():%d/%m %H:%M:%S} {' '.join(map(str, args))}\n")
        out.flush()
    except Exception:
        out = subprocess.DEVNULL
    subprocess.Popen([sys.executable, str(BASE_DIR / "runner.py"), *args], cwd=str(BASE_DIR), env=desktop.env(),
                     creationflags=desktop.no_window_flags(), stdout=out, stderr=out)
    if out is not subprocess.DEVNULL:
        out.close()


def _open_folder(path):
    import os
    try:
        Path(path).mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(path))  # noqa
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception as e:
        st.error(f"Không mở được thư mục: {e}")


def _when(j):
    try:
        return datetime.strptime(j.get("scheduled_at") or "", FMT)
    except ValueError:
        return None


def _thumb(j):
    from . import covers as cov
    for p in [j.get("cover_path")] + [f.get("thumb") for f in (j.get("frames") or [])]:
        if p and Path(p).exists():
            try:
                return cov.thumb(p)
            except Exception:
                return p
    return ""


def _ak(pf, name):
    return f"vq_{pf}_{slug(name)}"


# ---------------- trang chính ----------------
def render(S, pf):
    from .queue_ui import CSS
    for _a in vq.accounts(S, pf):  # tạo sẵn thư mục CHƯA UP / ĐÃ UP / VIDEO LỖI cho từng tài khoản
        vq.tao_thu_muc(S, _a)
    st.markdown(CSS, unsafe_allow_html=True)
    ten = vq.PF[pf]["ten"]
    st.caption(GHI_CHU[pf])
    accs = vq.accounts(S, pf)
    vq.ghim_goc(S)
    if pf == "youtube":
        ad.cap_nhat_youtube(accs)
    st.markdown(ad.css(pf, [a["name"] for a in accs], f"vq_pick_{pf}")
                + ad.css(pf, [a["name"] for a in sorted(accs, key=lambda a: not a.get("logged_in"))], f"vq_cd_{pf}"), unsafe_allow_html=True)
    t = st.tabs(["Đăng video", "Duyệt & xác nhận", "Hàng chờ", "Tài khoản & cài đặt"], key=f"vq_tabs_{pf}", on_change="rerun")
    if not accs:
        with t[3]:
            st.info(f"Chưa có tài khoản {ten} nào. Thêm tài khoản rồi bấm Đăng nhập.")
            _them(S, pf)
        with t[0]:
            st.info(f"Qua tab **Tài khoản & cài đặt** thêm tài khoản {ten} trước.")
        return
    if pf == "shopee":
        _nhac_dieu_khoan(S, accs)
    for i, fn in enumerate((_tab_dang, _tab_duyet, _tab_hang_cho, _tab_tai_khoan)):
        if getattr(t[i], "open", True) is not False:
            with t[i]:
                fn(S, pf, accs)


def _nhac_dieu_khoan(S, accs):
    """Tài khoản Shopee mới bị kẹt vì chưa chấp nhận điều khoản Shopee Video: hỏi bác 1 lần, đồng ý xong đăng tiếp."""
    for a in accs:
        ket = [] if a.get("dong_y_dk") else [j for j in vq.jobs("shopee", a["name"], ["vq_cho", "vq_loi"]) if vq.can_dieu_khoan(j)]
        if not ket:
            continue
        with st.container(border=True):
            st.warning(f"**{a['name']}**: {len(ket)} video chưa lên được. Shopee yêu cầu tài khoản mới chấp nhận [Điều khoản dịch vụ Shopee Video](https://help.shopee.vn/portal/article/125582) "
                       "trước khi đăng. Bác đọc điều khoản, đồng ý thì bấm nút dưới, app sẽ tích ô này giúp bác mỗi lần đăng.")
            if st.button("Tôi đồng ý, đăng tiếp", key=f"vqdk_{slug(a['name'])}", type="primary"):
                n = vq.dong_y_dieu_khoan(S, a["name"])
                st.toast(f"Đã đưa {n} video của «{a['name']}» quay lại hàng chờ.")
                st.rerun()


def render_trang(S, a):
    """Đăng Reels cho 1 Trang Facebook (không có mã kết nối) hoặc 1 nick cá nhân: giống Vườn Shopee/YouTube, dùng Chrome của nick."""
    from .queue_ui import CSS
    pf = a.get("pf") or "fbpage"
    vq.tao_thu_muc(S, a)
    st.markdown(CSS, unsafe_allow_html=True)
    st.caption(GHI_CHU[pf])
    accs = [a]
    st.markdown(ad.css(pf, [a["name"]], f"vq_pick_{pf}"), unsafe_allow_html=True)
    t = st.tabs(["Đăng video", "Duyệt & xác nhận", "Hàng chờ", "Cài đặt"], key=f"vq_tabs_{pf}_{slug(a['name'])}", on_change="rerun")
    for i, fn in enumerate((_tab_dang, _tab_duyet, _tab_hang_cho)):
        if getattr(t[i], "open", True) is not False:
            with t[i]:
                fn(S, pf, accs)
    if getattr(t[3], "open", True) is not False:
        with t[3]:
            with st.container(border=True):
                _settings(S, pf, a)


def _hop_chon_thu_muc(dang="", title="Chọn thư mục") -> str:
    """Mở hộp thoại chọn thư mục của Windows trên máy này, mở sẵn ở thư mục đang dùng. Bấm huỷ thì trả về chuỗi rỗng."""
    code = ("import sys, tkinter as tk\nfrom tkinter import filedialog\nsys.stdout.reconfigure(encoding='utf-8')\n"
            "r=tk.Tk();r.withdraw();r.attributes('-topmost',True)\n"
            "print(filedialog.askdirectory(title=sys.argv[1],initialdir=sys.argv[2] or None,parent=r,mustexist=True))")
    d = Path(dang) if dang else None
    while d and not d.is_dir() and d != d.parent:
        d = d.parent
    try:
        r = subprocess.run([sys.executable, "-c", code, title, str(d) if d and d.is_dir() else ""], capture_output=True, text=True,
                           timeout=600, encoding="utf-8", creationflags=0x08000000 if sys.platform == "win32" else 0)
    except Exception as e:
        st.session_state["_loi_chon_tm"] = str(e)[:150]
        return ""
    if r.returncode:
        st.session_state["_loi_chon_tm"] = (r.stderr or "").strip().splitlines()[-1:] or "không mở được"
    f = r.stdout.strip()
    return str(Path(f)) if f else ""


def _o_thu_muc(nhan, key, value="", **kw) -> str:
    """Ô đường dẫn + nút «Chọn thư mục» mở hộp thoại Windows: trỏ tới thư mục rồi bấm chọn, không cần dán đường dẫn."""
    if key not in st.session_state:
        st.session_state[key] = value

    def _bam():
        f = _hop_chon_thu_muc(st.session_state.get(key, "").strip().strip('"'), nhan)
        if f:
            st.session_state[key] = f
    c = st.columns([4, 1.3], vertical_alignment="bottom")
    tn = c[0].text_input(nhan, key=key, **kw).strip().strip('"')
    c[1].button("Chọn thư mục", icon=":material/folder_open:", key=key + "_mo", on_click=_bam, width="stretch",
                help="Mở cửa sổ chọn thư mục trên máy này. Không thấy cửa sổ thì nhìn dưới thanh tác vụ.")
    loi = st.session_state.pop("_loi_chon_tm", None)
    if loi:
        st.warning(f"Không mở được cửa sổ chọn thư mục ({loi}). Bác dán đường dẫn vào ô bên trái.")
    return tn


def _tro(S, pf, name, f):
    """Đặt «Nguồn khác» cho tài khoản, lưu ngay (gọi trong on_click / on_change)."""
    k = _ak(pf, name)
    if vq.tro_thu_muc(S, vq.acc(S, pf, name), f):
        a = vq.acc(S, pf, name)
        st.session_state[k + "_tn"] = a.get("thu_muc_ngoai", "")
        st.session_state.pop(k + "_tu", None)
        kg = vq.kenh_cua_thu_muc(S, f)
        st.toast(f"«{name}»: đó là thư mục của kênh TikTok «{kg}», tool gom cả kênh: TikTok đăng rồi video vẫn còn cho nơi này" if kg
                 else f"«{name}»: lấy video từ nguồn khác {vq.folder(S, a)}" if vq.la_ngoai(a)
                 else f"«{name}»: đó là thư mục CHƯA UP của kênh, tool lấy video ở đó như bình thường")


def _bo_nk(S, pf, name):
    k = _ak(pf, name)
    vq.bo_nguon_khac(S, vq.acc(S, pf, name))
    st.session_state[k + "_tn"] = ""
    st.session_state.pop(k + "_tu", None)
    st.toast(f"«{name}»: đã xoá nguồn khác. Lần duyệt sau lấy video trong CHƯA UP.")


def _dan_nk(S, pf, name):
    f = st.session_state.get(_ak(pf, name) + "_tn", "").strip().strip('"')
    if not f:
        _bo_nk(S, pf, name)
    elif Path(f).is_dir():
        _tro(S, pf, name, f)
    # không thấy thư mục: chưa lưu, màn hình báo ngay dưới ô


def _luu_tu(S, pf, name):
    vq.set_acc(S, pf, name, tu_video=st.session_state.get(_ak(pf, name) + "_tu") or "")


def _chon_tm(S, pf, name):
    a = vq.acc(S, pf, name)
    _tro(S, pf, name, _hop_chon_thu_muc(str(vq.folder(S, a)), f"Chọn nguồn video khác cho «{name}»"))


def _loi_hop():
    loi = st.session_state.pop("_loi_chon_tm", None)
    if loi:
        st.warning(f"Không mở được cửa sổ chọn thư mục ({loi}). Bác dán đường dẫn vào ô «Nguồn khác» ở tab Tài khoản & cài đặt.")


def _nguon_video(S, pf, a):
    """Cài đặt nơi lấy video: thư mục gốc cố định + «Nguồn khác» (không bắt buộc)."""
    name, k = a["name"], _ak(pf, a["name"])
    g, ngoai = vq.goc(S, a), vq.la_ngoai(a)
    with st.container(border=True):
        c = st.columns([4, 1.3], vertical_alignment="center")
        c[0].markdown("📁 **Thư mục gốc** (cố định, app tạo sẵn) · " + ("🟢 đang dùng" if not ngoai else "⚪ đang nghỉ vì có nguồn khác")
                      + f" · {len(vq.ds_ngoai(g / FOLDER_TODO))} video trong CHƯA UP")
        if c[1].button("Mở thư mục", key=k + "_mogoc", width="stretch"):
            _open_folder(g / FOLDER_TODO)
        st.caption(f"📥 Bỏ video chờ đăng vào: **{g / FOLDER_TODO}**  \n📤 Đăng xong tự chuyển sang: {g / FOLDER_DONE}  \n"
                   f"⚠️ Video lỗi không đăng được: {g / FOLDER_ERR}")
    with st.container(border=True):
        st.markdown("🔗 **Nguồn khác** (không bắt buộc) · " + ("🟢 đang dùng" if ngoai else "⚪ chưa đặt"))
        if k + "_tn" not in st.session_state:
            st.session_state[k + "_tn"] = a.get("thu_muc_ngoai", "")
        c = st.columns([4, 1.3, 1.1], vertical_alignment="bottom")
        tn = c[0].text_input("Thư mục chứa video cần đăng", key=k + "_tn", placeholder=r"ví dụ E:\DONE\ĐÃ UP", on_change=_dan_nk, args=(S, pf, name),
                             help="Bấm «Chọn thư mục» rồi trỏ tới thư mục chứa video, hoặc dán đường dẫn rồi Enter. Lưu luôn.").strip().strip('"')
        c[1].button("Chọn thư mục", icon=":material/folder_open:", key=k + "_doi2", on_click=_chon_tm, args=(S, pf, name), width="stretch",
                    help="Không thấy cửa sổ thì nhìn dưới thanh tác vụ.")
        c[2].button("Xoá", icon=":material/link_off:", key=k + "_bonk", on_click=_bo_nk, args=(S, pf, name), width="stretch", disabled=not (ngoai or tn),
                    help="Chỉ xoá đường dẫn, không xoá video. Video đã đăng, đã lên lịch để nguyên. Lần duyệt sau lấy từ CHƯA UP.")
        _loi_hop()
        d = Path(tn) if tn else None
        if d and not d.is_dir():
            st.warning("Không thấy thư mục này. Bác kiểm tra lại đường dẫn (ổ đĩa có đang cắm không).")
        elif d and ngoai:
            ds = [p.name for p in vq.ds_ngoai(d)]
            if ds:
                tu = a.get("tu_video") or ""
                if st.session_state.get(k + "_tu") not in ds:
                    st.session_state[k + "_tu"] = tu if tu in ds else ds[0]
                st.selectbox("Bắt đầu từ video", ds, key=k + "_tu", on_change=_luu_tu, args=(S, pf, name),
                             format_func=lambda x: f"{ds.index(x) + 1}. {x}",
                             help="Video đứng trước video này sẽ bỏ qua (ví dụ bác đã đăng tay rồi).")
                con = vq.video_moi(S, a)
                st.caption(f"{len(ds)} video trong thư mục · **còn {len(con)} video** chưa duyệt"
                           + (f" · lần duyệt tới bắt đầu từ **{con[0].name}**" if con else " · đã duyệt hết"))
            else:
                st.warning("Thư mục này chưa có video nào.")
                _goi_y_con(S, pf, name, d, k)
        st.caption("Có nguồn khác thì tool lấy video ở đây thay cho CHƯA UP. Video đăng xong hay bị lỗi **vẫn nằm nguyên chỗ cũ**, tool tự nhớ và lần sau lấy video "
                   "tiếp theo, không lấy lại video cũ. Xoá đường dẫn thì quay về CHƯA UP.")


def _luu_gom(S, pf, name, wk):
    vq.set_acc(S, pf, name, kenh_gom=list(st.session_state.get(wk) or []))


def _luu_bo_gom(S, pf, name, kenh, wk):
    """Bác đánh dấu video của kênh đã đăng ở đây rồi (hoặc không muốn đăng): nhớ để bỏ qua, không đụng file."""
    chon = set(st.session_state.get(wk) or [])
    a = vq.acc(S, pf, name)
    cua_kenh = {vq.ma_video(p): p.name for p in vq.ds_kenh(S, kenh)}
    vq.set_acc(S, pf, name, bo_qua=[x for x in a.get("bo_qua") or [] if x not in cua_kenh] + [m for m, t in cua_kenh.items() if t in chon])


def _bo_het_da_up(S, pf, name, kenh, wk):
    st.session_state[wk] = list(dict.fromkeys(list(st.session_state.get(wk) or [])
                                              + [p.name for p in vq.ds_kenh(S, kenh) if p.parent.name == FOLDER_DONE and p.name in st.session_state.get(wk + "_ds", [])]))
    _luu_bo_gom(S, pf, name, kenh, wk)


def _gom_kenh(S, pf, a, k):
    """Chọn nhiều kênh TikTok đổ chung vào tài khoản này: chọn 1 lần, app nhớ."""
    name, ten = a["name"], vq.PF[pf]["ten"]
    kenhs = [c["name"] for c in S.get("channels") or []]
    if not kenhs:
        st.caption("App chưa có kênh TikTok nào.")
        return
    wk = k + "_gom"
    st.session_state[wk] = vq.kenh_gom(S, a)
    st.multiselect(f"Kênh TikTok đổ chung vào {ten} «{name}»", kenhs, key=wk, on_change=_luu_gom, args=(S, pf, name, wk),
                   placeholder="Chọn 1 hoặc nhiều kênh",
                   help="Chọn 1 lần, app nhớ. Mỗi lần duyệt app tự gom video mới của mọi kênh đã chọn (CHƯA UP và ĐÃ UP), xếp xen kẽ. "
                        "Không chép, không chuyển file: TikTok vẫn đăng bình thường.")
    moi = vq.moi_theo_kenh(S, a)
    da = vq._known(pf, name)
    for x in vq.kenh_gom(S, a):
        ds = [p for p in vq.ds_kenh(S, x) if str(p) not in da]
        bo = set(a.get("bo_qua") or [])
        pl = [q for q, tm in (a.get("pl_thu_muc") or {}).items()
              if f"TIKTOK/{x}".upper() in [str(t).upper() for t in tm]] if pf == "youtube" else []
        st.markdown(f"**{html.escape(x)}** · {len(moi.get(x, []))} video mới" + (f" · 📃 {html.escape(', '.join(pl))}" if pl else ""))
        if not ds:
            continue
        w = f"{wk}_bo_{x}"
        st.session_state[w + "_ds"] = [p.name for p in ds]
        st.session_state[w] = [p.name for p in ds if vq.ma_video(p) in bo]
        c = st.columns([2.6, 1.5], vertical_alignment="bottom")
        c[0].multiselect(f"Bỏ qua (đã đăng {ten} rồi / không đăng)", [p.name for p in ds], key=w, on_change=_luu_bo_gom, args=(S, pf, name, x, w),
                         placeholder="Chọn video không cần đăng nữa")
        c[1].button("Bỏ qua hết ĐÃ UP", key=w + "_het", on_click=_bo_het_da_up, args=(S, pf, name, x, w), width="stretch",
                    disabled=not any(p.parent.name == FOLDER_DONE for p in ds),
                    help=f"Dùng khi video cũ của kênh đã có trên {ten}. Chỉ lấy video mới từ giờ.")


def _nguon_cua(S, p) -> str:
    """Tên nguồn của video: tên kênh TikTok, hoặc «Thư mục riêng» của tài khoản."""
    from . import channels
    for c in S.get("channels") or []:
        if channels.channel_dir(S.get("root_folder") or "", c["name"]) in Path(p).parents:
            return c["name"]
    return "Thư mục riêng"


def _luu_so(S, pf, name, nguon, wk):
    a = vq.acc(S, pf, name)
    vq.set_acc(S, pf, name, gom_so={**(a.get("gom_so") or {}), nguon: int(st.session_state[wk])})


def _so_theo_kenh(S, pf, a, vids, k) -> list:
    """Chọn số video riêng cho từng kênh TikTok gom vào (0 = kênh đó nghỉ lần này). App nhớ số cho lần sau."""
    nhom = {}
    for v in vids:
        nhom.setdefault(_nguon_cua(S, v), []).append(v)
    nho, lay = a.get("gom_so") or {}, []
    ds = list(nhom.items())
    for i in range(0, len(ds), 4):
        for c, (ten, vs) in zip(st.columns(4), ds[i:i + 4]):
            wk = f"{k}_so_{ten}"
            st.session_state[wk] = min(int(nho.get(ten, 5)), len(vs))
            m = c.number_input(f"{ten} (có {len(vs)})", 0, len(vs), key=wk, on_change=_luu_so, args=(S, pf, a["name"], ten, wk),
                               help="Số video lấy lần này, theo thứ tự tên file. Để 0 thì bỏ qua kênh này lần này. App nhớ cho lần sau.")
            c.caption(f"tới: {vs[0].name}" + (f" → {vs[int(m) - 1].name}" if m > 1 else "") if m else "nghỉ lần này")
            lay += vs[:int(m)]
    chon = set(lay)
    ra = [v for v in vids if v in chon]
    st.caption(f"Phân tích **{len(ra)}** video, {len(vids) - len(ra)} video còn lại để lần sau.")
    return ra


def _goi_y_con(S, pf, name, d, k):
    """Thư mục không có video nhưng thư mục con có: đưa nút bấm chọn luôn."""
    con = vq.thu_muc_con(d)[:6]
    if con:
        st.caption("Video nằm trong các thư mục con, bác bấm chọn 1 thư mục:")
        for c, (x, n) in zip(st.columns(max(3, len(con))), con):
            c.button(f"{x.name} · {n} video", key=f"{k}_con_{x.name}", on_click=_tro, args=(S, pf, name, str(x)), width="stretch")


def _vi_sao_het(S, a, d, co) -> str:
    """Thư mục còn video mà báo 0 mới: ghi rõ từng video đang nằm ở đâu, giờ nào."""
    js = {Path(j["video_path"]).name: j for j in vq.jobs(a["pf"], a["name"]) if Path(j["video_path"]).parent == Path(d)}
    ds = [p.name for p in vq.ds_ngoai(d)]
    dong = []
    for x in ds:
        j = js.get(x)
        if j:
            t = _when(j)
            dong.append(f"- **{x}** · {BADGE.get(j['status'], (j['status'],))[0]}" + (f" · {t:%H:%M ngày %d/%m}" if t else ""))
    khac = co - len(dong)
    ra = f"Còn {co} video trong thư mục nhưng **không còn video mới để phân tích**:  \n" + "\n".join([""] + dong[:12])
    if len(dong) > 12:
        ra += f"\n- ... và {len(dong) - 12} video nữa"
    if khac:
        ra += f"\n- {khac} video khác: đã đăng, đã bỏ, vừa chép vào (chờ 20 giây)" + ("" if a["pf"] == "youtube" else " hoặc là video ngang (chỉ đăng YouTube)")
    return ra + "\n\nXem và đổi giờ ở tab **Hàng chờ**. Tải lên xong tool mới chuyển video sang ĐÃ UP." if not vq.la_ngoai(a) else ra + "\n\nXem và đổi giờ ở tab **Hàng chờ**."


# ---------------- tab 1: Đăng video ----------------
def _tab_dang(S, pf, accs):
    from .config import MODELS, ai_key
    from . import fb_post
    st.header("Bước 1 · Chọn tài khoản cần đăng")
    with st.spinner("Đang đọc danh sách video... (thư mục nhiều video thì lần đầu mất vài giây)"):
        moi = {a["name"]: vq.video_moi(S, a) for a in accs}
    dang_pt = {a["name"]: len(vq.jobs(pf, a["name"], ["vq_ai"])) for a in accs}
    names = [a["name"] for a in accs]

    def _lab(n):
        return f"{n} · {len(moi[n])} mới" + (f" · {dang_pt[n]} đang phân tích" if dang_pt[n] else "")

    sel = st.pills("Bấm để chọn / bỏ chọn tài khoản", names, selection_mode="multi", key=f"vq_pick_{pf}",
                   default=[n for n in names if moi[n]] or names, format_func=_lab) or []
    if not sel:
        st.info("Chưa chọn tài khoản nào. Bấm vào tên ở trên để chọn.")
    chon = {}
    for n in sel:
        a = vq.acc(S, pf, n)
        k = _ak(pf, n)
        r = st.columns([3, 1.1, 1.1, 2])
        r[0].markdown(ad.chip(pf, n) + f"**{n}** · {len(moi[n])} video mới · " + ("🔗 Nguồn khác" if vq.la_ngoai(a) else "📁 CHƯA UP") + f" `{vq.folder(S, a)}`"
                      + (f" · {dang_pt[n]} đang phân tích" if dang_pt[n] else ""), unsafe_allow_html=True)
        if r[1].button("Mở thư mục", key=k + "_open"):
            _open_folder(vq.folder(S, a))
        if a.get("nguon") == "chung" and r[2].button("Chép video mới", key=k + "_chep",
                                                     help=f"Chép video mới từ kênh TikTok «{a.get('kenh')}» sang"):
            st.toast(f"Đã chép {vq.chep_chung(S, a)} video")
            st.rerun()
        if vq.la_ngoai(a):
            r[2].button("Xoá nguồn khác", key=k + "_doi", on_click=_bo_nk, args=(S, pf, n),
                        help="Quay về lấy video trong CHƯA UP. Chỉ xoá đường dẫn, không xoá video; video đã lên lịch để nguyên.")
            cho = len(vq.video_moi(S, {**a, "nguon": "rieng"}))
            if cho:
                st.caption(f"📁 CHƯA UP của kênh cũng đang có {cho} video mới, sẽ lấy khi bác xoá nguồn khác.")
        elif a.get("nguon") != "chung":
            r[2].button("Nguồn khác", key=k + "_doi", on_click=_chon_tm, args=(S, pf, n),
                        help="Lấy video từ 1 thư mục khác trên máy: giữ nguyên file, tool tự nhớ đã đăng tới đâu.")
        _loi_hop()
        gom = vq.kenh_gom(S, a)
        if S.get("channels"):
            with r[3].popover(f"Gom kênh TikTok ({len(gom)})" if gom else "Gom nhiều kênh TikTok", icon=":material/merge:", width="stretch"):
                _gom_kenh(S, pf, a, k + "_b1")
        if gom:
            tk = vq.moi_theo_kenh(S, a)
            st.caption("🎵 Gom từ TikTok: " + " · ".join(f"**{x}** {len(tk.get(x, []))} mới" for x in gom)
                       + (" · xếp xen kẽ, bấm Phân tích 1 lần là xong hết" if moi[n] else " · đã lấy hết"))
        elif not moi[n]:
            d = vq.folder(S, a)
            co = len(vq.ds_ngoai(d))
            if co:
                st.info(_vi_sao_het(S, a, d, co))
            elif not d.is_dir():
                st.warning(f"Không thấy thư mục {d}. Bác kiểm tra ổ đĩa có đang cắm không.")
            else:
                st.caption("Thư mục này đang trống.")
                if vq.la_ngoai(a):
                    _goi_y_con(S, pf, n, d, k + "_b1")
        if not a.get("logged_in"):
            st.caption(f"⚠️ «{n}» chưa đăng nhập (tab Tài khoản & cài đặt)")
        vids = moi[n]
        if len(vids) > 1:
            q = st.columns([1.3, 1.2, 3])
            mode = q[0].segmented_control("Phân tích", ["all", "n", "pick"], default=a.get("cach_lay") or ("n" if len(vids) > 20 else "all"), key=k + "_md",
                                          label_visibility="collapsed",
                                          format_func={"all": "Tất cả", "n": "Số lượng", "pick": "Chọn video"}.get)
            if mode in ("all", "n") and mode != a.get("cach_lay") and (a.get("cach_lay") or mode != ("n" if len(vids) > 20 else "all")):
                vq.set_acc(S, pf, n, cach_lay=mode)  # nhớ cách chọn cho lần sau
            if mode == "n" and gom:
                vids = _so_theo_kenh(S, pf, a, vids, k)
            elif mode == "n":
                st.session_state[k + "_nn"] = max(1, min(int((a.get("gom_so") or {}).get("", 10)), len(vids)))
                kk = q[1].number_input("Bao nhiêu video", 1, len(vids), key=k + "_nn", label_visibility="collapsed",
                                       on_change=_luu_so, args=(S, pf, n, "", k + "_nn"), help="App nhớ số này cho lần sau.")
                q[2].caption(f"Phân tích **{kk}** video đầu (theo tên file), {len(vids) - kk} video còn lại để lần sau.")
                vids = vids[:int(kk)]
            elif mode == "pick":
                nhan = {str(v): (f"{_nguon_cua(S, v)} · " if gom else "") + v.name for v in vids}
                pk = st.multiselect(f"Chọn video của «{n}»", list(nhan), key=k + "_pk", format_func=lambda x: nhan.get(x, Path(x).name),
                                    placeholder="Bấm để chọn video (gõ tên file hoặc tên kênh để tìm nhanh)")
                vids = [v for v in vids if str(v) in set(pk)]
        chon[n] = vids
    st.header("Bước 2 · Chọn AI viết tiêu đề & mô tả")
    opts = [m for m in MODELS if ai_key(S, m)]
    if opts:
        cur = fb_post.fb_model(S)
        model = st.radio("AI viết bằng", opts, index=opts.index(cur) if cur in opts else 0, key=f"vq_mdl_{pf}",
                         format_func=lambda m: MODELS[m])
    else:
        model = ""
        st.warning("Chưa có API key AI (tab Cài đặt chung) → tool dùng mô tả mẫu, bác sửa tay ở tab Duyệt.")
    total = sum(len(v) for v in chon.values())
    if st.button(f"Bước 3 · Phân tích {total} video", type="primary", disabled=total == 0, key=f"vq_go_{pf}"):
        for n, vids in chon.items():
            if vids:
                vq.them_vao(S, vq.acc(S, pf, n), vids, model)
                _spawn(["--vq", f"ai:{pf}:{n}"])
        st.session_state[f"vq_msg_{pf}"] = total
        st.rerun()
    if st.session_state.pop(f"vq_msg_{pf}", 0):
        st.success("Đã đưa video vào phân tích **chạy ngầm**. Xong tool tự xếp lịch, video hiện ở tab **Duyệt & xác nhận**.")
    cho_ai = [(n, c) for n, c in dang_pt.items() if c]
    if cho_ai:
        st.info("Đang phân tích: " + " · ".join(f"{n}: {c} video" for n, c in cho_ai) + ". Bấm F5 sau ít phút.")
        if st.button("Phân tích lại video đang chờ (nếu bị dừng giữa chừng)", key=f"vq_rerun_{pf}"):
            for n, _ in cho_ai:
                _spawn(["--vq", f"ai:{pf}:{n}"])
            st.toast("Đã chạy lại phân tích ở nền.")


# ---------------- tab 2: Duyệt & xác nhận (y như TikTok) ----------------
PER_PAGE = 10


def _k(p, jid):
    return f"vq2{p}_{jid}"


def _sig(j):
    """Dấu nhận biết nội dung trong máy (không chỉ theo phút: AI viết xong cùng phút vẫn nhận ra)."""
    return "|".join(str(j.get(k) or "") for k in ("updated_at", "status", "cart_name", "caption", "hashtags", "scheduled_at", "yt_playlists", "sp_dung_lai"))


def _vua_ve(jid, lui=0):
    """Thẻ video này có được vẽ ở lần chạy trước không. Chuyển tab/trang rồi quay lại, Streamlit có thể gửi về giá trị ô cũ
    (trống) như thể bác vừa sửa -> không được lưu những giá trị đó."""
    return st.session_state.get(_k("ve", jid)) == st.session_state.get("_lan_chay", 0) - lui


def _fresh(jid):
    """True nếu ô trên màn hình đang khớp bản trong máy (tránh ô cũ còn sót ghi đè nội dung AI vừa viết)."""
    if not _vua_ve(jid):
        return False
    j = db.get_job(jid)
    return bool(j) and st.session_state.get(_k("sig", jid)) == _sig(j)


def _mark(jid):
    j = db.get_job(jid)
    if j:
        st.session_state[_k("sig", jid)] = _sig(j)


def _save(jid, field, p):
    if not _fresh(jid):
        return
    db.update_job(jid, **{field: st.session_state.get(_k(p, jid), "")})
    _mark(jid)


def _save_pl(jid):
    if not _fresh(jid):
        return
    db.update_job(jid, yt_playlists=json.dumps(st.session_state.get(_k("pl", jid)) or [], ensure_ascii=False))
    _mark(jid)


def _save_dl(jid):
    if not _fresh(jid):
        return
    db.update_job(jid, sp_dung_lai=int(bool(st.session_state.get(_k("dl", jid)))))
    _mark(jid)


def _dl_nhieu(ids, bat, mk):
    for i in ids:
        db.update_job(i, sp_dung_lai=int(bat))
        _forget(i)
    st.session_state[mk] = f"{'Cho phép' if bat else 'Không cho'} người khác dùng lại nội dung: {len(ids)} video."


def _save_time(jid):
    if not _fresh(jid):
        return
    d, t = st.session_state.get(_k("d", jid)), st.session_state.get(_k("t", jid))
    if d and t:
        db.update_job(jid, scheduled_at=datetime.combine(d, t).strftime(FMT), time_by_user=1)
        _mark(jid)


def _init(j):
    """Đổ nội dung trong máy vào ô. Nội dung trong máy đổi (AI viết xong, xếp lịch...) thì ô cập nhật theo."""
    jid = j["id"]
    ve = _vua_ve(jid, 1)
    st.session_state[_k("ve", jid)] = st.session_state.get("_lan_chay", 0)
    if ve and st.session_state.get(_k("sig", jid)) == _sig(j) and _k("ti", jid) in st.session_state:
        return
    st.session_state[_k("ti", jid)] = j.get("cart_name") or ""
    st.session_state[_k("ca", jid)] = j.get("caption") or ""
    st.session_state[_k("ha", jid)] = j.get("hashtags") or ""
    st.session_state[_k("pl", jid)] = vq.pl_cua(j)
    st.session_state[_k("dl", jid)] = bool(1 if j.get("sp_dung_lai") is None else j["sp_dung_lai"])
    t = _when(j) or (datetime.now() + timedelta(hours=1)).replace(second=0, microsecond=0)
    st.session_state[_k("d", jid)] = t.date()
    st.session_state[_k("t", jid)] = t.time()
    st.session_state[_k("sig", jid)] = _sig(j)


def _forget(jid):
    for p in ("ti", "ca", "ha", "pl", "dl", "d", "t", "sig", "play"):
        st.session_state.pop(_k(p, jid), None)


def _plan(a):
    return {"per_day": int(a.get("per_day") or vq.PF[a["pf"]]["tối_đa"]), "gap_min": int(a.get("gap_min") or 120),
            "start": a.get("p_start") or "07:00", "end": a.get("p_end") or "21:30",
            "golden_first": bool(a.get("golden_first", True)), "golden_per_slot": int(a.get("golden_per_slot") or 1)}


def _xep(S, a, target, start_dt, p):
    """Xếp giờ như TikTok: ưu tiên giờ vàng, mỗi ngày tối đa N video, cách nhau ít nhất X phút."""
    target = sorted(target, key=(lambda j: j["id"]) if vq.kenh_gom(S, a) else (lambda j: vq._natural(Path(j["video_path"]))))
    ds = vq.xep_khung(S, vq.acc(S, a["pf"], a["name"]) or a, target, start_dt, p, dung_gio=True)
    for j, t in ds:
        db.update_job(j["id"], scheduled_at=t.strftime(FMT), time_by_user=0)
        _forget(j["id"])
    return len(ds)


def _gold(S, s):
    from . import schedule as sch
    try:
        return " <span class='gold'>giờ vàng</span>" if sch.is_golden(datetime.strptime(s, FMT), S.get("golden_hours") or []) else ""
    except Exception:
        return ""


def _root(S):
    return S.get("root_folder", "")


def _use_theme(ids, theme, mk):
    from . import covers as cov
    ok, err = 0, ""
    for i in ids:
        j = db.get_job(i)
        if not j:
            continue
        try:
            db.update_job(i, cover_path=cov.make_cover(j, theme), cover_by_user=1)
            _forget(i)
            ok += 1
        except Exception as e:
            err = str(e)[:150]
    st.session_state[mk] = (f"Đã đặt ảnh bìa «{Path(theme).name}» cho {ok} video." if ok else "") + (f" Lỗi: {err}" if err else "")


def _ai_cover(ids, mk):
    from . import analyze as ana
    ok = 0
    for i in ids:
        j = db.get_job(i)
        c = ana.ai_cover(j) if j else ""
        if c:
            db.update_job(i, cover_path=c, cover_by_user=1)
            _forget(i)
            ok += 1
    st.session_state[mk] = f"Đã trả {ok} video về ảnh bìa AI chọn."


def _set_frame(jid, idx):
    from . import analyze as ana
    j = db.get_job(jid)
    db.update_job(jid, cover_path=ana.set_cover(j, idx), cover_by_user=1)
    _forget(jid)


def _upload(S, wkey, nkey, ids, mk):
    from . import covers as cov
    files = st.session_state.get(wkey) or []
    files = files if isinstance(files, list) else [files]
    st.session_state[nkey] = st.session_state.get(nkey, 0) + 1
    if not _root(S):
        st.session_state[mk] = "Chưa có thư mục gốc (tab TikTok > Đăng video) nên chưa lưu được ảnh."
        return
    saved, err = [], ""
    for f in files:
        try:
            saved.append(cov.save_upload(_root(S), f.name, f.getvalue()))
        except Exception as e:
            err = f"{f.name}: không đọc được ảnh ({str(e)[:80]})"
    if ids and saved:
        _use_theme(ids, str(saved[-1]), mk)
    else:
        st.session_state[mk] = (f"Đã thêm {len(saved)} ảnh vào thư viện ảnh bìa." if saved else "") + (f" {err}" if err else "")


def _tab_duyet(S, pf, accs):
    jobs_all = [j for a in accs for j in vq.jobs(pf, a["name"], ["vq_nhap"])]
    dang_pt = sum(len(vq.jobs(pf, a["name"], ["vq_ai"])) for a in accs)
    if dang_pt:
        st.info(f"Còn {dang_pt} video đang phân tích ở nền, xong sẽ hiện ở đây (bấm F5).")
    if not jobs_all:
        st.info("Chưa có video chờ duyệt. Qua tab **Đăng video** để phân tích.")
        return
    st.markdown("**Giờ vàng:** " + " · ".join(f"<span class='gold'>{g}</span>" for g in S.get("golden_hours") or []),
                unsafe_allow_html=True)
    for a in accs:
        jobs = [j for j in jobs_all if j["channel"] == a["name"]]
        if jobs:
            _duyet_acc(S, pf, a, jobs)


def _duyet_acc(S, pf, a, jobs):
    from . import covers as cov
    from . import schedule as sch
    name, ck = a["name"], _ak(pf, a["name"])
    root = _root(S)
    themes = [str(p) for p in cov.theme_files(root)] if root else []
    st.divider()
    st.markdown(f"## {ad.chip(pf, name)}{html.escape(name)} · {len(jobs)} video", unsafe_allow_html=True)
    sel_ids = [j["id"] for j in jobs if st.session_state.get(_k("sel", j["id"]))]
    p = _plan(a)

    # ----- Số video từng ngày -----
    dem = {}
    for s_ in vq.taken(pf, name):
        dem[s_[:10]] = dem.get(s_[:10], 0) + 1
    if dem:
        days = sorted(dem)[:21]
        thieu = [d for d in days[1:] if dem[d] < p["per_day"]]
        with st.expander("Số video từng ngày" + (f" · {len(thieu)} ngày còn thiếu" if thieu else " · đủ"), expanded=False):
            st.markdown(" ".join(
                f'<span style="display:inline-block;margin:3px;padding:4px 10px;border-radius:10px;'
                f'background:{"rgba(190,18,60,.18)" if dem[d] < p["per_day"] else "rgba(4,120,87,.18)"}">'
                f'{datetime.strptime(d, "%Y-%m-%d"):%d/%m} <b>{dem[d]}/{p["per_day"]}</b></span>' for d in days),
                unsafe_allow_html=True)

    # ----- Xếp lịch -----
    with st.expander("Xếp lịch tự động (ưu tiên giờ vàng)", expanded=False):
        st.caption(f"Cài đặt này **lưu riêng cho {name}**: lần sau tự điền sẵn. Giờ vàng ngoài khung 'Đăng từ - Đến' không dùng.")
        gom, chia = vq.kenh_gom(S, a), {}
        if len(gom) >= 2:
            with st.container(border=True):
                bat = st.toggle("**Chia đều theo kênh TikTok** (mỗi ngày mỗi kênh đăng đúng số video bên dưới)",
                                value=bool(a.get("chia_kenh", True)), key=ck + "_plck")
                if bat:
                    cu = vq.chia_kenh(S, dict(a, chia_kenh=True))
                    for o, k_ in zip(st.columns(max(4, len(gom))), gom):
                        chia[k_] = int(o.number_input(f"{k_}: video/ngày", 1, 10, min(10, cu[k_]), key=f"{ck}_plck_{k_}"))
                    st.caption(f"Tổng **{sum(chia.values())} video/ngày**. Kênh nào hết video thì ngày đó để trống phần của kênh đó, "
                               "**không lấy video kênh khác bù vào**. Khi kênh đó có video mới, app tự xếp vào đúng ngày còn thiếu.")
                else:
                    st.caption("Đang tắt: app xếp cho đủ số video/ngày, một ngày có thể đăng nhiều video cùng 1 kênh TikTok.")
        a1, a2, a3, a4 = st.columns(4)
        sd = a1.date_input("Từ ngày", datetime.now().date(), key=ck + "_pld", format="DD/MM/YYYY")
        stt = a2.time_input("Ngày đầu: bắt đầu lúc", sch.round5(datetime.now() + timedelta(minutes=30)).time(),
                            key=ck + "_plt", step=300)
        if chia:
            per_day = sum(chia.values())
            a3.text_input("Số video/ngày", f"{per_day} (tính theo kênh ở trên)", disabled=True, key=f"{ck}_pln_{per_day}")
        else:
            per_day = a3.number_input("Số video/ngày", 1, 30, p["per_day"], key=ck + "_pln")
        gap = a4.number_input("Cách nhau ít nhất (phút)", 5, 1440, p["gap_min"], 5, key=ck + "_plg")
        b1, b2, b3, b4 = st.columns(4)
        w0 = b1.text_input("Mỗi ngày chỉ đăng từ (giờ)", p["start"], key=ck + "_plw0")
        w1 = b2.text_input("Mỗi ngày đăng đến (giờ)", p["end"], key=ck + "_plw1")
        gf = b3.checkbox("Ưu tiên giờ vàng", p["golden_first"], key=ck + "_plgf")
        gps = b4.number_input("Số video mỗi khung giờ vàng", 1, 5, p["golden_per_slot"], key=ck + "_plgp")
        scope = st.radio("Áp dụng cho", ["all", "sel"], horizontal=True, key=ck + "_plsc",
                         format_func={"all": "Tất cả video tài khoản này", "sel": f"Video đang chọn ({len(sel_ids)})"}.get)
        try:
            bad_w = (datetime.strptime(w0.strip(), "%H:%M") >= datetime.strptime(w1.strip(), "%H:%M")
                     and "giờ bắt đầu phải nhỏ hơn giờ kết thúc")
        except ValueError:
            bad_w = "giờ phải ghi dạng HH:MM, ví dụ 14:50"
        if bad_w:
            st.error(f"Khung 'Đăng từ - Đến' chưa đúng: {bad_w}.")
        else:
            st.caption(f"Ngày {sd:%d/%m} bắt đầu lúc **{stt:%H:%M}** · các ngày sau đăng từ **{w0.strip()}** đến **{w1.strip()}**.")
        if st.button("Xếp lịch", key=ck + "_plgo", disabled=bool(bad_w), type="primary"):
            np_ = dict(per_day=int(per_day), gap_min=int(gap), start=w0.strip(), end=w1.strip(), golden_first=bool(gf),
                       golden_per_slot=int(gps))
            if len(gom) >= 2:
                vq.set_acc(S, pf, name, chia_kenh=bool(chia), **({"kenh_ngay": chia} if chia else {}))
            vq.set_acc(S, pf, name, per_day=np_["per_day"], gap_min=np_["gap_min"], p_start=np_["start"], p_end=np_["end"],
                       golden_first=np_["golden_first"], golden_per_slot=np_["golden_per_slot"])
            target = jobs if scope == "all" else [j for j in jobs if j["id"] in sel_ids]
            n = _xep(S, a, target, datetime.combine(sd, stt), np_)
            st.session_state[ck + "_plmsg"] = f"Đã xếp {n} video."
            ngay = sd.strftime("%Y-%m-%d")
            if n and not any((db.get_job(j["id"]) or {}).get("scheduled_at", "").startswith(ngay) for j in target):
                st.session_state[ck + "_plmsg"] += (f" Ngày {sd:%d/%m} không xếp được vì đã đủ {int(per_day)} video/ngày, hoặc đã qua giờ cuối "
                                                    f"{w1.strip()}. Muốn đăng ngày này thì tăng «Số video/ngày» hoặc «Mỗi ngày đăng đến».")
            st.rerun()
        rows = {}
        for j in jobs:
            if j.get("scheduled_at"):
                d, t = j["scheduled_at"].split(" ")
                tk = vq.nguon_tt(S, a, j["video_path"]) if len(gom) >= 2 else ""
                rows.setdefault(d, []).append(t + (f" {tk}" if tk else ""))
        if rows:
            import pandas as pd
            st.dataframe(pd.DataFrame([{"Ngày": datetime.strptime(d, "%Y-%m-%d").strftime("%d/%m"), "Số video": len(v),
                                        "Giờ đăng": "  ·  ".join(sorted(v))} for d, v in sorted(rows.items())]),
                         hide_index=True, width="stretch")
    m_ = st.session_state.pop(ck + "_plmsg", None)
    if m_:
        st.success(m_)

    # ----- Thao tác hàng loạt -----
    def _sel_all(v=True):
        for j in jobs:
            st.session_state[_k("sel", j["id"])] = v

    def _redo(ids):
        for i in ids:
            db.update_job(i, status="vq_ai")
            _forget(i)
        _spawn(["--vq", f"ai:{pf}:{name}"])

    def _bo(ids, move_err=True):
        for i in ids:
            j = db.get_job(i)
            if j and move_err:
                vq.move(S, a, j["video_path"], FOLDER_ERR)
            db.delete_jobs([i])
            _forget(i)

    mk = ck + "_thmsg"
    with st.container(border=True, key=f"vqbulk_{ck}"):
        st.markdown(f"**Thao tác hàng loạt** · đang chọn **{len(sel_ids)}/{len(jobs)}** video")
        r1 = st.columns([1, 1, 1.5, 1.2, 1.1])
        r1[0].button("Chọn tất cả", key=ck + "_sa", on_click=_sel_all, width="stretch",
                     type="primary" if len(sel_ids) == len(jobs) else "secondary")
        r1[1].button("Bỏ chọn", key=ck + "_sn", on_click=_sel_all, kwargs={"v": False}, width="stretch", disabled=not sel_ids)
        r1[2].button("AI viết lại tiêu đề & mô tả", key=ck + "_redo", disabled=not sel_ids, width="stretch",
                     on_click=_redo, args=(sel_ids,), help="Giữ nguyên ảnh bìa và giờ đăng")
        if r1[3].button("AI gắn lại hashtag", key=ck + "_retag", disabled=not sel_ids, width="stretch",
                        help="Chỉ đổi hashtag theo đúng nội dung video. Tiêu đề, mô tả, giờ đăng giữ nguyên."):
            with st.spinner(f"AI đang chọn hashtag cho {len(sel_ids)} video..."):
                n_, loi_ = vq.gan_lai_tag(S, sel_ids)
            for i in sel_ids:
                _forget(i)
            st.session_state[mk] = f"Đã gắn lại hashtag cho {n_} video." + (f" Lỗi: {loi_}" if loi_ else "")
            st.rerun()
        with r1[4].popover("Bỏ video", disabled=not sel_ids, width="stretch"):
            st.write(f"Bỏ **{len(sel_ids)}** video đang chọn?")
            st.button("Chuyển vào VIDEO LỖI", key=ck + "_delx", type="primary", on_click=_bo, args=(sel_ids,))
            st.button("Chỉ bỏ khỏi danh sách (để lại thư mục)", key=ck + "_del", on_click=_bo, args=(sel_ids, False))
        st.markdown('<div class="sx-grp" style="--c:#f59e0b">Ảnh bìa</div>', unsafe_allow_html=True)
        rcv = st.columns([2.2, 1.2, 1.2, 1.4])
        bth = rcv[0].selectbox("Ảnh bìa có sẵn (theme)", themes or [""], key=ck + "_bth", label_visibility="collapsed",
                               format_func=lambda x: Path(x).name if x else "(chưa có ảnh theme, tải lên ở Thư viện)")
        rcv[1].button("Áp dụng ảnh bìa", key=ck + "_btha", disabled=not (sel_ids and themes and bth), width="stretch",
                      type="primary", on_click=lambda ids=sel_ids, v=bth: _use_theme(ids, v, mk))
        rcv[2].button("Trả về bìa AI chọn", key=ck + "_baic", disabled=not sel_ids, width="stretch",
                      on_click=_ai_cover, args=(sel_ids, mk))
        with rcv[3].popover("Thư viện ảnh bìa", width="stretch"):
            nk = ck + "_thn"
            wk = f"{ck}_thup_{st.session_state.get(nk, 0)}"
            st.file_uploader("Thêm ảnh theme (jpg, png, webp)", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True,
                             key=wk, on_change=_upload, args=(S, wk, nk, [], mk))
            if root:
                st.caption(f"Dùng chung thư viện ảnh bìa với TikTok: **{cov.cover_dir(root)}**")
        if pf == "shopee":
            st.markdown('<div class="sx-grp" style="--c:#ee4d2d">Cho người khác dùng lại nội dung</div>', unsafe_allow_html=True)
            rdl = st.columns(2)
            rdl[0].button("Cho phép (video đang chọn)", key=ck + "_dl1", disabled=not sel_ids, width="stretch", on_click=_dl_nhieu, args=(sel_ids, True, mk))
            rdl[1].button("Không cho (video đang chọn)", key=ck + "_dl0", disabled=not sel_ids, width="stretch", on_click=_dl_nhieu, args=(sel_ids, False, mk))
        m2 = st.session_state.pop(mk, None)
        if m2:
            st.info(m2)

    # ----- Từng video -----
    pages = max(1, (len(jobs) + PER_PAGE - 1) // PER_PAGE)
    pg = st.selectbox("Trang", range(1, pages + 1), key=ck + "_pg") if pages > 1 else 1
    for j in jobs[(pg - 1) * PER_PAGE: pg * PER_PAGE]:
        _card_duyet(S, pf, a, j, themes)

    # ----- Xác nhận -----
    def _confirm(ids):
        vq.xep_gio(S, vq.acc(S, pf, name))  # video chưa có giờ -> xếp giờ trước
        n = 0
        for i in ids:
            if vq.xac_nhan(i):
                n += 1
            _forget(i)
            st.session_state.pop(_k("sel", i), None)
        st.session_state[ck + "_ok"] = n

    cc = st.columns(2)
    cc[0].button(f"Xác nhận đăng {len(sel_ids)} video đã chọn", key=ck + "_cfs", disabled=not sel_ids,
                 on_click=_confirm, args=(sel_ids,))
    cc[1].button(f"Xác nhận đăng TẤT CẢ {len(jobs)} video «{name}»", key=ck + "_cfa", type="primary",
                 on_click=_confirm, args=([j["id"] for j in jobs],))
    if st.session_state.get(ck + "_ok"):
        st.success(f"Đã xác nhận {st.session_state.pop(ck + '_ok')} video → tới giờ bộ đăng tự đăng. Theo dõi ở tab Hàng chờ.")


def _card_duyet(S, pf, a, j, themes):
    from .video_utils import make_preview
    from . import analyze as ana
    from . import covers as cov
    jid = j["id"]
    _init(j)
    with st.container(border=True, key=f"vqcard_{jid}"):
        c0, c1, c2, c3 = st.columns([0.3, 1.25, 2.3, 2.6])
        c0.checkbox("chọn", key=_k("sel", jid), label_visibility="collapsed")
        with c1:
            th = _thumb(j)
            if th:
                st.image(th, width=170)
                if j.get("cover_path") and cov.theme_name(j["cover_path"]):
                    st.caption("Bìa theme: " + cov.theme_name(j["cover_path"]))
            mk = f"vqthmsg_{jid}"
            m_ = st.session_state.pop(mk, None)
            if m_:
                st.info(m_)
            with st.popover("Đổi ảnh bìa"):
                _ai = ana.ai_cover(j)
                if _ai and j.get("cover_path") != _ai:
                    st.button("Trả về ảnh bìa AI chọn", key=f"vqaic_{jid}", type="primary", on_click=_ai_cover, args=([jid], mk))
                st.caption("Chọn khung hình đẹp nhất làm ảnh bìa")
                fr = j.get("frames") or []
                for r0 in range(0, len(fr), 5):
                    cc = st.columns(5)
                    for i in range(r0, min(r0 + 5, len(fr))):
                        with cc[i - r0]:
                            if Path(fr[i].get("thumb", "")).exists():
                                st.image(fr[i]["thumb"], width=90)
                            st.button("Chọn", key=f"vqcv_{jid}_{i}", on_click=_set_frame, args=(jid, i))
                st.markdown("**Hoặc dùng ảnh bìa có sẵn (theme)**")
                if themes:
                    tc = st.columns([2, 1])
                    tsel = tc[0].selectbox("Ảnh theme", themes, key=f"vqth_{jid}", format_func=lambda x: Path(x).name,
                                           label_visibility="collapsed")
                    tc[0].button("Dùng ảnh này", key=f"vqthb_{jid}", on_click=_use_theme, args=([jid], tsel, mk))
                    try:
                        tc[1].image(cov.thumb(tsel), width=80)
                    except Exception:
                        pass
                nk = f"vqthn_{jid}"
                wk = f"vqthup_{jid}_{st.session_state.get(nk, 0)}"
                st.file_uploader("Tải ảnh lên, dùng luôn cho video này", type=["jpg", "jpeg", "png", "webp"],
                                 key=wk, on_change=_upload, args=(S, wk, nk, [jid], mk))
            tm = vq.thu_muc_nguon(S, j["video_path"])
            st.caption(Path(j["video_path"]).name + (f" · 🎵 {tm.split('/', 1)[1]}" if tm.upper().startswith("TIKTOK/") else ""))
            with st.popover("Xem video"):
                if st.session_state.get(_k("play", jid)):
                    try:
                        prv = ana.WORK_DIR / str(jid) / "xem_thu.mp4"
                        prv.parent.mkdir(parents=True, exist_ok=True)
                        st.video(make_preview(j["video_path"], str(prv)))
                    except Exception as e:
                        st.error(str(e))
                else:
                    st.button("Phát", key=f"vqpl_{jid}", on_click=lambda i=jid: st.session_state.__setitem__(_k("play", i), True))
            with st.popover("Bỏ video"):
                st.write("Bỏ video này khỏi danh sách duyệt? (file giữ nguyên, tool nhớ để không hiện lại)" if vq.la_ngoai(a) or not vq._duoc_chuyen(S, a, j["video_path"])
                         else "Chuyển video này vào thư mục **VIDEO LỖI** và bỏ khỏi danh sách duyệt?")
                if st.button("Xác nhận chuyển", key=f"vqdx_{jid}", type="primary"):
                    vq.move(S, a, j["video_path"], FOLDER_ERR)
                    db.delete_jobs([jid])
                    _forget(jid)
                    st.rerun()
        with c2:
            if j.get("ai_note"):
                st.caption(j["ai_note"])
            st.text_input("Tiêu đề" if pf == "youtube" else "Tiêu đề / dòng đầu", key=_k("ti", jid), max_chars=100,
                          on_change=_save, args=(jid, "cart_name", "ti"))
            if pf == "youtube":
                st.text_input("Hashtag (nằm ngay sau tiêu đề, cách nhau dấu phẩy)", key=_k("ha", jid), on_change=_save, args=(jid, "hashtags", "ha"))
                _td, _du = vq.tieu_de_yt(j)
                st.caption(f"Hiện trên YouTube ({len(_td)}/100): **{_td.replace('#', chr(92) + '#')}**"
                           + (" · không đủ chỗ nên để trong mô tả: " + ", ".join(_du) if _du else ""))
                if st.button("✨ AI viết tiêu đề khác", key=f"vqtd_{jid}", help="Chỉ đổi tiêu đề. Mô tả, hashtag, ảnh bìa và giờ đăng giữ nguyên."):
                    try:
                        with st.spinner("AI đang nghĩ tiêu đề…"):
                            vq.viet_tieu_de(S, j)
                        _forget(jid)
                        st.rerun()
                    except vq.VqError as e:
                        st.error(str(e))
                _o_ds_phat_video(S, a, j)
            if pf == "shopee":
                st.toggle("Cho phép người khác dùng lại nội dung", key=_k("dl", jid), on_change=_save_dl, args=(jid,),
                          help="Giống nút «Cho phép dùng lại nội dung của tôi» trên Shopee. Bật: người khác được lấy video này làm lại. Tắt: không cho.")
            if j.get("result"):
                st.caption("Lần soạn gần nhất: " + str(j["result"])[:200])
            if st.button("📝 Soạn sẵn", key=f"vqso_{jid}",
                         help="Mở Chrome, tải video, điền nội dung rồi chờ bác tự bấm Đăng (để thử trước)"):
                _spawn(["--vq", f"soan:{jid}"])
                st.toast("Đang mở Chrome soạn sẵn…")
        with c3:
            st.text_area("Mô tả", key=_k("ca", jid), height=105, on_change=_save, args=(jid, "caption", "ca"))
            if pf != "youtube":  # YouTube: ô hashtag nằm dưới tiêu đề
                st.text_input("Hashtag (cách nhau dấu phẩy)", key=_k("ha", jid), on_change=_save, args=(jid, "hashtags", "ha"))
            cc = st.columns([1.35, 0.9])
            cc[0].date_input("Ngày đăng", key=_k("d", jid), format="DD/MM/YYYY", on_change=_save_time, args=(jid,))
            cc[1].time_input("Giờ", key=_k("t", jid), step=300, on_change=_save_time, args=(jid,))
            if j.get("scheduled_at"):
                t = _when(j)
                if t:
                    st.markdown(f"{WD[t.weekday()]} {t:%d/%m %H:%M}" + _gold(S, j["scheduled_at"]), unsafe_allow_html=True)
            else:
                st.caption("Chưa có giờ: bấm Xếp lịch, hoặc bấm Xác nhận tool tự xếp giờ.")


def _o_ds_phat_video(S, a, j):
    """Chọn danh sách phát cho 1 video YouTube + báo video ngang (video thường, có ảnh thu nhỏ)."""
    la_ngang, la_video_dai = vq._vu().la_ngang, vq._vu().la_video_dai
    jid = j["id"]
    cur = st.session_state.get(_k("pl", jid)) or []
    opts = list(dict.fromkeys(vq.ds_phat(a) + cur))
    if opts:
        st.multiselect("Danh sách phát", opts, key=_k("pl", jid), on_change=_save_pl, args=(jid,),
                       placeholder="Không thêm vào danh sách phát nào")
    else:
        st.caption("📃 Chưa có danh sách phát: thêm ở tab Tài khoản & cài đặt.")
    try:
        if la_video_dai(j["video_path"]):
            img = vq.anh_thu_nho(S, j)
            st.caption(("🖥 Video ngang" if la_ngang(j["video_path"]) else "🎞 Video dài hơn 3 phút")
                       + " → đăng video thường (không phải Shorts). Ảnh thu nhỏ: "
                       + (f"**{Path(img).name}**" if img else "chưa có, bỏ ảnh trùng tên video vào thư mục **ẢNH**"))
    except Exception:
        pass


# ---------------- tab 3: Hàng chờ ----------------
def _card_q(j):
    s_ = j["status"]
    lab, col = BADGE.get(s_, (s_, "#64748b"))
    t = _when(j)
    with st.container(border=True):
        th = _thumb(j)
        if th:
            st.image(th, width="stretch")
        ti = (j.get("cart_name") or "").strip()
        cap = (j.get("caption") or "").strip()
        st.markdown(f'<span class="qx-b" style="background:{col}">{lab}</span>'
                    + (f'<div class="qx-t">{t:%H:%M} <span class="qx-d">{t:%d/%m}</span></div>' if t else '<div class="qx-t">--:--</div>'),
                    unsafe_allow_html=True)
        st.markdown(f'<div class="qx-m">{ad.chip(j["platform"], j["channel"])}{html.escape(j["channel"])}</div>'
                    f'<div class="qx-f" title="{html.escape(Path(j["video_path"]).name)}">{html.escape(Path(j["video_path"]).name)}</div>'
                    f'<div class="qx-c">{html.escape(ti or cap) or "<i>(chưa có nội dung)</i>"}</div>'
                    + (f'<div class="qx-r">{html.escape(str(j.get("result") or "")[:130])}</div>'
                       if s_ in ("vq_loi", "vq_lo") and j.get("result") else ""),
                    unsafe_allow_html=True)
        a, b = st.columns([1, 1])
        a.checkbox("Chọn", key=f"vqq_{j['id']}")
        with b.popover("⋯", width="stretch", help="Xem đủ tiêu đề, mô tả, kết quả"):
            st.markdown(f"**#{j['id']} · {Path(j['video_path']).name}**")
            if ti:
                st.markdown(f"**{ti}**")
            st.write(cap or "(chưa có mô tả)")
            if j.get("hashtags"):
                st.caption(" ".join("#" + x.strip().lstrip("#") for x in str(j["hashtags"]).split(",") if x.strip()))
            if j.get("result"):
                st.info(str(j["result"]))


def _tab_hang_cho(S, pf, accs):
    now = datetime.now()
    jobs = [j for a in accs for j in vq.jobs(pf, a["name"]) if j["status"] in ("vq_cho", "vq_dang", "vq_hen", "vq_xong", "vq_loi", "vq_lo")]
    names = [a["name"] for a in accs]
    opts = ["Tất cả"] + names
    cnt = {o: (len(jobs) if o == "Tất cả" else sum(1 for j in jobs if j["channel"] == o)) for o in opts}
    top = st.columns([5, 1])
    pick = top[0].pills("Tài khoản", opts, default="Tất cả", key=f"vqq_ch_{pf}", format_func=lambda o: f"{o} ({cnt[o]})") or "Tất cả"
    if top[1].button("Làm mới", key=f"vqq_ref_{pf}"):
        st.rerun()
    js = jobs if pick == "Tất cả" else [j for j in jobs if j["channel"] == pick]
    gc = {g: sum(1 for j in js if j["status"] in GROUPS[g][1]) for g in GROUPS}
    f1, f2 = st.columns([2.6, 2.4])
    grp = f1.segmented_control("Xem", list(GROUPS), default="sap", key=f"vqq_grp_{pf}",
                               format_func=lambda g: f"{GROUPS[g][0]} ({gc[g]})") or "sap"
    q = f2.text_input("Tìm theo tiêu đề / mô tả / tên file", key=f"vqq_q_{pf}")
    js = [j for j in js if j["status"] in GROUPS[grp][1]]
    if q.strip():
        qq = q.strip().lower()
        js = [j for j in js if qq in ((j.get("cart_name") or "") + (j.get("caption") or "")).lower() or qq in Path(j["video_path"]).name.lower()]
    js.sort(key=lambda j: j.get("scheduled_at") or "9999", reverse=grp == "da")
    sel = [j["id"] for j in js if st.session_state.get(f"vqq_{j['id']}")]
    c = st.columns([1, 0.9, 1, 1, 1.1, 1, 2])
    if c[0].button("Chọn tất cả", key=f"vqq_all_{pf}", disabled=not js):
        for j in js:
            st.session_state[f"vqq_{j['id']}"] = True
        st.rerun()
    if c[1].button("Bỏ chọn", key=f"vqq_none_{pf}", disabled=not sel):
        for j in js:
            st.session_state[f"vqq_{j['id']}"] = False
        st.rerun()
    if c[2].button("Đăng ngay", key=f"vqq_now_{pf}", disabled=not sel, help="Bộ đăng đăng các video này ở vòng kế tiếp"):
        for i in sel:
            if db.get_job(i)["status"] in ("vq_cho", "vq_loi", "vq_lo"):
                db.update_job(i, status="vq_cho", result="", scheduled_at=now.strftime(FMT))
        st.rerun()
    if c[3].button("Về Duyệt", key=f"vqq_back_{pf}", disabled=not sel):
        for i in sel:
            if db.get_job(i)["status"] in ("vq_cho", "vq_loi", "vq_lo"):
                db.update_job(i, status="vq_nhap")
        st.rerun()
    if c[4].button("Đăng lại", key=f"vqq_retry_{pf}", disabled=not sel):
        for i in sel:
            j = db.get_job(i)
            if j["status"] in ("vq_loi", "vq_lo"):
                if (j.get("scheduled_at") or "") > (now + timedelta(minutes=30)).strftime(FMT):  # giờ cũ chưa tới: giữ nguyên lịch
                    db.update_job(i, status="vq_cho", result="", attempts=0)
                    continue
                t = vq.xep_khung(S, vq.acc(S, pf, j["channel"]), [j])
                db.update_job(i, status="vq_cho", result="", attempts=0, scheduled_at=(t[0][1] if t else now).strftime(FMT))
        st.rerun()
    if c[5].button("Xoá", key=f"vqq_del_{pf}", disabled=not sel, help="Bỏ khỏi hàng chờ (file video giữ nguyên)"):
        db.delete_jobs([i for i in sel if db.get_job(i)["status"] != "vq_dang"])
        st.rerun()
    c[6].caption(f"**{len(js)} video** · chọn {len(sel)}")
    if not js:
        st.info("Không có video nào ở mục này.")
        return
    today = now.date()
    by_day = {}
    for j in js[:120]:
        t = _when(j)
        by_day.setdefault(t.date() if t else None, []).append(j)
    for d, items in by_day.items():
        if d:
            rel = {0: "hôm nay", 1: "ngày mai", -1: "hôm qua"}.get((d - today).days, "")
            st.markdown(f'<div class="qx-day">{WD[d.weekday()]} · {d:%d/%m}<i>{rel + " · " if rel else ""}{len(items)} video</i></div>',
                        unsafe_allow_html=True)
        else:
            st.markdown('<div class="qx-day">Chưa có giờ</div>', unsafe_allow_html=True)
        with st.container(key=f"qgrid_vq_{pf}_{d or 'x'}"):
            for r0 in range(0, len(items), 8):
                cols = st.columns(8)
                for c_, j in zip(cols, items[r0:r0 + 8]):
                    with c_:
                        _card_q(j)
    ten = vq.PF[pf]["ten"]
    st.caption(f"{ten} làm như TikTok: video đã xác nhận được bộ đăng tải lên {ten} sớm và **hẹn giờ ngay trên {ten}** "
               f"(nhãn «Đã hẹn giờ trên kênh»): tới giờ {ten} tự đăng, không cần mở máy. Video hẹn xa hơn 7 ngày thì để gần tới ngày mới tải lên. "
               "Video sắp tới giờ (dưới 20 phút) thì bộ đăng đăng thẳng; lỡ giờ quá 3 tiếng thì không đăng muộn, bác chọn Đăng ngay hoặc Đăng lại.")


# ---------------- tab 4: Tài khoản & cài đặt ----------------
def _them(S, pf):
    ten = vq.PF[pf]["ten"]
    n = st.text_input("Tên tài khoản (tự đặt)", key=f"vq_{pf}_new_n", placeholder="Làm Vườn Dễ Ẹt" if pf == "youtube" else "Sơn Phân Thuốc")
    u = st.text_input("Đường dẫn trang đăng video", key=f"vq_{pf}_new_u", value=vq.DEFAULT_URL[pf] if pf == "shopee" else "",
                      placeholder="https://studio.youtube.com/channel/UC..." if pf == "youtube" else "")
    if st.button(f"Thêm tài khoản {ten}", key=f"vq_{pf}_new_b", type="primary"):
        m = vq.add_acc(S, pf, n, u)
        if m:
            st.warning(m)
        else:
            st.rerun()


def _tab_tai_khoan(S, pf, accs):
    ten = vq.PF[pf]["ten"]
    h = st.columns([4, 1.4])
    h[0].header("Tài khoản")
    with h[1].popover(f"➕ Thêm tài khoản {ten}", width="stretch"):
        _them(S, pf)
    accs = sorted(accs, key=lambda a: not a.get("logged_in"))  # tài khoản đã đăng nhập lên trên
    for a in accs:
        name, k = a["name"], _ak(pf, a["name"])
        with st.container(border=True):
            r = st.columns([3, 1.2, 1.2])
            r[0].markdown(ad.chip(pf, name) + f"**{name}**  \n" + (f"🟢 Đã đăng nhập ({a.get('login_at', '')})" if a.get("logged_in")
                                               else "🟠 Chưa đăng nhập"), unsafe_allow_html=True)
            if r[1].button("🔑 Đăng nhập" if not a.get("logged_in") else "🔑 Đăng nhập lại", key=k + "_login", width="stretch"):
                from . import tiktok
                if tiktok.is_busy(vq.key(pf, name)):
                    st.warning(f"Chrome của «{name}» đang được tool dùng (có thể là lần đăng nhập trước vẫn đang chờ bác bấm nút vàng). "
                               "Bác tìm cửa sổ Chrome đó trên thanh tác vụ (taskbar). Không thấy thì đợi khoảng 1 phút rồi bấm lại.")
                else:
                    _spawn(["--vq", f"login:{pf}:{name}"])
                    st.toast("Đang mở Chrome, bác đăng nhập xong bấm nút vàng trong cửa sổ đó.")
            with r[2].popover("🗑 Xóa", width="stretch"):
                st.write(f"Xóa «{name}» khỏi tool? (Video và hàng chờ vẫn giữ.)")
                if st.button("Xóa tài khoản", key=k + "_del", type="primary"):
                    vq.remove_acc(S, pf, name)
                    st.rerun()
    if not accs:
        return
    st.header("Cài đặt")
    st.caption("Nguồn video, thư mục, đường dẫn trang đăng và hashtag. Giờ đăng và số video mỗi ngày chỉnh ở tab «Duyệt & xác nhận».")
    a = accs[0]
    if len(accs) > 1:
        ten_tk = st.pills("Cài đặt cho tài khoản", [x["name"] for x in accs], default=accs[0]["name"], key=f"vq_cd_{pf}") or accs[0]["name"]
        a = next(x for x in accs if x["name"] == ten_tk)
    with st.container(border=True):
        _settings(S, pf, a)


def _o_hashtag(pf, cur, k):
    """Ô «Hashtag luôn gắn» (không bắt buộc). Trả về chuỗi đã lọc (bỏ thẻ của nền tảng khác)."""
    from . import caption as cap
    pf = vq.nen_tang(pf)
    if k + "_tag" not in st.session_state:
        st.session_state[k + "_tag"] = ", ".join(cap.tag_luon_gan(cur))
    v = st.text_input("Hashtag luôn gắn thêm (không bắt buộc, cách nhau dấu phẩy)", key=k + "_tag", placeholder="để trống: AI tự chọn theo từng video",
                      help="Thẻ nông nghiệp (lamvuon, nongnghiep...) đặt ở đây chỉ gắn khi video đúng là về nông nghiệp.")
    st.caption(f"💡 AI xem tên file, tiêu đề và hình để chọn hashtag đúng nội dung + thể loại (vd #cangu #hoathinh #giaitri). "
               f"{_TEN_NT.get(pf, pf)} tự thêm: " + " ".join("#" + t for t in cap.TAG_NEN.get(pf, [])) + ".")
    bo = [t for t in cap.parse_tags(v) if t not in cap.loc_tag(v, pf)]
    if bo:
        st.warning("Tool sẽ bỏ hashtag của nền tảng khác: " + ", ".join("#" + t for t in bo))
    return ", ".join(cap.loc_tag(v, pf))


_TEN_NT = {"youtube": "YouTube Shorts", "shopee": "Shopee Video", "facebook": "Facebook Reels"}


def _settings(S, pf, a):
    name, k = a["name"], _ak(pf, a["name"])
    _nguon_video(S, pf, a)
    nguon, kenh, gd = a.get("nguon") or "rieng", a.get("kenh", ""), a.get("giai_doan") or [FOLDER_DONE]
    kenhs = [c["name"] for c in S.get("channels", []) if c.get("enabled", True)]
    if kenhs:
        with st.container(border=True):
            st.markdown("🎵 **Gom nhiều kênh TikTok** (không bắt buộc)")
            _gom_kenh(S, pf, a, k)
    if kenhs and nguon == "chung":  # cách cũ (chép file), chỉ còn hiện cho máy đang dùng
        with st.expander("Tự chép video từ 1 kênh TikTok vào CHƯA UP (không bắt buộc)", expanded=nguon == "chung"):
            bat = st.toggle("Bật", value=nguon == "chung", key=k + "_chg")
            kenh = st.selectbox("Lấy video của kênh TikTok", kenhs, index=kenhs.index(kenh) if kenh in kenhs else 0, key=k + "_kenh")
            gd = st.multiselect("Lấy video ở thư mục nào của kênh đó?", [FOLDER_DONE, FOLDER_TODO],
                                default=[g for g in gd if g in (FOLDER_DONE, FOLDER_TODO)] or [FOLDER_DONE], key=k + "_gd")
            st.caption("Đổi xong bấm «Lưu cài đặt» ở dưới.")
            nguon = "chung" if bat else "rieng"
    chung = vq._chung_thu_muc(S, a)
    if chung:
        st.caption("📂 Thư mục này dùng chung với: " + ", ".join(f"{vq.PF[o['pf']]['ten']} «{o['name']}»" for o in chung)
                   + ". Đăng xong video vẫn để nguyên chỗ cũ để bên kia còn đăng; mỗi bên tự nhớ video nào đã đăng.")
    if pf in ("fbpage", "fbnick"):
        url = a.get("url", "")
        st.caption(f"🔑 Đăng bằng Chrome của nick **{a.get('nick', '?')}**"
                   + (f" · mã Trang trong Business Suite: `{a.get('asset') or 'chưa có'}`" if pf == "fbpage" else ""))
    else:
        url = st.text_input("Đường dẫn trang đăng video", value=a.get("url", ""), key=k + "_url",
                            help="YouTube: đường dẫn kênh trong YouTube Studio. Shopee: trang đăng video của Shopee.")
    tags = _o_hashtag(pf, a.get("hashtags"), k)
    if st.button("💾 Lưu cài đặt", key=k + "_save", type="primary"):
        vq.set_acc(S, pf, name, nguon=nguon, kenh=kenh, giai_doan=gd,
                   url=url.strip() or vq.DEFAULT_URL[pf], hashtags=tags)
        st.success("Đã lưu.")
        st.rerun()
    if pf == "shopee":
        st.caption("🛒 Gắn giỏ hàng: chưa dùng (Shopee chưa mở giỏ cho tiếp thị liên kết).")
    if pf == "youtube":
        _ds_phat_settings(S, a, k)


def _pl_luu_thu_muc(S, a, pl, wk):
    m = dict(a.get("pl_thu_muc") or {})
    m[pl] = list(st.session_state.get(wk) or [])
    vq.set_acc(S, "youtube", a["name"], pl_thu_muc=m)


def _pl_them(S, a, ten):
    ten = " ".join((ten or "").split())
    pls = vq.ds_phat(a)
    if ten and ten.lower() not in [x.lower() for x in pls]:
        vq.set_acc(S, "youtube", a["name"], playlists=pls + [ten])
        return True
    return False


def _pl_bo(S, a, pl):
    m = dict(a.get("pl_thu_muc") or {})
    m.pop(pl, None)
    vq.set_acc(S, "youtube", a["name"], playlists=[x for x in vq.ds_phat(a) if x != pl], pl_thu_muc=m)


def _ds_phat_settings(S, a, k):
    """Danh sách phát của kênh YouTube: thêm / bỏ, và thư mục nào thì video tự vào danh sách nào."""
    st.divider()
    st.markdown("#### 📃 Danh sách phát")
    st.caption("Video ở thư mục nguồn bác chọn sẽ tự được gắn vào danh sách phát đó; lúc duyệt vẫn đổi được từng video. "
               "Tên phải giống trên YouTube. Bỏ ở đây chỉ bỏ khỏi app, không xoá trên YouTube.")
    m = a.get("pl_thu_muc") or {}
    tm = vq.thu_muc_chon(S)
    for i, pl in enumerate(vq.ds_phat(a)):
        c = st.columns([1.6, 3.4, 0.5], vertical_alignment="center")
        c[0].markdown(f"▶️ **{html.escape(pl)}**")
        cur = list(m.get(pl, []))
        wk = f"{k}_plm_{i}_{pl}"
        if wk not in st.session_state:
            st.session_state[wk] = cur
        c[1].multiselect("Thư mục tự vào danh sách này", list(dict.fromkeys(tm + cur)), key=wk, label_visibility="collapsed",
                         placeholder="Chọn thư mục nguồn tự vào danh sách này", on_change=_pl_luu_thu_muc, args=(S, a, pl, wk))
        if c[2].button("🗑", key=f"{k}_pld_{i}", help="Bỏ danh sách phát này khỏi app (không xoá trên YouTube)"):
            _pl_bo(S, a, pl)
            st.session_state.pop(wk, None)
            st.rerun()
    c = st.columns([3, 1, 1.5], vertical_alignment="bottom")
    nk = f"{k}_pln_{st.session_state.get(k + '_plnv', 0)}"
    ten = c[0].text_input("Thêm danh sách phát", key=nk, placeholder="Tên đúng như trên YouTube")
    if c[1].button("➕ Thêm", key=f"{k}_pla", width="stretch") and ten.strip():
        if not _pl_them(S, a, ten):
            st.warning("Đã có danh sách phát này.")
        st.session_state[k + "_plnv"] = st.session_state.get(k + "_plnv", 0) + 1
        st.rerun()
    if c[2].button("🔄 Lấy từ YouTube", key=f"{k}_plg", width="stretch",
                   help="Đọc tên các danh sách phát công khai trên trang kênh và thêm cái còn thiếu"):
        try:
            names = vq.lay_ds_phat_youtube(a) or list(a.get("pl_youtube") or [])
            moi = [n for n in names if _pl_them(S, vq.acc(S, "youtube", a["name"]) or a, n)]
            st.session_state[k + "_plmsg"] = (f"Đã thêm {len(moi)} danh sách phát: " + ", ".join(moi)) if moi else \
                ("Không có danh sách phát mới." if names else "Không đọc được danh sách phát công khai nào của kênh.")
        except Exception as e:
            st.session_state[k + "_plmsg"] = f"Không đọc được: {e}"
        st.rerun()
    msg = st.session_state.pop(k + "_plmsg", None)
    if msg:
        st.info(msg)
    an = [x for x in (a.get("pl_youtube") or []) if x.lower() not in [y.lower() for y in vq.ds_phat(a)]]
    if an:
        st.caption("Trên YouTube còn danh sách phát chưa thêm vào app: " + ", ".join(an))
