"""Bình luận, tin nhắn, thông báo của Fanpage và Facebook cá nhân (cùng 1 giao diện): tách riêng 2 phần, thẻ dễ nhìn, đánh dấu đã xem, trả lời.

«Đã xem» chỉ ghi nhớ trong app (data/fb_nick/trang_da_xem.json), không đổi trạng thái trên Facebook."""
import html
import json
import re
import zlib

import streamlit as st

INBOX = "https://business.facebook.com/latest/inbox/{muc}?asset_id={id}"
HOI = re.compile(r"\?|bao nhi|bao nhiu|giá|còn|đặt|mua|ở đâu|không ạ|ko ạ|hông|sđt|zalo|liên hệ|ib\b|inbox|tuyển|cách dùng|xài sao", re.I)
SDT = re.compile(r"(?<!\d)0\d{2,3}[\s.]?\d{3}[\s.]?\d{3,4}(?!\d)")


# ---------------- ghi nhớ đã xem ----------------
def _file():
    from . import fb_nick
    return fb_nick.OUT_DIR / "trang_da_xem.json"


def _doc() -> dict:
    try:
        return json.loads(_file().read_text(encoding="utf-8"))
    except Exception:
        return {}


def _ghi(ma, d):
    a = _doc()
    a[str(ma)] = d
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(a, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)


def khoa(c) -> str:
    return " ".join(f"{c.get('name', '')}|{c.get('text', '')}".split())[:160]


def dem(ma, pf) -> tuple:
    """(bình luận chưa xem, tin nhắn chưa xem) của 1 Trang, đã trừ phần bác đánh dấu đã xem trong app."""
    d = _doc().get(str(ma)) or {}
    xem = set(d.get("bl") or [])
    ds = pf.get("binh_luan") or []
    n = int(pf.get("binh_luan_moi") or 0)  # số Facebook báo, có thể nhiều hơn danh sách đọc được (nhãn dán, ảnh...)
    an = max(0, n - len(ds) - int(d.get("bl_an") or 0))
    bl = min(n, sum(khoa(c) not in xem for c in ds) + an) if n else 0
    tn = int(pf.get("tin_nhan_moi") or 0)
    moc = int(d.get("tn") or 0)
    if moc and tn < moc:  # đã trả lời bớt trên Facebook: tính lại từ đầu
        d["tn"] = moc = 0
        _ghi(ma, d)
    return bl, tn - moc


def xem_bl(ma, pf, cs, het=False):
    d = _doc().get(str(ma)) or {}
    d["bl"] = (d.get("bl") or []) + [k for k in map(khoa, cs) if k not in (d.get("bl") or [])]
    d["bl"] = d["bl"][-500:]
    if het:
        d["bl_an"] = max(0, int(pf.get("binh_luan_moi") or 0) - len(pf.get("binh_luan") or []))
    _ghi(ma, d)


def bo_xem(ma, c):
    d = _doc().get(str(ma)) or {}
    d["bl"] = [k for k in d.get("bl") or [] if k != khoa(c)]
    _ghi(ma, d)


def xem_tn(ma, pf):
    d = _doc().get(str(ma)) or {}
    d["tn"] = int(pf.get("tin_nhan_moi") or 0)
    _ghi(ma, d)


# ---------------- bình luận qua mã kết nối: biết nằm ở bài nào, trả lời được ----------------
@st.cache_data(ttl=300, show_spinner=False)
def _bl_api(page_id, token, ver) -> tuple:
    """([{id, text, time, post, link, tl}], lỗi). tl: Trang đã trả lời."""
    from . import facebook
    try:
        data = facebook._get(f"{page_id}/published_posts", token, ver, limit=25,
                             fields="id,message,permalink_url,comments.order(reverse_chronological).limit(50)"
                                    "{id,message,created_time,from,permalink_url,comments.limit(20){from}}").get("data", [])
    except Exception as e:
        return [], facebook.safe(e)[:200]
    out = []
    for p in data:
        for c in (p.get("comments") or {}).get("data", []):
            if (c.get("from") or {}).get("id") == str(page_id):
                continue
            tl = any((r.get("from") or {}).get("id") == str(page_id) for r in (c.get("comments") or {}).get("data", []))
            out.append({"id": c["id"], "text": c.get("message", ""), "name": (c.get("from") or {}).get("name", ""),
                        "time": c.get("created_time", ""), "post": (p.get("message") or "").strip().split("\n")[0][:90],
                        "link": c.get("permalink_url") or p.get("permalink_url", ""), "tl": tl})
    out.sort(key=lambda x: x["time"], reverse=True)
    return out, ""


