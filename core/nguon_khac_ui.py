"""Giao diện «Nguồn khác» cho TikTok và Trang Facebook đăng qua API (giống Shopee / YouTube)."""
from pathlib import Path

import streamlit as st

from . import nguon_khac as nk
from .config import FOLDER_DONE, FOLDER_ERR, FOLDER_TODO, slug


def _k(loai, ten):
    return f"nk_{loai}_{slug(ten)}"


def _dat(loai, ten, goc, f):
    k = _k(loai, ten)
    if nk.dat(loai, ten, f, goc):
        d, _ = nk.lay(loai, ten)
        st.session_state[k + "_tn"] = str(d or "")
        st.session_state.pop(k + "_tu", None)
        st.toast(f"«{ten}»: lấy video từ nguồn khác {d}" if d else f"«{ten}»: đó là thư mục CHƯA UP của kênh, tool lấy video ở đó như bình thường")


def _bo(loai, ten):
    k = _k(loai, ten)
    nk.bo(loai, ten)
    st.session_state[k + "_tn"] = ""
    st.session_state.pop(k + "_tu", None)
    st.toast(f"«{ten}»: đã xoá nguồn khác. Lần duyệt sau lấy video trong CHƯA UP.")


def _dan(loai, ten, goc):
    f = st.session_state.get(_k(loai, ten) + "_tn", "").strip().strip('"')
    if not f:
        _bo(loai, ten)
    elif Path(f).is_dir():
        _dat(loai, ten, goc, f)


def _chon(loai, ten, goc):
    from .vq_ui import _hop_chon_thu_muc
    d, _ = nk.lay(loai, ten)
    _dat(loai, ten, goc, _hop_chon_thu_muc(str(d or goc), f"Chọn nguồn video khác cho «{ten}»"))


def _luu_tu(loai, ten):
    nk.dat_tu(loai, ten, st.session_state.get(_k(loai, ten) + "_tu"))


def _loi():
    loi = st.session_state.pop("_loi_chon_tm", None)
    if loi:
        st.warning(f"Không mở được cửa sổ chọn thư mục ({loi}). Bác dán đường dẫn vào ô «Nguồn khác» trong phần cài đặt.")


def nut(cot, loai, ten, goc):
    """Nút đặt / xoá nhanh nguồn khác ở bước chọn video."""
    k = _k(loai, ten)
    if nk.lay(loai, ten)[0]:
        cot.button("Xoá nguồn khác", key=k + "_n", on_click=_bo, args=(loai, ten),
                   help="Quay về lấy video trong CHƯA UP. Chỉ xoá đường dẫn, không xoá video; video đã lên lịch để nguyên.")
    else:
        cot.button("Nguồn khác", key=k + "_n", on_click=_chon, args=(loai, ten, goc),
                   help="Lấy video từ 1 thư mục khác trên máy: giữ nguyên file, tool tự nhớ đã đăng tới đâu.")
    _loi()


def khung(loai, ten, goc, mo, dem_moi):
    """Cài đặt nơi lấy video: thư mục gốc cố định + Nguồn khác. mo(path): mở thư mục; dem_moi(): video chưa duyệt của nguồn khác."""
    k, goc = _k(loai, ten), Path(goc)
    d0, tu0 = nk.lay(loai, ten)
    with st.container(border=True):
        c = st.columns([4, 1.3], vertical_alignment="center")
        c[0].markdown("📁 **Thư mục gốc** (cố định, app tạo sẵn) · " + ("⚪ đang nghỉ vì có nguồn khác" if d0 else "🟢 đang dùng"))
        if c[1].button("Mở thư mục", key=k + "_mo", width="stretch"):
            mo(str(goc / FOLDER_TODO))
        st.caption(f"📥 Bỏ video chờ đăng vào: **{goc / FOLDER_TODO}**  \n📤 Đăng xong tự chuyển sang: {goc / FOLDER_DONE}  \n"
                   f"⚠️ Video lỗi không đăng được: {goc / FOLDER_ERR}")
    with st.container(border=True):
        st.markdown("🔗 **Nguồn khác** (không bắt buộc) · " + ("🟢 đang dùng" if d0 else "⚪ chưa đặt"))
        if k + "_tn" not in st.session_state:
            st.session_state[k + "_tn"] = str(d0 or "")
        c = st.columns([4, 1.3, 1.1], vertical_alignment="bottom")
        tn = c[0].text_input("Thư mục chứa video cần đăng", key=k + "_tn", placeholder=r"ví dụ E:\DONE\ĐÃ UP", on_change=_dan,
                             args=(loai, ten, goc), help="Bấm «Chọn thư mục» hoặc dán đường dẫn rồi Enter. Lưu luôn.").strip().strip('"')
        c[1].button("Chọn thư mục", icon=":material/folder_open:", key=k + "_ch", on_click=_chon, args=(loai, ten, goc), width="stretch",
                    help="Không thấy cửa sổ thì nhìn dưới thanh tác vụ.")
        c[2].button("Xoá", icon=":material/link_off:", key=k + "_bo", on_click=_bo, args=(loai, ten), width="stretch", disabled=not (d0 or tn),
                    help="Chỉ xoá đường dẫn, không xoá video. Video đã đăng, đã lên lịch để nguyên.")
        _loi()
        if tn and not Path(tn).is_dir():
            st.warning("Không thấy thư mục này. Bác kiểm tra lại đường dẫn (ổ đĩa có đang cắm không).")
        elif d0:
            names = [p.name for p in nk.ds(d0)]
            if names:
                if st.session_state.get(k + "_tu") not in names:
                    st.session_state[k + "_tu"] = tu0 if tu0 in names else names[0]
                st.selectbox("Bắt đầu từ video", names, key=k + "_tu", on_change=_luu_tu, args=(loai, ten),
                             format_func=lambda x: f"{names.index(x) + 1}. {x}", help="Video đứng trước video này sẽ bỏ qua (ví dụ bác đã đăng tay rồi).")
                con = dem_moi()
                st.caption(f"{len(names)} video trong thư mục · **còn {len(con)} video** chưa duyệt"
                           + (f" · lần duyệt tới bắt đầu từ **{con[0].name}**" if con else " · đã duyệt hết"))
            else:
                st.warning("Thư mục này chưa có video nào nằm thẳng bên trong. Video ở thư mục con thì bác trỏ vào đúng thư mục con đó.")
        st.caption("Có nguồn khác thì tool lấy video ở đây thay cho CHƯA UP. Video đăng xong hay bị lỗi **vẫn nằm nguyên chỗ cũ**, tool tự nhớ và lần sau "
                   "lấy video tiếp theo. Xoá đường dẫn thì quay về CHƯA UP.")
