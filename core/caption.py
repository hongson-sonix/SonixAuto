"""Tiện ích caption: hashtag, từ dễ bị bóp, bộ câu mẫu khi không dùng AI."""
import random
import re
import unicodedata

# Từ dễ bị TikTok/Facebook bóp tương tác hoặc vi phạm quảng cáo phân bón/thuốc BVTV
RISKY_WORDS = [
    "tốt nhất", "số 1", "số một", "100%", "cam kết", "thần kỳ", "thần dược", "chữa khỏi",
    "khỏi hẳn", "vĩnh viễn", "rẻ nhất", "duy nhất", "bao hiệu quả", "đảm bảo hiệu quả",
    "gấp đôi năng suất", "tăng gấp", "trị dứt điểm", "diệt sạch",
]


# Hashtag = đúng nội dung video (AI xem tiêu đề, tên file, khung hình) + thể loại + thẻ riêng của nơi đăng.
TAG_RAC = {"reels", "reel", "fbreels", "facebookreels", "reelsfacebook", "tiktok", "tiktokvietnam", "fyp", "foryou", "foryoupage",
           "xuhuong", "trending", "viral", "capcut", "short", "shorts", "youtubeshorts", "ytshorts", "shopee", "shopeevideo", "shopeevn"}
TAG_NEN = {"tiktok": ["xh", "trend"], "youtube": ["short", "viral"], "facebook": ["reels"], "shopee": ["shopeevideo"]}  # tự gắn ở cuối
TAG_RIENG = {"youtube": {"short", "shorts", "viral"}, "facebook": {"reels"}, "shopee": {"shopeevideo"}, "tiktok": {"xuhuong"}}  # thẻ hợp nơi đăng
TAG_XU_HUONG = {"xh", "trend", "viral", "xuhuong", "trending"}  # video bán hàng (có gắn giỏ) thì bỏ
TAG_NONG = {"lamvuon", "meolamvuon", "nongnghiep", "nongdan", "phanbon", "trongtrot", "chamcay", "nhanong", "nhanviennongnghiep", "bacnongdan"}
_GOI_Y_CU = ({"lamvuon", "meolamvuon", "nongnghiep"}, {"lamvuon", "meolamvuon", "nongnghiep", "shorts"}, {"lamvuon", "meolamvuon", "phanbon"})
SO_TAG = 5
LUAT_TAG = ("đúng 3 cái, cái quan trọng đứng trước, chọn theo ĐÚNG nội dung video (đọc tên file, tiêu đề, chữ trên hình): 1-2 cái là con vật / cây / đồ vật / việc chính "
            "được nói tới (vd cangu, cuhanh, trongot), rồi 1-2 cái là THỂ LOẠI (vd hoathinh, giaitri, kienthucthuvi, haihuoc, amthuc, dongvat, "
            "meovat, lamvuon). Khung hình là hình vẽ / nhân vật hoạt hình thì BẮT BUỘC có hoathinh, thêm giaitri nếu kể chuyện vui, chuyện lạ. Chỉ dùng lamvuon, nongnghiep, phanbon khi video thật sự hướng dẫn trồng trọt, chăm cây, bón phân. "
            "KHÔNG dùng tên nền tảng và thẻ xu hướng (reels, shorts, tiktok, fyp, xuhuong, viral): tool tự gắn thẻ hợp nơi đăng.")
LUAT_LOAI = ("nong_nghiep: true chỉ khi video chủ yếu hướng dẫn trồng trọt, chăm cây, bón phân, trị sâu bệnh, chăn nuôi; chuyện lạ, hoạt hình, "
             "kiến thức vui về con vật / cây / món ăn là false. ban_hang: true chỉ khi video giới thiệu hoặc mời mua 1 sản phẩm.")


def tag_luon_gan(v) -> list:
    """Hashtag chủ kênh tự đặt «luôn gắn». Bộ gợi ý cũ (lamvuon, meolamvuon...) app tự điền trước đây thì coi như chưa đặt."""
    t = parse_tags(v or "")
    return [] if set(t) in _GOI_Y_CU else t


def loc_tag(tags, nen_tang="facebook", toi_da=99) -> list:
    """Chuẩn hoá + bỏ trùng + bỏ thẻ của nền tảng khác."""
    giu = TAG_RIENG.get(nen_tang, set())
    out = []
    for t in tags if isinstance(tags, (list, tuple)) else parse_tags(tags):
        t = clean_tag(t)
        if t and t not in out and (t not in TAG_RAC or t in giu):
            out.append(t)
    return out[:toi_da]


def ghep_tag(ai_tags, nen_tang, co_dinh=(), nong=True, ban_hang=False, ngang=False) -> list:
    """Hashtag hoàn chỉnh của 1 video: nội dung + thể loại trước, thẻ chủ kênh đặt, cuối cùng là thẻ của nơi đăng.
    nong=False: bỏ thẻ nông nghiệp. ban_hang: bỏ thẻ xu hướng. ngang: video ngang dài trên YouTube không phải Short."""
    def sach(ds):
        return [t for t in loc_tag(list(ds), nen_tang) if (nong or t not in TAG_NONG) and not (ban_hang and t in TAG_XU_HUONG)]
    cuoi = [t for t in TAG_NEN.get(nen_tang, []) if not (ban_hang and t in TAG_XU_HUONG) and not (ngang and t == "short")]
    cd = [t for t in sach(co_dinh) if t not in cuoi and t != "shorts"]
    nd = [t for t in sach(ai_tags) if t not in cuoi and t not in cd and t != "shorts" and t not in TAG_XU_HUONG]
    return nd[:max(2, SO_TAG - len(cuoi) - len(cd))] + cd + cuoi


