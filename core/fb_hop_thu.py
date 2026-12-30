"""Bình luận & tin nhắn của Fanpage: tách riêng 2 phần, thẻ dễ nhìn, đánh dấu đã xem, trả lời.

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
.ht-o{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin:4px 0 12px}
.ht-t{border-radius:18px;padding:14px 18px;color:#fff;display:flex;align-items:center;gap:14px;background:linear-gradient(135deg,var(--a),var(--b));
  box-shadow:0 8px 20px color-mix(in srgb,var(--a) 32%,transparent)}
.ht-t .i{font-size:30px;line-height:1}.ht-t .n{font:800 30px/1 Montserrat,sans-serif}.ht-t .l{font-weight:700;font-size:14px}
.ht-c{display:flex;gap:12px;align-items:flex-start}
.ht-av{flex:none;width:42px;height:42px;border-radius:50%;display:grid;place-items:center;color:#fff;font:800 17px Montserrat,sans-serif;background:var(--m)}
.ht-n{font-weight:700;font-size:15px}.ht-w{opacity:.65;font-size:12.5px;margin-left:6px}
.ht-x{display:inline-block;margin-top:5px;padding:8px 13px;border-radius:4px 16px 16px 16px;background:rgba(127,140,170,.17);font-size:15px;overflow-wrap:anywhere}
.ht-p{font-size:12.5px;opacity:.75;margin-top:6px}
.ht-g{display:inline-block;border-radius:99px;padding:2px 9px;font:700 11px Montserrat,sans-serif;color:#fff;margin-left:6px;vertical-align:1px}
.ht-da{opacity:.55}
@media (max-width:700px){.ht-o{grid-template-columns:1fr}}
</style>"""
MAU = ("#f97316", "#1877f2", "#10b981", "#ec4899", "#8b5cf6", "#06b6d4", "#ef4444")


def _the(c, da) -> str:
    e = html.escape
    ten = c.get("name") or "Người xem"
    g = "" if da else '<span class="ht-g" style="background:#ef4444">MỚI</span>'
    if SDT.search(c.get("text") or ""):
        g += '<span class="ht-g" style="background:#0e7490">CÓ SĐT</span>'
    elif HOI.search(c.get("text") or ""):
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


def render(S, name, ma, nick, asset, pf, tok, spawn):
    """Tab «Bình luận & tin nhắn» của 1 Trang."""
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
    st.markdown(CSS + f'''<div class="ht-o">
<div class="ht-t" style="--a:#f97316;--b:#ef4444"><span class="i">💬</span><div><div class="n">{bl}</div><div class="l">BÌNH LUẬN CHƯA XEM</div></div></div>
<div class="ht-t" style="--a:#1877f2;--b:#8b5cf6"><span class="i">✉️</span><div><div class="n">{tn}</div><div class="l">TIN NHẮN CHƯA XEM</div></div></div></div>''',
                unsafe_allow_html=True)
    h = st.columns([3, 1.4], vertical_alignment="center")
    muc = h[0].segmented_control("Xem phần nào", ["bl", "tn"], default="bl", key=k + "_muc", label_visibility="collapsed",
                                 format_func=lambda x: f"💬 Bình luận ({bl})" if x == "bl" else f"✉️ Tin nhắn ({tn})") or "bl"
    if h[1].button("Đánh dấu đã xem hết", icon=":material/done_all:", key=k + "_het", width="stretch", type="primary", disabled=not (bl or tn),
                   help="Xoá số đỏ của cả bình luận và tin nhắn trong app. Trên Facebook vẫn giữ nguyên trạng thái."):
        xem_bl(ma, pf, ds, het=True)
        xem_tn(ma, pf)
        st.rerun()
    if muc == "tn":
        _tin_nhan(k, ma, nick, asset, pf, tn, spawn)
        return
    xem = set((_doc().get(str(ma)) or {}).get("bl") or [])
    loc = st.radio("Lọc", ["Tất cả", "Chưa xem", "Khách hỏi / có số điện thoại"], horizontal=True, key=k + "_loc", label_visibility="collapsed")
    hien = [c for c in ds if (loc == "Tất cả" or (loc == "Chưa xem" and khoa(c) not in xem)
                              or (loc.startswith("Khách") and (HOI.search(c.get("text") or "") or SDT.search(c.get("text") or ""))))]
    hien.sort(key=lambda c: khoa(c) in xem)  # chưa xem lên trước, trong nhóm giữ thứ tự mới nhất
    if not hien:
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
