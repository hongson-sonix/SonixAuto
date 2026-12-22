"""Màn hình «Edit video» của Xưởng Reup: gắn trình edit (core/reup_edit_web) vào app và xử lý việc nó gửi về."""
import mimetypes
import time
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from . import reup, reup_edit
from .config import save_settings

_trinh_edit = components.declare_component("sonix_reup_edit", path=str(reup_edit.WEB))
mimetypes.add_type("video/webm", ".webm")


def _url(f: Path) -> str:
    """Đường dẫn để trình duyệt đọc file trên máy (dùng kho media có sẵn của Streamlit, giống st.video)."""
    from streamlit import runtime
    if not f.exists():
        return ""
    mime = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
    return runtime.get_instance().media_file_mgr.add(str(f), mime, f"reup_edit_{f.parent.name}_{f.name}")


def _dong(tab="Tiến trình"):
    vid = st.session_state.pop("ru_edit", None)
    for k in [k for k in st.session_state if str(k).startswith("ru_e_")]:
        st.session_state.pop(k)
    st.session_state.pop(f"ru_tr_{vid}", None)
    st.session_state["tab_reup"] = tab
    st.rerun()


def man_hinh(S, vid, giao):
    v = reup.doc_viec(vid)
    goc = reup.VIEC_DIR / str(vid) / "goc.mp4"
    c = st.columns([2, 5, 3], vertical_alignment="center")
    if c[0].button("Quay lại Tiến trình", icon=":material/arrow_back:", width="stretch", key="ru_e_dong"):
        _dong()
    if not v or not v.get("cau") or not goc.exists():
        st.warning("Video này chưa tải / chưa dịch xong nên chưa edit được.")
        return
    c[1].caption("App tự lưu khi bác chỉnh. Thoát ra vào lại vẫn còn. Bấm **Xuất video** là app làm ra file MP4 "
                 "đúng như đang thấy.")
    with c[2].popover("Thêm ảnh / video / nhạc vào kho", icon=":material/add_photo_alternate:", width="stretch"):
        st.caption("Logo, ảnh sản phẩm (PNG nền trong), video nhân vật nền xanh, nhạc. Thêm 1 lần, dùng cho mọi video.")
        st.session_state.setdefault("ru_e_lan", 0)
        ds = st.file_uploader("Chọn file", accept_multiple_files=True, key=f"ru_e_file_{st.session_state['ru_e_lan']}",
                              type=[x[1:] for x in sorted(reup_edit.ANH | reup_edit.VID | reup_edit.NHAC)])
        if ds and st.button(f"Đưa {len(ds)} file vào kho", type="primary", width="stretch", key="ru_e_them"):
            for f in ds:
                with st.spinner(f"Đang xử lý {f.name}..."):
                    try:
                        reup_edit.them_kho(f.name, f.getvalue())
                    except Exception as e:
                        st.session_state["ru_e_loi"] = f"{f.name}: {str(e)[:200]}"
            st.session_state["ru_e_lan"] += 1  # ô chọn file trống lại
            st.rerun()
    if st.session_state.get("ru_e_loi"):
        st.error(st.session_state.pop("ru_e_loi"))
    if v.get("trang_thai") == "dang":
        st.info("Máy đang làm video này, chờ xong rồi edit tiếp.")
        return
    if "ru_e_cb" not in st.session_state:
        with st.spinner("Đang chuẩn bị bản xem thử (lần đầu mất vài giây)..."):
            try:
                st.session_state["ru_e_cb"] = reup_edit.chuan_bi(vid)
            except Exception as e:
                st.error(str(e)[:300])
                return
    if not v.get("edit"):
        v["edit"] = reup_edit.tao_du_an(v, S, reup_edit.khuon_cua(v, S) or None)
        reup.ghi_viec(v)
    elif "ru_e_ban" not in st.session_state:
        reup_edit.ve_mac_dinh(v, S)
        reup.ghi_viec(v)
    _khung(S, vid, giao)