def _chuan(t) -> str:
    return " ".join(str(t or "").split()).lower()


def _ghep(ds, api) -> list:
    """Bình luận đọc bằng nick có tên người, bình luận qua mã có bài và mã để trả lời: ghép theo nội dung."""
    con, out = list(api), []
    for c in ds:
        x = next((a for a in con if a["text"] and _chuan(a["text"]) == _chuan(c["text"])), None)
        if x:
            con.remove(x)
        out.append({**c, **({"id": x["id"], "post": x["post"], "link": x["link"], "tl": x["tl"]} if x else {})})
    return out


# ---------------- giao diện ----------------
CSS = """<style>
.ht-o{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:4px 0 12px}
.ht-t{border-radius:18px;padding:14px 18px;color:#fff;display:flex;align-items:center;gap:14px;background:linear-gradient(135deg,var(--a),var(--b));
  box-shadow:0 8px 20px color-mix(in srgb,var(--a) 32%,transparent)}
.ht-t .i{font-size:30px;line-height:1}.ht-t .n{font:800 30px/1 Montserrat,sans-serif}.ht-t .l{font-weight:700;font-size:14px}
.ht-c{display:flex;gap:12px;align-items:flex-start;margin-bottom:8px}
.ht-av{flex:none;width:42px;height:42px;border-radius:50%;display:grid;place-items:center;color:#fff;font:800 17px Montserrat,sans-serif;background:var(--m)}
.ht-n{font-weight:700;font-size:15px}.ht-w{opacity:.65;font-size:12.5px;margin-left:6px}
.ht-x{display:inline-block;margin-top:5px;padding:8px 13px;border-radius:4px 16px 16px 16px;background:rgba(127,140,170,.17);font-size:15px;overflow-wrap:anywhere}
.ht-p{font-size:12.5px;opacity:.75;margin-top:6px}
.ht-g{display:inline-block;border-radius:99px;padding:2px 9px;font:700 11px Montserrat,sans-serif;color:#fff;margin-left:6px;vertical-align:1px}
.ht-da{opacity:.55}
@media (max-width:1100px){.ht-o{grid-template-columns:1fr 1fr}}
</style>"""
MAU = ("#f97316", "#1877f2", "#10b981", "#ec4899", "#8b5cf6", "#06b6d4", "#ef4444")


def _o_so(ds):
    """Hàng ô số màu ở đầu tab. ds: [(biểu tượng, số, chữ, màu 1, màu 2)]"""
    o = "".join(f'<div class="ht-t" style="--a:{a};--b:{b}"><span class="i">{i}</span><div><div class="n">{n}</div><div class="l">{l}</div></div></div>'
                for i, n, l, a, b in ds)
    st.markdown(f'{CSS}<div class="ht-o">{o}</div>', unsafe_allow_html=True)


MUC = {"bl": ("💬", "Bình luận", "BÌNH LUẬN CHƯA XEM", "#f97316", "#ef4444"), "tn": ("✉️", "Tin nhắn", "TIN NHẮN CHƯA XEM", "#1877f2", "#8b5cf6"),
       "tb": ("🔔", "Hoạt động", "HOẠT ĐỘNG CHƯA XEM", "#ec4899", "#8b5cf6"), "viec": ("📌", "Việc trong app", "VIỆC CẦN CHÚ Ý TRONG APP", "#0e7490", "#10b981")}