def doi_gio(tags, co_gio) -> str:
    """TikTok: vừa gắn giỏ thì bỏ thẻ xu hướng, vừa bỏ giỏ thì thêm lại xh, trend."""
    t = parse_tags(tags or "")
    if co_gio:
        return ", ".join(x for x in t if x not in TAG_XU_HUONG)
    return ", ".join(t + [x for x in TAG_NEN["tiktok"] if x not in t])


def check_policy(text: str) -> list:
    low = (text or "").lower()
    return [w for w in RISKY_WORDS if w in low]


def clean_tag(tag: str) -> str:
    t = unicodedata.normalize("NFD", tag.strip().lstrip("#")).replace("đ", "d").replace("Đ", "D")
    t = t.encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9_]", "", t).lower()


def caption_tags(text: str) -> list:
    """Các hashtag đã có sẵn trong caption (đã chuẩn hoá như ô Hashtag)."""
    return [t for t in (clean_tag(m) for m in re.findall(r"#([^\s#]+)", text or "")) if t]


def split_tail_tags(text: str):
    """Tách cụm hashtag ở CUỐI caption ra: ('caption còn lại', [tag...]). Hashtag giữa câu thì để nguyên."""
    text = (text or "").strip()
    m = re.search(r"(?:\s*#[^\s#]+)+$", text)
    if not m:
        return text, []
    return text[:m.start()].rstrip(), caption_tags(m.group(0))


def parse_tags(text: str) -> list:
    out = []
    for raw in re.split(r"[,\s]+", text or ""):
        t = clean_tag(raw)
        if t and t not in out:
            out.append(t)
    return out


# ------------------- Bộ mẫu dự phòng (không cần AI) -------------------
HOOKS = {
    "Cà phê": ["Cà phê vàng lá, rụng trái non là bác coi kỹ video này nha 👇",
               "Sau thu hoạch mà bỏ quên bước này là năm sau cà phê đuối liền bác ơi",
               "Rễ cà phê yếu thì bón bao nhiêu phân cũng phí bác à"],
    "Sầu riêng": ["Sầu riêng suy, lá vàng, rễ thối là bác đừng bón phân vội nha 👇",
                  "Mùa này sầu riêng dễ sượng múi, bác lưu ý giúp em chỗ này",
                  "Nuôi trái sầu riêng mà thiếu cái này là rụng trái non liền"],
    "Tiêu": ["Tiêu vàng lá chết nhanh, 80% là do rễ bác ơi 👇",
             "Trụ tiêu xanh tốt hay không là nhờ bộ rễ đó bác",
             "Bác trồng tiêu coi kỹ cách cứu rễ này nha"],
    "Rau màu": ["Rau lên chậm, lá vàng là thiếu cái này nè bác 👇",
                "Mẹo cho rau xanh mướt mà không cần bón nhiều phân hóa học",
                "Bác trồng rau ráng xem hết video này nha"],
    "Khác": ["Bác nào đang lo cây suy, vàng lá thì coi video này nha 👇",
             "Mẹo nhỏ mà nhiều bà con làm vườn chưa biết",
             "Cây yếu là do rễ, bác xem em xử lý vầy nè"],
}
CTA_TT = ["Bác cần thì bấm giỏ hàng vàng góc trái nha, em để sẵn rồi 🛒",
          "Sản phẩm em để ở giỏ hàng vàng nha bác 🛒"]
CTA_FB = ["Link sản phẩm em để ngay bên dưới nha bác 👇",
          "Bác cần tư vấn thêm thì nhắn tin cho em nha."]
CTA_INFO = ["Bác thấy hay thì lưu lại, chia sẻ cho bà con cùng làm nha.",
            "Bác có câu hỏi gì cứ để lại bình luận, em trả lời liền."]
CROP_TAGS = {"Cà phê": ["caphe", "phanbonchocaphe"], "Sầu riêng": ["saurieng", "chamsocsaurieng"],
             "Tiêu": ["hotieu", "trongtieu"], "Rau màu": ["raumau", "trongrau"], "Khác": ["lamvuon"]}


def _template_caption(video_path, crop, product, notes, must_tags):
    crop = crop if crop in HOOKS else "Khác"
    hook = random.choice(HOOKS[crop])
    body = []
    if notes:
        body.append(notes.strip())
    if product:
        body.append(f"Em đang dùng {product['name']}: {product.get('note', '')}".strip(": "))
    tt = "\n".join([hook] + body + [random.choice(CTA_TT if product else CTA_INFO)])
    fb = "\n".join([hook] + body + [random.choice(CTA_FB if product else CTA_INFO)])
    tags = []
    for t in list(must_tags) + CROP_TAGS[crop] + (["kichre"] if product and "rễ" in product["name"].lower() else []):
        ct = clean_tag(t)
        if ct and ct not in tags:
            tags.append(ct)
    if product:
        pt = clean_tag(product["name"])
        if pt and pt not in tags:
            tags.append(pt)
    return {"tiktok": tt, "facebook": fb, "hashtags": tags[:7], "source": "Mẫu"}


def template_caption(crop, product, notes, must_tags):
    return _template_caption("", crop, product, notes, must_tags)


def build_text(caption: str, hashtags: str, product_link: str = "", platform: str = "tiktok") -> str:
    """Ghép caption + link (FB) + hashtag thành bài đăng hoàn chỉnh."""
    parts = [caption.strip()]
    if platform == "facebook" and product_link:
        parts.append(f"👉 Link sản phẩm: {product_link.strip()}")
    tags = " ".join("#" + t for t in parse_tags(hashtags))
    if tags:
        parts.append(tags)
    return "\n\n".join(p for p in parts if p)
