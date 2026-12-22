"""Màn hình «Edit video» của Xưởng Reup: gắn trình edit (core/reup_edit_web) vào app và xử lý việc nó gửi về."""
import base64
import mimetypes
import re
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


@st.cache_data(ttl=1800, show_spinner=False)
def _ds_giong_nho(khoa, _S):
    return reup_edit.ds_giong(_S)


def _ds_giong(S):
    khoa = [str(S.get(k)) for k in ("vbee_app_id", "eleven_key", "vbee_voices_extra", "omni_giong", "edit_voice_engine",
                                    "vbee_voice", "eleven_voice", "free_voice")]
    from core import giong_cua_toi
    khoa += [str(g) for g in giong_cua_toi.ds_giong_da_train(S)]  # vừa train xong giọng mới là hiện ngay
    return _ds_giong_nho(hash(tuple(khoa)), S)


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
    dang = bool(v) and v.get("trang_thai") == "dang"
    if not v or not v.get("cau") or not goc.exists() or dang:
        if st.button("Quay lại Tiến trình", icon=":material/arrow_back:", key="ru_e_dong"):
            _dong()
        st.info("Máy đang làm video này, chờ xong rồi edit tiếp." if dang else
                "Video này chưa tải / chưa dịch xong nên chưa edit được.")
        return
    if "ru_e_cb" not in st.session_state:
        with st.spinner("Đang chuẩn bị bản xem thử (lần đầu mất vài giây)..."):
            try:
                st.session_state["ru_e_cb"] = reup_edit.chuan_bi(vid)
            except Exception as e:
                st.error(str(e)[:300])
                if st.button("Quay lại Tiến trình", icon=":material/arrow_back:", key="ru_e_dong"):
                    _dong()
                return
    if not v.get("edit"):
        v["edit"] = reup_edit.tao_du_an(v, S, reup_edit.khuon_cua(v, S) or None)
        reup.ghi_viec(v)
    elif "ru_e_ban" not in st.session_state:
        reup_edit.ve_mac_dinh(v, S)
        reup.ghi_viec(v)
    du = v["edit"]
    if reup_edit.bat_khop(du, S) and not du.get("khop_da") and not reup_edit.can_doc(du) and reup_edit.khop_hinh(v, du):
        reup.ghi_viec(v)
    st.markdown("<style>iframe[title*='sonix_reup_edit']{position:fixed!important;inset:0;width:100vw!important;"
                "height:100vh!important;z-index:9990;background:#101012}[data-testid='stProgress']{position:fixed;"
                "z-index:9991;left:50%;top:calc(50% + 50px);width:320px;transform:translateX(-50%);pointer-events:none}[data-testid='stProgress'] p{"
                "color:#fff!important;text-align:center}</style>", unsafe_allow_html=True)  # trọn cửa sổ
    _khung(S, vid, giao)