def _dau(k, so) -> tuple:
    """4 ô số + hàng chọn mục + nút Đánh dấu đã xem hết. so: {mã mục: số}. Trả về (mục đang xem, có bấm nút không)."""
    _o_so([(MUC[m][0], so[m], *MUC[m][2:]) for m in MUC])
    h = st.columns([3, 1.4], vertical_alignment="center")
    if k + "_muc" not in st.session_state:  # mở ra là thấy ngay mục đang có cái mới
        st.session_state[k + "_muc"] = next((m for m in MUC if so[m]), "bl")
    muc = h[0].segmented_control("Xem phần nào", list(MUC), key=k + "_muc", label_visibility="collapsed",
                                 format_func=lambda m: f"{MUC[m][0]} {MUC[m][1]} ({so[m]})") or "bl"
    return muc, h[1].button("Đánh dấu đã xem hết", icon=":material/done_all:", key=k + "_het", width="stretch", type="primary",
                            disabled=not (so["bl"] or so["tn"] or so["tb"]),
                            help="Xoá số đỏ của bình luận, tin nhắn, hoạt động trong app. Trên Facebook vẫn giữ nguyên trạng thái.")


def _the(c, da) -> str:
    e = html.escape
    ten = c.get("name") or "Người xem"
    g = "" if da else '<span class="ht-g" style="background:#ef4444">MỚI</span>'
    if SDT.search(c.get("text") or ""):
        g += '<span class="ht-g" style="background:#0e7490">CÓ SĐT</span>'
    elif HOI.search(c.get("text") or "") and not c.get("tl"):
        g += '<span class="ht-g" style="background:#b45309">KHÁCH HỎI</span>'
    if c.get("tl"):
        g += '<span class="ht-g" style="background:#047857">ĐÃ TRẢ LỜI</span>'
    bai = f'<div class="ht-p">📄 Trong bài: {e(c["post"])}</div>' if c.get("post") else ""
    return (f'<div class="ht-c{" ht-da" if da else ""}"><div class="ht-av" style="--m:{MAU[sum(map(ord, ten)) % len(MAU)]}">{e(ten.strip()[:1].upper())}</div>'
            f'<div><span class="ht-n">{e(ten)}</span><span class="ht-w">{e(str(c.get("when") or ""))}</span>{g}<br>'
            f'<span class="ht-x">{e(c.get("text") or "(nhãn dán hoặc ảnh)")}</span>{bai}</div></div>')


def _mo(nick, url, spawn):
    spawn(["--fb-open", nick, "--fb-url", url])
    st.toast(f"Đang mở bằng Chrome của nick «{nick}», chờ vài giây.")