@st.fragment
def _khung(S, vid, giao):
    """Chạy riêng (fragment): mỗi lần tự lưu chỉ chạy lại phần này, không dựng lại cả app."""
    ss = st.session_state
    v = reup.doc_viec(vid)
    td = reup.VIEC_DIR / str(vid)
    ss.setdefault("ru_e_ban", f"{time.time():.2f}")
    if ss.get("ru_e_bao"):
        st.warning(ss.pop("ru_e_bao"))
    kho = reup_edit.ds_kho()
    if "ru_e_nhac" not in ss:
        ss["ru_e_nhac"] = [{"ten": p.stem, "duong": str(p), "url": _url(p)} for p in reup_edit.nhac_may(S)]
    cb = ss["ru_e_cb"]
    gia = _trinh_edit(
        id=str(vid), ten=v.get("ten", ""), ban=ss["ru_e_ban"], du_an=v["edit"], goc_dai=v["edit"]["goc_dai"], kho=kho,
        khuon=reup_edit.ds_khuon(), nhac_may=ss["ru_e_nhac"], cao=900, key=f"ru_tr_{vid}", default=None,
        url={"proxy": _url(td / "proxy.mp4"), "strip": _url(td / "strip.jpg"), "strip_n": cb["strip_n"],
             "giong": {f.name: _url(f) for f in sorted((td / "giong_edit").glob("*.mp3"))},
             "kho": {x["tep"]: _url(reup_edit.KHO / x["tep"]) for x in kho}})
    if not gia or gia.get("n") == ss.get("ru_e_n") or str(gia.get("id")) != str(vid):
        return
    ss["ru_e_n"] = gia["n"]
    viec, du = gia["viec"], gia["du_an"]
    v = reup.doc_viec(vid)
    reup_edit.nhan_du_an(v, du)
    if (gia.get("ten_video") or "").strip():
        v["ten"] = gia["ten_video"].strip()[:120]
    reup.ghi_viec(v)
    if viec == "luu":
        return
    if viec == "xuat":
        giao([str(vid)], "long_tieng")
        ss["ru_e_xuat"] = True
        _ra_app()
    try:
        if viec == "doc_giong":
            tt = st.progress(0.0, "Đang tạo giọng đọc...")
            loi = reup_edit.doc_giong(v, du, S, ids=gia.get("ids"),
                                      buoc=lambda i, n: tt.progress(i / n, f"Đang đọc câu {i + 1}/{n}..."))
            if loi:
                ss["ru_e_bao"] = f"{loi} câu chưa tạo được giọng, bác bấm Tạo giọng lần nữa."
        elif viec == "ap_khuon":
            reup_edit.chon_khuon(v, S, gia["ten"] or "-")
            du = v["edit"]
        elif viec == "luu_khuon":
            v["khuon"] = reup_edit.luu_khuon(gia["ten"], du)
            st.toast(f"Đã lưu cài đặt «{v['khuon']}». Ở tab Tiến trình chọn tên này cho video khác là xong.")
        elif viec == "doi_ten_khuon":
            m = reup_edit.doi_ten_khuon(gia["ten"], gia["moi"])
            if v.get("khuon") == gia["ten"]:
                v["khuon"] = m
            if S.get("reup_khuon") == gia["ten"]:
                S["reup_khuon"] = m
                save_settings(S)
        elif viec == "lay_nhac":
            reup_edit.dat_nhac(du, reup_edit.lay_nhac(S, gia["duong"]))
            ss.pop("ru_e_nhac", None)
        elif viec == "xoa_khuon":
            reup_edit.xoa_khuon(gia["ten"])
        elif viec == "xoa_kho":
            dung = reup_edit.khuon_dung(gia["tep"])
            if dung:
                raise RuntimeError(f"File này đang nằm trong cài đặt sẵn «{', '.join(dung)}», xóa cài đặt đó trước.")
            reup_edit.xoa_kho(gia["tep"])
            ss.pop("ru_e_nhac", None)
        reup_edit.nhan_du_an(v, du)
        reup.ghi_viec(v)
    except Exception as e:
        ss["ru_e_bao"] = str(e)[:300]
    ss["ru_e_ban"] = f"{time.time():.2f}"  # báo trình edit nạp lại dự án và mở khóa màn hình
    st.rerun(scope="fragment")


def _ra_app():
    st.toast("Đã đưa video vào hàng xuất, xem ở tab Tiến trình.")
    st.session_state.pop("ru_edit", None)
    for k in [k for k in st.session_state if str(k).startswith("ru_e_")]:
        st.session_state.pop(k)
    st.session_state["tab_reup"] = "Tiến trình"
    st.rerun(scope="app")