@st.fragment
def _khung(S, vid, giao):
    """Chạy riêng (fragment): mỗi lần tự lưu chỉ chạy lại phần này, không dựng lại cả app."""
    ss = st.session_state
    v = reup.doc_viec(vid)
    td = reup.VIEC_DIR / str(vid)
    ss.setdefault("ru_e_ban", f"{time.time():.2f}")
    kho = reup_edit.ds_kho()
    if "ru_e_nhac" not in ss:
        ss["ru_e_nhac"] = [{"ten": p.stem, "duong": str(p), "url": _url(p)} for p in reup_edit.nhac_may(S)]
    cb = ss["ru_e_cb"]
    gia = _trinh_edit(
        id=str(vid), ten=v.get("ten", ""), ban=ss["ru_e_ban"], du_an=v["edit"], goc_dai=v["edit"]["goc_dai"], kho=kho,
        khuon=reup_edit.ds_khuon(), nhac_may=ss["ru_e_nhac"], nhan=ss.get("ru_e_nhan"), bao=ss.pop("ru_e_bao", ""),
        ds_giong=_ds_giong(S), giong_chung=reup_edit.giong_chung(S), khop=reup_edit.bat_khop(v["edit"], S), nghe=ss.get("ru_e_nghe"),
        bo_cuc=S.get("reup_edit_bo_cuc") or {}, noi_ds=list(reup.ds_noi_luu(S).items()),
        noi=(S.get("reup_thu_muc") or "").strip(), do_net=reup.do_net(S),
        do_net_ds=[[k, x[0]] for k, x in reup.DO_NET.items()], key=f"ru_tr_{vid}", default=None,
        url={"proxy": _url(td / "proxy.mp4"), "strip": _url(td / "strip.jpg"), "strip_n": cb["strip_n"],
             "giong": {f.name: _url(f) for f in sorted((td / "giong_edit").glob("*.mp3"))},
             "kho": {t: _url(reup_edit.KHO / t) for x in kho for t in (x["tep"], x.get("tach")) if t}})
    if not gia or gia.get("n") == ss.get("ru_e_n") or str(gia.get("id")) != str(vid):
        return
    ss["ru_e_n"] = gia["n"]
    viec, du = gia["viec"], gia["du_an"]
    v = reup.doc_viec(vid)
    reup_edit.nhan_du_an(v, du)
    if (gia.get("ten_video") or "").strip():
        v["ten"] = gia["ten_video"].strip()[:120]
    reup.ghi_viec(v)
    if isinstance(gia.get("bo_cuc"), dict):  # bác vừa kéo chỉnh cỡ các ô: nhớ cho mọi video
        S["reup_edit_bo_cuc"] = gia["bo_cuc"]
        save_settings(S)
    if viec == "luu":
        return
    if viec == "dong":
        _dong()
    if viec == "nhap":
        ss["ru_e_nhan"] = _nhap(gia)
        st.rerun(scope="fragment")
    if viec == "xuat":
        S["reup_thu_muc"], S["reup_do_net"] = str(gia.get("noi") or "").strip().strip('"'), str(gia.get("do_net") or "1080")
        save_settings(S)
        st.session_state.pop("ru_noi_khac_mo", None)
        giao([str(vid)], "long_tieng")
        ss["ru_e_xuat"] = True
        _ra_app()
    try:
        if viec == "doc_giong":
            tt = st.progress(0.0, "Đang đọc...")

            def buoc(i, n):
                reup_edit.nhan_du_an(v, du)
                reup.ghi_viec(v)  # lưu ngay từng câu: có ngắt giữa chừng cũng không mất
                tt.progress(i / n, f"Đã đọc {i}/{n} câu")
            loi = reup_edit.doc_giong(v, du, S, ids=gia.get("ids"), buoc=buoc, du_phong=False)
            if loi:
                ss["ru_e_bao"] = (f"{len(loi)} câu chưa đọc được ({next(iter(loi.values()))[:130]}). "
                                  "Bấm Tạo giọng lần nữa hoặc chọn giọng khác.")
        elif viec == "khop":
            if not gia["bat"]:
                reup_edit.bo_khop(v, du)
            else:
                du["khop"] = True
                if not reup_edit.khop_hinh(v, du):
                    ss["ru_e_bao"] = "Chưa có giọng đọc. Bấm Tạo giọng, đọc xong hình tự khớp."
                else:
                    ss["ru_e_bao"] = reup_edit.cho_ho(du)
        elif viec == "tach_nguoi":
            tt = st.progress(0.0, "Đang chuẩn bị...")
            reup_edit.tach_nguoi(du, gia["muc"], bool(gia["bat"]),
                                 lambda i, n: tt.progress(i / n, f"Đã tách {i * 100 // n}%"))
        elif viec == "nghe_thu":
            f = reup_edit.nghe_thu(S, gia["giong"])
            ss["ru_e_nghe"] = {"n": gia["n"], "url": _url(f)}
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


def _nhap(gia) -> dict:
    """Nhận 1 khúc của file bác nhập từ trong trình edit; khúc cuối thì đưa file vào kho. Trả lời cho trình edit."""
    ra = {"ma": gia["ma"], "phan": gia["phan"]}
    tam = reup_edit.KHO / f"_nhap_{re.sub(r'[^0-9a-f]', '', gia['ma'])}"
    try:
        if Path(gia["ten_file"]).suffix.lower() not in reup_edit.ANH | reup_edit.VID | reup_edit.NHAC:
            raise RuntimeError("không phải ảnh, video hoặc nhạc.")
        reup_edit.KHO.mkdir(parents=True, exist_ok=True)
        with open(tam, "ab" if gia["phan"] else "wb") as f:
            f.write(base64.b64decode(gia["du_lieu"]))
        if gia["phan"] == gia["tong"] - 1:
            ra["loai"] = reup_edit.them_kho(gia["ten_file"], tam.read_bytes())["loai"]
            tam.unlink(missing_ok=True)
    except Exception as e:
        tam.unlink(missing_ok=True)
        ra["loi"] = str(e)[:200]
    return ra


def _ra_app():
    st.toast("Đã đưa video vào hàng xuất, xem ở tab Tiến trình.")
    st.session_state.pop("ru_edit", None)
    for k in [k for k in st.session_state if str(k).startswith("ru_e_")]:
        st.session_state.pop(k)
    st.session_state["tab_reup"] = "Tiến trình"
    st.rerun(scope="app")