def render(S, name, ma, nick, asset, pf, tok, spawn, viec=()):
    """Tab «Thông báo» của 1 Trang: bình luận, tin nhắn, hoạt động, việc cần chú ý trong app."""
    k = f"ht_{ma}"
    ver = S.get("fb_graph_version", "v23.0")
    api, loi = _bl_api(tok["page_id"], tok["token"], ver) if tok else ([], "")
    if nick:
        ds = _ghep(pf.get("binh_luan") or [], api)
    else:  # chỉ có mã kết nối
        ds = [{**x, "when": x["time"][:16].replace("T", " ")} for x in api[:30]]
        pf = {"binh_luan": ds, "binh_luan_moi": sum(not x["tl"] for x in ds)}
    roi = [c for c in ds if c.get("tl") and khoa(c) not in ((_doc().get(str(ma)) or {}).get("bl") or [])]
    if roi:  # Trang đã trả lời rồi thì coi như đã xem
        xem_bl(ma, pf, roi)
        st.rerun()
    bl, tn = dem(ma, pf)
    tbs = tb_trang(S, nick, name, pf)
    muc, het = _dau(k, {"bl": bl, "tn": tn, "tb": len(tb_moi(nick, tbs)), "viec": len(viec)})
    if het:
        xem_bl(ma, pf, ds, het=True)
        xem_tn(ma, pf)
        _xem_het_tb(nick, tbs)
        st.rerun()
    if muc == "viec":
        _ds_viec(viec)
        return
    if muc == "tb":
        _hoat_dong(k, nick, tbs, spawn, trang=True)
        return
    if muc == "tn":
        _tin_nhan(k, ma, nick, asset, pf, tn, spawn)
        return
    xem = set((_doc().get(str(ma)) or {}).get("bl") or [])
    loc = st.radio("Lọc", ["Tất cả", "Chưa xem", "Khách hỏi / có số điện thoại"], horizontal=True, key=k + "_loc", label_visibility="collapsed")
    hien = [c for c in ds if (loc == "Tất cả" or (loc == "Chưa xem" and khoa(c) not in xem)
                              or (loc.startswith("Khách") and (HOI.search(c.get("text") or "") or SDT.search(c.get("text") or ""))))]
    hien.sort(key=lambda c: khoa(c) in xem)  # chưa xem lên trước, trong nhóm giữ thứ tự mới nhất
    if not hien:
        if not (nick or tok):
            st.info("Cần nick quản lý Trang (đã đăng nhập trong app) hoặc mã kết nối để xem bình luận, tin nhắn.")
        else:
            st.info("Không có bình luận nào ở mục này." if ds else ("Chưa có bình luận mới." if pf else "Chưa đọc được. Bấm Đọc thử lại trong nick quản lý Trang."))
    for i, c in enumerate(hien):
        da, kk = khoa(c) in xem, f"{k}_{zlib.crc32(khoa(c).encode())}_{i}"
        with st.container(border=True):
            a, b = st.columns([4, 1.5], vertical_alignment="center")
            a.markdown(_the(c, da), unsafe_allow_html=True)
            if b.button("Bỏ đánh dấu" if da else "Đã xem", icon=":material/undo:" if da else ":material/check:", key=kk + "_x", width="stretch"):
                bo_xem(ma, c) if da else xem_bl(ma, pf, [c])
                st.rerun()
            link = c.get("link") or (INBOX.format(muc="facebook", id=asset) if asset else "")
            if nick and link:
                if b.button("Mở trên Facebook", icon=":material/open_in_new:", key=kk + "_m", width="stretch",
                            help="Mở đúng bình luận" if c.get("link") else "Mở hộp thư bình luận của Trang"):
                    _mo(nick, link, spawn)
            elif link:
                b.link_button("Mở trên Facebook", link, width="stretch")
            if tok and c.get("id"):
                with a.popover("Trả lời", icon=":material/reply:"):
                    txt = st.text_area("Câu trả lời", key=kk + "_t", height=80, placeholder="Gõ câu trả lời, bấm Gửi là hiện công khai dưới bình luận.")
                    if st.button("Gửi trả lời", key=kk + "_g", type="primary", disabled=not txt.strip()):
                        from . import facebook
                        try:
                            facebook.reply_comment(c["id"], tok["token"], txt.strip(), ver)
                        except Exception as e:
                            st.error("Facebook không cho gửi: " + facebook.safe(e)[:200] + ". Bác bấm «Mở trên Facebook» để trả lời.")
                        else:
                            xem_bl(ma, pf, [c])
                            _bl_api.clear()
                            st.rerun()
    an = int(pf.get("binh_luan_moi") or 0) - len(ds)
    if nick and an > 0:
        st.caption(f"Facebook báo {pf['binh_luan_moi']} bình luận mới, tool đọc được {len(ds)}. {an} cái còn lại thường là nhãn dán, ảnh hoặc bình luận cũ hơn.")
    if loi:
        st.caption(f"Chưa đọc được bình luận qua mã kết nối: {loi}")


def _tin_nhan(k, ma, nick, asset, pf, tn, spawn):
    so = int(pf.get("tin_nhan_moi") or 0)
    with st.container(border=True):
        st.markdown(f"#### ✉️ {tn} tin nhắn khách gửi Trang chưa xem" if tn else "#### ✅ Không có tin nhắn mới")
        if not nick:
            st.caption("Cần nick quản lý Trang đã đăng nhập trong app thì mới đếm và mở được tin nhắn.")
            return
        st.caption("Tool mới đọc được số lượng, chưa đọc nội dung: mở tin ra là Facebook tính «đã xem», khách sẽ thấy. Bác bấm nút dưới để đọc và trả lời.")
        a, b = st.columns(2)
        if a.button("Mở hộp thư Trang", icon=":material/mail:", key=k + "_hop", width="stretch", type="primary", disabled=not asset):
            _mo(nick, INBOX.format(muc="messenger", id=asset), spawn)
        if b.button("Đã xem hết tin nhắn", icon=":material/done_all:", key=k + "_tnx", width="stretch", disabled=not (so and tn)):
            xem_tn(ma, pf)
            st.rerun()


# ---------------- thông báo (dùng chung cho nick và Trang) ----------------
MAU_LOAI = {"bl": "#f97316", "tn": "#1877f2", "reels": "#ec4899", "moc": "#b45309", "tim": "#ef4444", "chiase": "#10b981", "theo": "#8b5cf6",
            "duyet": "#0e7490", "khac": "#64748b"}


def tb_cua(S, nick, trang=None) -> list:
    """Thông báo liên quan của nick; trang = chỉ lấy của Trang đó."""
    from . import fb_nick, fb_parse
    ds = fb_parse.lien_quan(fb_nick.overview(nick).get("thongbao", [])) if nick else []
    return ds if trang is None else [n for n in ds if n.get("trang") == trang]


def tb_moi(nick, ds) -> list:
    from . import fb_nick
    da = set(fb_nick.read_state(nick).get("tb", [])) if nick else set()
    return [n for n in ds if n.get("unread") and fb_nick.tb_key(n) not in da]


def _the_tb(ic, mau, ten, chu, when="", tag="", da=False) -> str:
    e = html.escape
    g = ("" if da else '<span class="ht-g" style="background:#ef4444">MỚI</span>') + (
        f'<span class="ht-g" style="background:#475569">{e(tag)}</span>' if tag else "")
    return (f'<div class="ht-c{" ht-da" if da else ""}"><div class="ht-av" style="--m:{mau}">{ic}</div><div><span class="ht-n">{e(ten)}</span>'
            f'<span class="ht-w">{e(when)}</span>{g}<br><span class="ht-x">{e(chu)}</span></div></div>')


def _ds_tb(k, nick, ds, spawn, hien_trang=True):
    """Danh sách thẻ thông báo: chưa xem lên trước, nút Đã xem + Mở trên Facebook."""
    from . import fb_nick, fb_parse
    moi = {fb_nick.tb_key(n) for n in tb_moi(nick, ds)}
    for i, n in enumerate(sorted(ds, key=lambda n: fb_nick.tb_key(n) not in moi)[:40]):
        kk_ = fb_nick.tb_key(n)
        da, kk = kk_ not in moi, f"{k}_{zlib.crc32(kk_.encode())}_{i}"
        ma, ic, ten = fb_parse.loai_tb(n)
        with st.container(border=True):
            a, b = st.columns([4, 1.5], vertical_alignment="center")
            a.markdown(_the_tb(ic, MAU_LOAI[ma], ten, n["text"], n.get("when", ""), n.get("trang") if hien_trang else "", da), unsafe_allow_html=True)
            nhan = kk_ in set(fb_nick.read_state(nick).get("tb", []))
            if not da or nhan:
                if b.button("Bỏ đánh dấu" if da else "Đã xem", icon=":material/undo:" if da else ":material/check:", key=kk + "_x", width="stretch"):
                    fb_nick.bo_xem_tb(nick, kk_) if da else fb_nick.mark_notifs(nick, [kk_])
                    st.rerun()
            if b.button("Mở trên Facebook", icon=":material/open_in_new:", key=kk + "_m", width="stretch",
                        help="Mở đúng bài" if n.get("url") else "Mở trang Thông báo"):
                fb_nick.mark_notifs(nick, [kk_])
                _mo(nick, n.get("url") or "https://www.facebook.com/notifications", spawn)
                st.rerun()


def tb_trang(S, nick, name, pf) -> list:
    """Hoạt động của Trang; bình luận và tin nhắn đã có mục riêng nên không lặp lại ở đây."""
    from . import fb_parse
    return [n for n in tb_cua(S, nick, name) if not pf or fb_parse.loai_tb(n)[0] not in ("bl", "tn")]


def _xem_het_tb(nick, ds):
    from . import fb_nick
    moi = tb_moi(nick, ds)
    if moi:
        fb_nick.mark_notifs(nick, [fb_nick.tb_key(n) for n in moi])


def _ds_viec(viec):
    """Việc cần chú ý của app: [(biểu tượng, tiêu đề, chi tiết, gấp)]."""
    if not viec:
        st.success("Không có việc nào cần chú ý: không có Reels lỗi, không có Reels sắp đăng.")
    for ic, t, d, gap in viec:
        with st.container(border=True):
            st.markdown(_the_tb(ic, "#ef4444" if gap else "#475569", t, d or "Không có chi tiết", da=True).replace(" ht-da", ""), unsafe_allow_html=True)


def _hoat_dong(k, nick, ds, spawn, trang=False):
    from . import fb_parse
    loc = st.radio("Lọc", ["Tất cả", "Chưa xem", "Cảm xúc", "Mốc lượt xem"], horizontal=True, key=k + "_hloc", label_visibility="collapsed")
    ma = {"Cảm xúc": "tim", "Mốc lượt xem": "moc"}.get(loc)
    hien = tb_moi(nick, ds) if loc == "Chưa xem" else [n for n in ds if not ma or fb_parse.loai_tb(n)[0] == ma]
    if hien:
        _ds_tb(k + "_tb", nick, hien, spawn, hien_trang=not trang)
    else:
        st.info("Không có hoạt động nào ở mục này." if ds else "Chưa có hoạt động nào (cảm xúc, chia sẻ, theo dõi, mốc lượt xem...)."
                + ("" if nick else " Đăng nhập nick quản lý Trang trong app để đọc."))


# ---------------- bình luận & tin nhắn của nick cá nhân ----------------
def bl_nick(ov) -> list:
    """Bình luận / nhắc tên trên bài của chính nick (của Trang thì xem ở Trang)."""
    from . import fb_parse
    return [n for n in fb_parse.lien_quan((ov or {}).get("thongbao", [])) if not n.get("trang") and fb_parse.loai_tb(n)[0] == "bl"]


def dem_nick(nick, ov) -> tuple:
    from . import fb_nick
    return len(tb_moi(nick, bl_nick(ov))), fb_nick.dem_chat(nick, ov)[0]


def render_nick(S, nm, ov, spawn, wait, viec=()):
    """Tab «Thông báo» của nick, cùng giao diện với Trang."""
    from . import fb_nick, fb_parse
    k = f"htn_{fb_nick.key(nm)}"
    bls = bl_nick(ov)
    bl, tn = dem_nick(nm, ov)
    kb = {fb_nick.tb_key(n) for n in bls}
    tbs = [n for n in fb_parse.lien_quan(ov.get("thongbao", [])) if fb_nick.tb_key(n) not in kb]
    muc, het = _dau(k, {"bl": bl, "tn": tn, "tb": len(tb_moi(nm, tbs)), "viec": len(viec)})
    chats = fb_parse.chat_that(ov.get("doan_chat", []))
    if het:
        _xem_het_tb(nm, bls + tbs)
        fb_nick.mark_chat(nm, chats, ov)
        st.rerun()
    if muc == "tn":
        _chat_nick(S, k, nm, ov, chats, spawn, wait)
        return
    if muc == "viec":
        _ds_viec(viec)
        return
    if muc == "tb":
        _hoat_dong(k, nm, tbs, spawn)
        return
    loc = st.radio("Lọc", ["Tất cả", "Chưa xem"], horizontal=True, key=k + "_loc", label_visibility="collapsed")
    hien = bls if loc == "Tất cả" else tb_moi(nm, bls)
    if hien:
        _ds_tb(k + "_bl", nm, hien, spawn)
    else:
        st.info("Không có bình luận nào ở mục này." if bls else "Chưa có ai bình luận hay nhắc tên trên bài của nick này. Bình luận của Trang xem ở từng Trang.")


def _chat_nick(S, k, nm, ov, chats, spawn, wait):
    import time
    from . import fb_inbox_ai, fb_nick, fb_post
    so, moi = fb_nick.dem_chat(nm, ov)
    if not chats:
        st.info("Chưa có cuộc trò chuyện nào có nội dung (đã bỏ đoạn trống và tin quảng cáo của Trang).")
        return
    loc = st.radio("Lọc", ["Tất cả", "Chưa xem", "Khách hỏi / có số điện thoại"], horizontal=True, key=k + "_tloc", label_visibility="collapsed")
    hien = [c for c in chats if loc == "Tất cả" or (loc == "Chưa xem" and fb_nick.chat_key(c) in moi)
            or (loc.startswith("Khách") and not c["snippet"].startswith("Bạn:") and (HOI.search(c["snippet"]) or SDT.search(c["snippet"])))]
    hien.sort(key=lambda c: fb_nick.chat_key(c) not in moi)
    if not hien:
        st.info("Không có tin nhắn nào ở mục này.")
    if so > len(moi):
        st.caption(f"Facebook báo thêm {so - len(moi)} tin chưa đọc không nằm trong danh sách này (thường là tin nhắn chờ hoặc tin quảng cáo).")
    for c in hien:
        ck = fb_nick.chat_key(c)
        da, kk = ck not in moi, f"{k}_{zlib.crc32((c['name'] + (c.get('url') or '')).encode())}"
        tf = fb_nick.thread_file(nm, c["url"]) if c.get("url") else None
        th = {}
        try:
            th = json.loads(tf.read_text(encoding="utf-8")) if tf else {}
        except Exception:
            pass
        with st.container(border=True):
            a, b = st.columns([4, 1.5], vertical_alignment="center")
            a.markdown(_the({**c, "text": c["snippet"], "tl": c["snippet"].startswith("Bạn:")}, da), unsafe_allow_html=True)
            if not da and b.button("Đã xem", icon=":material/check:", key=kk + "_x", width="stretch"):
                fb_nick.mark_chat(nm, [c])
                st.rerun()
            if b.button("Mở trên Facebook", icon=":material/open_in_new:", key=kk + "_m", width="stretch", disabled=not c.get("url"),
                        help="Mở cuộc trò chuyện trong Chrome của nick" if c.get("url") else "Lần đọc trước chưa lấy được đường dẫn đoạn chat này"):
                fb_nick.mark_chat(nm, [c])
                _mo(nm, c["url"], spawn)
                st.rerun()
            r = a.columns([1, 1, 1])
            if r[0].button("Đọc nội dung", icon=":material/visibility:", key=kk + "_rd", width="stretch", disabled=not c.get("url"),
                           help="Đọc ngầm, chỉ đọc chữ, không gõ không gửi. Khoảng 20-40 giây."):
                fb_nick.mark_chat(nm, [c])
                t0 = time.time()
                spawn(["--fb-thread", nm, "--fb-url", c["url"]])
                with st.spinner("Đang đọc cuộc trò chuyện (ngầm)..."):
                    wait(tf, t0)
                st.rerun()
            if r[1].button("Gợi ý trả lời", icon=":material/auto_awesome:", key=kk + "_ai", width="stretch"):
                txt, note = fb_inbox_ai.goi_y(S, c["name"], th.get("text") if th.get("ok") else c["snippet"], fb_post.fb_model(S))
                st.session_state[kk + "_txt"], st.session_state[kk + "_note"] = txt, note
            if th.get("loi"):
                st.caption("⚠ " + th["loi"])
            elif th.get("ok"):
                with st.expander(f"Nội dung đã đọc ({th.get('luc', '')})", expanded=False):
                    st.text(th.get("text", "")[-2500:])
            if kk + "_txt" in st.session_state:
                st.text_area("Câu trả lời (bác sửa rồi copy)", key=kk + "_txt", height=90)
                st.caption(st.session_state.get(kk + "_note", ""))
