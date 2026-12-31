"""Phân tích video: cắt khung hình -> AI nhận diện sản phẩm + chọn ảnh rõ nhất + viết caption.

Không dùng AI: nhận diện theo tên file (ví dụ file tên có chữ "tc01").
"""
import base64
import io
import json
import re
import time
from pathlib import Path

from . import caption as cap
from . import products as prod
from .config import REF_DIR, SHOWCASE_DIR, WORK_DIR, ai_key, norm, slug
from .video_utils import export_frame, frame_times

N_FRAMES = 10

SYSTEM = """Bạn hỗ trợ một kênh TikTok tiếp thị liên kết bán phân bón, thuốc bảo vệ thực vật cho nông dân Tây Nguyên (cà phê, sầu riêng, tiêu, rau màu), 25-45 tuổi.

Nhiệm vụ với mỗi video (bạn được xem các khung hình đánh số):
1. Nhận diện sản phẩm xuất hiện trong video, so với danh sách sản phẩm và ảnh mẫu được cung cấp. Dựa vào chữ trên nhãn, màu chai/can, dung tích, hình dáng. Phân biệt kỹ can 1 lít và can 5 lít.
   - Nếu video không có sản phẩm nào trong danh sách (video chia sẻ kiến thức, cảnh vườn...) thì product_key = "none".
   - confidence 0-100: 90+ khi đọc rõ chữ trên nhãn; 60-89 khi nhận ra qua màu/hình dáng; dưới 60 khi đoán.
2. best_frame: số thứ tự khung hình thấy sản phẩm RÕ NHẤT (nhãn đọc được, không mờ, không bị che). Ưu tiên khung có người cầm sản phẩm trên tay. Nếu không có sản phẩm thì chọn khung đẹp, sáng nhất. KHÔNG chọn khung có dính mũi tên đỏ (nhãn dán chỉ xuống).
3. evidence: 1 câu ngắn giải thích vì sao (vd "khung 4 đọc được chữ TC 01 trên chai xanh").
4. Viết caption TikTok:
   - Giọng miền Nam, mộc mạc, xưng "em", gọi người xem là "bác". Câu ngắn. Không dùng từ tiếng Anh.
   - NGẮN GỌN: tổng cộng 2-3 dòng, mỗi dòng 1 câu ngắn. Không kể lể.
   - Dòng 1: câu móc dưới 70 ký tự, chạm nỗi lo thật (vàng lá, rụng trái, thối rễ, bọ trĩ, cây suy...) hoặc gây tò mò, có thể 1 emoji.
   - Dòng 2 (nếu cần): 1 lợi ích hoặc cách dùng, lấy ĐÚNG từ "Thông tin sản phẩm" / hình trong video. Không bịa số liệu, liều lượng.
   - KHÔNG được lặp câu mở đầu, ý chính hay cách kể của các "caption gần đây của kênh" (nếu có); làm theo "góc viết" được giao cho video này. Viết tự nhiên như người làm vườn nói chuyện, không như quảng cáo.
   - Dòng cuối: kêu gọi hành động. Có sản phẩm thì mời bấm giỏ hàng vàng.
   - Tối đa 300 ký tự, không chứa hashtag.
   - Cấm dùng: tốt nhất, số 1, 100%, cam kết, thần kỳ, chữa khỏi, vĩnh viễn, rẻ nhất, duy nhất, diệt sạch, trị dứt điểm. Không hứa năng suất bằng con số. Thuốc BVTV thì nhắc nhẹ đọc kỹ hướng dẫn hoặc mang đồ bảo hộ.
5. hashtags: 4-6 cái, tiếng Việt không dấu, viết liền, chữ thường, không có dấu #."""


def _system(settings, channel="") -> str:
    """Lời dặn cho AI: quy tắc chung + độ dài tối đa + hướng dẫn riêng của chủ kênh (ưu tiên cao nhất)."""
    mx = int(settings.get("caption_max_chars") or 150)
    s = SYSTEM.replace("Tối đa 300 ký tự", f"Tối đa {mx} ký tự (tính cả dấu cách, xuống dòng)")
    g = (settings.get("caption_guide") or "").strip()
    gc = ((settings.get("caption_guide_by_channel") or {}).get(channel) or "").strip()
    if g or gc:
        s += ("\n\nHƯỚNG DẪN RIÊNG CỦA CHỦ KÊNH VỀ CAPTION (ưu tiên cao nhất; nếu khác quy tắc ở trên thì làm theo "
              "hướng dẫn này, nhưng vẫn giữ danh sách từ cấm):\n" + g
              + (f"\nRiêng kênh {channel}: {gc}" if gc else ""))
    return s


def _trim(text, mx):
    """AI viết quá dài (hơn 1,3 lần giới hạn) thì cắt ở cuối câu/dòng gần giới hạn nhất."""
    if len(text) <= mx * 1.3:
        return text
    cut = text[: int(mx * 1.2)]
    pos = max(cut.rfind("\n"), cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return (cut[: pos + 1] if pos > mx * 0.5 else cut.rstrip() + "…").strip()


def _b64(path):
    return base64.standard_b64encode(Path(path).read_bytes()).decode()


def _img(path) -> dict:
    """Khối ảnh gửi cho AI, ghi đúng định dạng thật của file (ảnh trưng bày TikTok hay là PNG dù đuôi .jpg)."""
    data = Path(path).read_bytes()
    if data.startswith(b"\x89PNG"):
        mt = "image/png"
    elif data.startswith(b"GIF8"):
        mt = "image/gif"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        mt = "image/webp"
    elif data.startswith(b"\xff\xd8"):
        mt = "image/jpeg"
    else:  # định dạng lạ (avif, heic...) -> đổi sang JPEG
        from PIL import Image
        buf = io.BytesIO()
        Image.open(io.BytesIO(data)).convert("RGB").save(buf, "JPEG", quality=88)
        data, mt = buf.getvalue(), "image/jpeg"
    return {"type": "image", "source": {"type": "base64", "media_type": mt,
                                        "data": base64.standard_b64encode(data).decode()}}


def _ref_image(item, channel, settings):
    """Ảnh mẫu: ảnh người dùng tải lên, nếu không có thì ảnh sản phẩm trong phòng trưng bày."""
    own = REF_DIR / f"{item['key']}.jpg"
    if own.exists():
        return own
    ids = prod.mapping(settings, channel).get(item["key"], {}).get("ids", [])
    for i in ids:
        f = SHOWCASE_DIR / slug(channel) / f"{i}.jpg"
        if f.exists():
            return f
    return None


FALLBACK_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5")  # Haiku không có model dự phòng


GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"


def _gemini_text(obj) -> str:
    """Lấy phần chữ trả lời trong kết quả Interactions API."""
    if isinstance(obj, dict):
        if isinstance(obj.get("output_text"), str):
            return obj["output_text"]
        if obj.get("type") == "thought":  # phần suy nghĩ của Gemini, không phải câu trả lời
            return ""
        for k in ("outputs", "output", "steps", "content", "parts"):
            if k in obj:
                t = _gemini_text(obj[k])
                if t:
                    return t
        if obj.get("type") in (None, "text") and isinstance(obj.get("text"), str):
            return obj["text"]
        return ""
    if isinstance(obj, list):
        return "".join(t for t in (_gemini_text(x) for x in obj) if t)
    return ""


def _gemini(content, schema, settings, model, system=SYSTEM, tries=6, timeout=180) -> dict:
    """Gọi Gemini (Google). Gói miễn phí giới hạn lượt/phút, lượt/ngày -> tự chờ khi bị giới hạn theo phút."""
    import requests
    parts = []
    for b in content:
        if b["type"] == "text":
            parts.append({"type": "text", "text": b["text"]})
        else:
            parts.append({"type": "image", "data": b["source"]["data"], "mime_type": b["source"]["media_type"]})
    body = {"model": model, "system_instruction": system, "input": parts, "store": False,
            "response_format": {"type": "text", "mime_type": "application/json",
                                "schema": {k: v for k, v in schema.items() if k != "additionalProperties"}},
            "generation_config": {"thinking_level": "low"}}
    headers = {"x-goog-api-key": ai_key(settings, model), "Content-Type": "application/json",
               "Api-Revision": "2026-05-20"}
    last = ""
    for attempt in range(tries):
        r = requests.post(GEMINI_URL, json=body, headers=headers, timeout=timeout)
        last = f"{r.status_code}: {r.text[:300]}"
        if r.status_code == 400 and "thinking" in r.text.lower() and "generation_config" in body:
            body.pop("generation_config")  # model không nhận mức suy nghĩ -> bỏ đi rồi gửi lại
            continue
        if r.status_code == 429:
            if "perday" in r.text.lower().replace("_", "").replace(" ", ""):
                raise RuntimeError("Gemini đã HẾT LƯỢT MIỄN PHÍ hôm nay (sau 14-15 giờ chiều giờ VN mới có lại)")
            if attempt < tries - 1:
                time.sleep(min(60, 20 * (attempt + 1)))  # giới hạn theo phút -> chờ rồi thử lại
            continue
        if r.status_code >= 500:
            if attempt < tries - 1:
                time.sleep(10 * (attempt + 1))
            continue
        if r.status_code in (401, 403):
            raise RuntimeError("Gemini API key sai hoặc chưa bật (vào ⚙️ Cài đặt kiểm tra lại key)")
        if r.status_code != 200:
            raise RuntimeError(f"Gemini báo lỗi {last}")
        txt = _gemini_text(r.json()).strip()
        if txt.startswith("```"):
            txt = txt.strip("`").removeprefix("json").strip()
        if not txt:
            raise RuntimeError("Gemini không trả lời (có thể bị chặn nội dung)")
        return json.loads(txt)
    raise RuntimeError(f"Gemini đang quá tải hoặc vượt giới hạn mỗi phút, thử lại sau ({last[:120]})")


OPENAI_URL = "https://api.openai.com/v1"


def _schema_gpt(x):
    """OpenAI đòi mọi object phải khai đủ «required» và cấm trường lạ."""
    if isinstance(x, list):
        return [_schema_gpt(v) for v in x]
    if not isinstance(x, dict):
        return x
    x = {k: _schema_gpt(v) for k, v in x.items()}
    if x.get("type") == "object" and isinstance(x.get("properties"), dict):
        x.update(required=list(x["properties"]), additionalProperties=False)
    return x


def _loi_gpt(r) -> str:
    """Lỗi OpenAI -> câu dễ hiểu."""
    try:
        e = r.json().get("error") or {}
    except ValueError:
        e = {}
    ma = f"{e.get('code') or ''} {e.get('type') or ''}"
    if r.status_code == 401:
        return "OpenAI API key sai hoặc đã bị xoá (vào Cài đặt kiểm tra lại key)"
    if "insufficient_quota" in ma or "billing" in ma:
        return "Tài khoản OpenAI API hết tiền hoặc chưa nạp (nạp ở platform.openai.com, mục Billing; gói ChatGPT Plus không tính vào đây)"
    if r.status_code in (403, 404):
        return "Key OpenAI này chưa được dùng model đã chọn, bác chọn mức AI khác hoặc kiểm tra quyền của key"
    return f"OpenAI báo lỗi {r.status_code}: {str(e.get('message') or r.text)[:200]}"


def thu_key_gpt(key) -> str:
    """Kiểm tra OpenAI API key (không tốn tiền). Trả về lỗi, rỗng là key dùng được."""
    import requests
    try:
        r = requests.get(OPENAI_URL + "/models", headers={"Authorization": f"Bearer {key}"}, timeout=20)
    except requests.RequestException:
        return "Không kết nối được OpenAI, bác kiểm tra mạng"
    return "" if r.status_code == 200 else _loi_gpt(r)


def _gpt(content, schema, settings, model, system=SYSTEM, tries=4, timeout=180) -> dict:
    """Gọi ChatGPT (OpenAI Responses API)."""
    import requests
    parts = []
    for b in content:
        if b["type"] == "text":
            parts.append({"type": "input_text", "text": b["text"]})
        else:
            parts.append({"type": "input_image", "detail": "auto",
                          "image_url": f"data:{b['source']['media_type']};base64,{b['source']['data']}"})
    body = {"model": model, "instructions": system, "input": [{"role": "user", "content": parts}], "store": False,
            "reasoning": {"effort": "low"}, "max_output_tokens": 16000,
            "text": {"format": {"type": "json_schema", "name": "ket_qua", "strict": True, "schema": _schema_gpt(schema)}}}
    last = ""
    for attempt in range(tries):
        try:
            r = requests.post(OPENAI_URL + "/responses", json=body, timeout=timeout,
                              headers={"Authorization": f"Bearer {ai_key(settings, model)}"})
        except requests.RequestException as e:
            last = f"Không kết nối được OpenAI ({type(e).__name__})"
        else:
            if r.status_code == 200:
                d = r.json()
                khoi = [c for o in d.get("output") or [] if o.get("type") == "message" for c in o.get("content") or []]
                if any(c.get("type") == "refusal" for c in khoi):
                    raise RuntimeError("ChatGPT từ chối xử lý nội dung này")
                txt = "".join(c.get("text") or "" for c in khoi if c.get("type") == "output_text")
                if d.get("status") != "completed" or not txt:
                    raise RuntimeError("ChatGPT trả lời chưa trọn, bác bấm làm lại")
                return json.loads(txt)
            last = _loi_gpt(r)
            if r.status_code not in (408, 409, 429) and r.status_code < 500 or "hết tiền" in last:
                raise RuntimeError(last)
        if attempt < tries - 1:
            time.sleep(8 * (attempt + 1))
    raise RuntimeError(last)


def _claude(content, schema, settings, model, system=SYSTEM) -> dict:
    """Gọi AI trả phí: model GPT thì sang OpenAI, còn lại là Claude (mọi nơi trong app: Gemini -> _gemini, khác -> hàm này)."""
    if str(model).startswith("gpt"):
        return _gpt(content, schema, settings, model, system)
    import anthropic
    client = anthropic.Anthropic(api_key=ai_key(settings, model) or None)
    kwargs = dict(model=model, max_tokens=16000, system=system,
                  output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
                  messages=[{"role": "user", "content": content}])
    resp = None
    if model in FALLBACK_MODELS:
        try:
            # fallbacks="default": model chính từ chối thì máy chủ tự chạy lại bằng model dự phòng
            resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                                               **kwargs)
        except (TypeError, anthropic.BadRequestError):
            resp = None
    if resp is None:
        resp = client.messages.create(**kwargs)
    if resp.stop_reason == "refusal":
        raise RuntimeError("AI từ chối xử lý video này")
    return json.loads(next(b.text for b in resp.content if b.type == "text"))


GOC_VIET = [  # mỗi video 1 góc khác nhau để caption không bị lặp
    "hỏi thẳng nỗi lo của bác (dạng câu hỏi)", "kể 1 cảnh thật ngoài vườn vừa gặp", "mẹo nhanh 1 câu",
    "cảnh báo 1 sai lầm hay gặp", "so sánh trước và sau khi dùng (không bịa số)", "nói về thời điểm nên dùng",
    "lời bác nông dân khác hỏi em", "gợi tò mò: bí quyết của vườn bên cạnh", "nhắc mùa vụ / thời tiết hiện tại",
    "cách pha / cách dùng đơn giản", "chia sẻ kinh nghiệm cá nhân của em",
]


def _recent_captions(channel, n=8) -> list:
    """Câu mở đầu các caption gần đây của kênh (để AI tránh viết lặp)."""
    try:
        from . import db
        js = sorted(db.list_jobs(None, "tiktok", channel), key=lambda j: j.get("updated_at") or "", reverse=True)
        out = []
        for j in js:
            c = (j.get("caption") or "").strip().split("\n")[0][:90]
            if c and c not in out:
                out.append(c)
            if len(out) >= n:
                break
        return out
    except Exception:
        return []


def _ai(frames, video_name, channel, settings, model, known_item=None, nhac_dau=False):
    items = settings.get("items", [])
    keys = [it["key"] for it in items] + ["none"]
    content = []
    # Phần cố định (danh sách + ảnh mẫu) đặt trước để dùng bộ nhớ đệm, giảm tiền cho các video sau
    lines = ["Danh sách sản phẩm cần nhận diện:"]
    from . import nhan_dien as _nd
    for it in items:
        tt = _nd.thong_tin(settings, it["key"])
        lines.append(f"- key={it['key']}: {it['name']}. Đặc điểm: {it.get('hints', '')}"
                     + (f"\n  Thông tin sản phẩm (dùng khi viết caption, không bịa thêm): {tt[:400]}" if tt else ""))
    content.append({"type": "text", "text": "\n".join(lines)})
    for it in items:
        ref = _ref_image(it, channel, settings)
        if ref:
            try:
                blk = _img(ref)
            except Exception:
                continue  # ảnh mẫu hỏng thì bỏ qua, không làm hỏng cả lần phân tích
            content.append({"type": "text", "text": f"Ảnh mẫu của key={it['key']} ({it['name']}):"})
            content.append(blk)
    content[-1]["cache_control"] = {"type": "ephemeral"}

    import random as _rnd
    goc = _rnd.choice(GOC_VIET)
    gan_day = _recent_captions(channel)
    content.append({"type": "text", "text": (
        f"Góc viết cho video này: {goc}."
        + ("\nCaption gần đây của kênh (KHÔNG lặp lại câu mở đầu / ý / cách kể):\n- " + "\n- ".join(gan_day)
           if gan_day else ""))})
    content.append({"type": "text", "text": f"VIDEO CẦN XỬ LÝ: {video_name}. Các khung hình:"})
    if known_item is not None:  # chỉ viết lại caption: sản phẩm chủ kênh đã xác nhận
        it = next((x for x in items if x["key"] == known_item), None)
        content.append({"type": "text", "text": (
            f"Chủ kênh ĐÃ XÁC NHẬN sản phẩm trong video là {it['name']} → product_key = {known_item}, "
            f"caption phải nói đúng về sản phẩm này." if it else
            "Chủ kênh đã xác nhận video này KHÔNG gắn sản phẩm (video kiến thức) → product_key = none.")})
    for i, f in enumerate(frames):
        content.append({"type": "text", "text": f"Khung {i}:"})
        content.append(_img(f["thumb"]))
    tags = cap.parse_tags(settings.get("default_hashtags", ""))
    content.append({"type": "text", "text": "Hashtag bắt buộc phải có: " + ", ".join(tags) if tags else
                    "Trả lời theo đúng định dạng."})
    content.append({"type": "text", "text": "tiktok_caption và evidence phải viết tiếng Việt CÓ DẤU đầy đủ, đúng chính tả (chỉ hashtag mới không dấu)."
                    + (" Lần trước bạn viết thiếu dấu, lần này viết lại cho đúng." if nhac_dau else "")})

    schema = {
        "type": "object",
        "properties": {
            "product_key": {"type": "string", "enum": keys},
            "confidence": {"type": "integer"},
            "best_frame": {"type": "integer"},
            "evidence": {"type": "string"},
            "tiktok_caption": {"type": "string"},
            "hashtags": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["product_key", "confidence", "best_frame", "evidence", "tiktok_caption", "hashtags"],
        "additionalProperties": False,
    }
    if str(model).startswith("gemini"):
        data = _gemini(content, schema, settings, model, _system(settings, channel))
    else:
        data = _claude(content, schema, settings, model, _system(settings, channel))
    key = data["product_key"] if data["product_key"] != "none" else ""
    text, tail = cap.split_tail_tags(data["tiktok_caption"])  # AI lỡ viết hashtag cuối caption -> dời sang ô Hashtag
    data["tiktok_caption"] = text
    hashtags = []
    for t in tags + tail + data.get("hashtags", []):
        t = cap.clean_tag(t)
        if t and t not in hashtags and (t in tags or t not in cap.TAG_XU_HUONG):  # video bán hàng: không gắn xh, trend
            hashtags.append(t)
    return {"item_key": key, "confidence": max(0, min(100, int(data["confidence"]))),
            "best": max(0, min(len(frames) - 1, int(data["best_frame"]))),
            "note": "AI: " + data.get("evidence", ""), "caption": _trim(data["tiktok_caption"].strip(), int(settings.get("caption_max_chars") or 150)),
            "hashtags": hashtags[:8]}


KIEN_THUC = """Bạn viết mô tả (caption) TikTok cho video CHIA SẺ KIẾN THỨC, chuyện lạ, chuyện vui. Video này KHÔNG bán hàng.

CÁCH VIẾT:
1. Nói ĐÚNG chủ đề của video. Tên file là chủ đề chính, khung hình để hiểu thêm. Video về cá, muỗi, gà thì nói về cá, muỗi, gà; tuyệt đối không lái sang bón phân, chăm cây, mùa vụ nếu video không nói tới.
2. 1-2 câu ngắn, tổng cộng 40-{mx} ký tự. Câu đầu gây tò mò: câu hỏi hoặc điều bất ngờ có trong video. Câu sau (nếu có) gợi người xem coi tới cuối hoặc hỏi ý kiến họ. Không nói luôn đáp án.
3. Giọng miền Nam tự nhiên, gọi người xem là "bác" hoặc "các bác". Không dùng từ tiếng Anh.
4. TIẾNG VIỆT CÓ DẤU ĐẦY ĐỦ, đúng chính tả. Viết xong đọc lại từng chữ, sai thì sửa.
5. KHÔNG dùng emoji, biểu tượng, mũi tên. KHÔNG viết hashtag trong mô tả.
6. KHÔNG nhắc sản phẩm, giá, giỏ hàng, mua bán, phân bón, thuốc. Không bịa số liệu hay kiến thức không có trong video.
7. Không lặp câu mở đầu, kiểu câu của các mô tả gần đây.

HASHTAG (không dấu, viết liền): {luat_tag}
{luat_loai}"""

_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2190-\u21FF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u20E3]+")


def mat_dau(text) -> bool:
    """Câu tiếng Việt bị viết không dấu? Câu bình thường quá nửa số chữ có dấu; dưới 1/4 là AI viết mất dấu."""
    tu = re.findall(r"[^\W\d_]+", text or "")
    return len(tu) >= 4 and sum(not t.isascii() for t in tu) < len(tu) / 4


def bo_emoji(text) -> str:
    dong = [re.sub(r"[ \t]{2,}", " ", _EMOJI.sub(" ", d)).strip() for d in (text or "").split("\n")]
    return re.sub(r" +([?!.,…])", r"\1", "\n".join(d for d in dong if d))


def ten_chu_de(video_path) -> str:
    """Chủ đề lấy từ tên file («04. Tại sao cá ngừ không ngủ.mp4»). Tên file không phải câu có nghĩa thì ''."""
    t = re.sub(r"^\s*\d+\s*[.)_-]+\s*", "", Path(video_path).stem).replace("_", " ").strip()
    return t[:1].upper() + t[1:] if len(t.split()) >= 4 and not mat_dau(t) else ""


def viet_kien_thuc(frames, video_path, channel, settings, model) -> dict:
    """Mô tả + hashtag cho video không gắn sản phẩm. Không dùng lời dặn bán hàng chung; lời dặn riêng của kênh vẫn theo."""
    mx = int(settings.get("caption_max_chars") or 150)
    system = KIEN_THUC.replace("{mx}", str(mx)).replace("{luat_tag}", cap.LUAT_TAG).replace("{luat_loai}", cap.LUAT_LOAI)
    gc = ((settings.get("caption_guide_by_channel") or {}).get(channel) or "").strip()
    if gc:
        system += f"\n\nLỜI DẶN RIÊNG CỦA KÊNH {channel} (ưu tiên hơn các ý trên):\n{gc}"
    gan = [bo_emoji(c) for c in _recent_captions(channel)]
    content = [{"type": "text", "text": f"TÊN FILE (chủ đề video): {Path(video_path).stem}\n"
                + ("Mô tả gần đây của kênh, đừng viết giống:\n- " + "\n- ".join(gan) if gan else "")}]
    for f in frames[::2]:
        content.append(_img(f["thumb"]))
    schema = {"type": "object", "properties": {"caption": {"type": "string"}, "hashtags": {"type": "array", "items": {"type": "string"}},
                                                  "nong_nghiep": {"type": "boolean"}},
              "required": ["caption", "hashtags", "nong_nghiep"], "additionalProperties": False}
    goi = _gemini if str(model).startswith("gemini") else _claude
    for lan in range(3):
        data = goi(content, schema, settings, model, system)
        text, tail = cap.split_tail_tags(data["caption"])
        text = text if gc else bo_emoji(text)
        if text and not mat_dau(text):
            break
        content.append({"type": "text", "text": "Lần trước bạn viết THIẾU DẤU tiếng Việt. Viết lại, mọi chữ phải có dấu đầy đủ."})
    else:
        raise RuntimeError("AI viết thiếu dấu 3 lần")
    return {"caption": _trim(text, mx),
            "hashtags": cap.ghep_tag(list(data.get("hashtags") or []) + tail, "tiktok", nong=bool(data.get("nong_nghiep")))}


def tag_lai(job, settings, model, co_dinh=(), nen_tang="tiktok") -> str:
    """AI chọn lại riêng hashtag theo tên file + tiêu đề + mô tả đã có (nội dung khác giữ nguyên)."""
    system = f"Bạn chọn hashtag tiếng Việt cho 1 video ngắn. Đọc tên file, tiêu đề, mô tả để xác định video nói về cái gì, thuộc thể loại nào.\nhashtags: {cap.LUAT_TAG}\n{cap.LUAT_LOAI}"
    nd = [{"type": "text", "text": f"Tên file: {Path(job['video_path']).stem}\nTiêu đề: {job.get('cart_name') or ''}\nMô tả: {job.get('caption') or ''}"}]
    for f in sorted((WORK_DIR / str(job["id"])).glob("f[0-9].jpg"))[::3]:
        nd.append(_img(str(f)))
    schema = {"type": "object", "properties": {"hashtags": {"type": "array", "items": {"type": "string"}}, "nong_nghiep": {"type": "boolean"},
                                               "ban_hang": {"type": "boolean"}},
              "required": ["hashtags", "nong_nghiep", "ban_hang"], "additionalProperties": False}
    d = (_gemini if str(model).startswith("gemini") else _claude)(nd, schema, settings, model, system)
    ngang = False
    if nen_tang == "youtube":
        try:
            from .video_utils import la_ngang
            ngang = la_ngang(job["video_path"])
        except Exception:
            pass
    return ", ".join(cap.ghep_tag(d.get("hashtags") or [], nen_tang, co_dinh, nong=bool(d.get("nong_nghiep")),
                                  ban_hang=bool(d.get("ban_hang")), ngang=ngang))


def _kien_thuc_du_phong(video_path) -> dict:
    """Không có AI: lấy tên file làm mô tả (tên file là câu có nghĩa). Không được thì {}."""
    t = ten_chu_de(video_path)
    if not t:
        return {}
    hoi = re.search(r"\b(sao|gì|nào|không|ai|đâu)\b", t.lower())
    return {"caption": t + ("?" if hoi and t[-1] not in "?!." else ""), "hashtags": cap.ghep_tag(["kienthucthuvi", "khampha"], "tiktok")}


def _cau_dau(info: str) -> str:
    """Câu công dụng ngắn từ thông tin sản phẩm (cho caption mẫu khi không dùng AI)."""
    import re as _re
    m = _re.search(r"Công dụng:?\s*([^.]+)", info or "")
    if m:
        return m.group(1).strip()[:120]
    return (_re.split(r"(?<=[.!])\s", (info or "").strip())[0] if info else "")[:120]


def _by_filename(video_path, settings):
    name = norm(Path(video_path).stem)
    compact = name.replace(" ", "")
    best, best_hits = "", []
    for it in settings.get("items", []):
        hits = [k for k in (norm(x) for x in (it.get("keywords") or "").split(","))
                if len(k) >= 2 and (k in name or k.replace(" ", "") in compact)]
        if len(hits) > len(best_hits):  # khớp nhiều từ khoá nhất (vd "đạm cá" + "5 lít")
            best, best_hits = it["key"], hits
    if best:
        return best, f"Theo tên file (có chữ «{', '.join(best_hits)}»)"
    return "", "Không dùng AI, tên file không có từ khoá sản phẩm"


def _item_from_text(text, settings) -> tuple:
    """Sản phẩm được nhắc trong 1 câu (vd lời giải thích của AI): khớp nhiều từ khoá nhất, cần >= 1 từ khoá tên
    (không tính dung tích). Trả (key, lý do) hoặc ('', '')."""
    t = norm(text or "")
    if not t:
        return "", ""
    best, best_n = "", 0
    for it in settings.get("items", []):
        kws = [norm(k) for k in (it.get("keywords") or "").split(",") if len(k.strip()) >= 2]
        ten = [k for k in kws if not re.fullmatch(r"[\d ]+(l|lit|ml|kg|g|gr)", k)]
        if not any(k in t for k in ten) and norm(it["name"]) not in t:
            continue
        n = sum(1 for k in kws if k in t) + (2 if norm(it["name"]) in t else 0)
        if n > best_n:
            best, best_n = it["key"], n
    return (best, "lời giải thích của AI") if best else ("", "")


def analyze(job_id, video_path, channel, settings, model, caption_only=False, known_item="", chac_item="") -> dict:
    """chac_item: sản phẩm đã biết chắc (video tự dựng ở Edit Video, chế độ tự động) -> AI chỉ viết caption."""
    """Trả về dict để cập nhật vào job. caption_only: chỉ viết lại caption cho sản phẩm đã xác nhận."""
    work = WORK_DIR / str(job_id)
    work.mkdir(parents=True, exist_ok=True)
    frames = []
    for i, t in enumerate(frame_times(video_path, N_FRAMES)):
        out = work / f"f{i}.jpg"
        if export_frame(video_path, t, str(out), width=448):
            frames.append({"t": t, "thumb": str(out)})
    if not frames:
        raise RuntimeError("Không đọc được video (file hỏng hoặc định dạng lạ)")

    error = ""
    res = None
    ocr = None  # đọc chữ trên nhãn: miễn phí, chạy trên máy
    if not caption_only:
        from . import nhan_dien as nd
        if nd.co_ocr():
            try:
                kh = nd.khung_ocr(video_path, work)
                ocr = nd.doan(settings, [p for _, p in kh])
                if ocr.get("best") is not None:  # khung đọc rõ nhãn nhất -> khung gần nhất trong 10 khung
                    tb = kh[ocr["best"]][0]
                    ocr["best"] = min(range(len(frames)), key=lambda i: abs(frames[i]["t"] - tb))
                for _, p_ in kh:
                    p_.unlink(missing_ok=True)
            except Exception as e:
                ocr = {"item": "", "conf": 0, "best": None, "why": f"máy đọc chữ lỗi: {str(e)[:80]}"}
    sure = (ocr or {}).get("item") if (ocr or {}).get("conf", 0) >= 90 else ""  # đọc rõ nhãn ở 2 khung trở lên
    if chac_item:  # video tự dựng: biết chắc sản phẩm
        ocr = {**(ocr or {}), "item": chac_item, "conf": 100, "why": "video tự dựng ở Edit Video",
               "best": (ocr or {}).get("best")}
        sure = chac_item
    kt = caption_only and not known_item  # viết lại mô tả cho video đã biết là không gắn sản phẩm
    if kt:
        res = {"item_key": "", "confidence": 100, "best": len(frames) // 2, "note": "Video kiến thức, không gắn sản phẩm",
               "caption": "", "hashtags": []}
    elif model and model != "khong_ai" and ai_key(settings, model):
        try:
            res = _ai(frames, Path(video_path).name, channel, settings, model,
                      known_item=(known_item or "") if caption_only else (sure or None))
            if mat_dau(res["caption"]):  # AI viết không dấu -> viết lại 1 lần
                r2 = _ai(frames, Path(video_path).name, channel, settings, model, known_item=res["item_key"], nhac_dau=True)
                if not mat_dau(r2["caption"]):
                    res.update(caption=r2["caption"], hashtags=r2["hashtags"])
            if sure:
                res["item_key"], res["confidence"] = sure, max(int(res.get("confidence") or 0), ocr["conf"])
                res["note"] = f"Máy đọc nhãn: {ocr['why']}. " + res.get("note", "")
            elif not res.get("item_key"):
                # AI trả "không có sản phẩm" nhưng lời giải thích lại nói ra tên sản phẩm (Gemini Flash-Lite hay bị)
                # hoặc máy đọc nhãn thấy sản phẩm -> lấy theo đó
                k2, why2 = _item_from_text(res.get("note", ""), settings)
                if not k2 and (ocr or {}).get("item"):
                    k2, why2 = ocr["item"], f"máy đọc nhãn: {ocr['why']}"
                if k2:
                    res["item_key"], res["confidence"] = k2, max(int(res.get("confidence") or 0), 70)
                    res["note"] = f"Nhận theo {why2}. " + res.get("note", "")
        except Exception as e:
            error = f"AI lỗi ({type(e).__name__}: {str(e)[:120]}) → dùng cách dự phòng. "
    if res is None and ocr and ocr.get("item") and not _by_filename(video_path, settings)[0]:
        # không dùng AI / AI lỗi, tên file không có tên sản phẩm: dùng chữ đọc được trên nhãn
        item = next((it for it in settings["items"] if it["key"] == ocr["item"]), None)
        tags = cap.parse_tags(settings.get("default_hashtags", ""))
        info = nd.thong_tin(settings, ocr["item"])
        note_ = _cau_dau(info)
        if item and norm(note_).startswith(norm(item["name"])):  # bỏ tên sản phẩm lặp ở đầu câu
            note_ = note_[len(item["name"]):].lstrip(" ,:.-").strip()
        tpl = cap.template_caption("Khác", {"name": item["name"], "note": note_} if item else None, "", tags)
        res = {"item_key": ocr["item"], "confidence": ocr["conf"],
               "best": ocr["best"] if ocr.get("best") is not None else len(frames) // 2,
               "note": error + f"Máy đọc nhãn: {ocr['why']}", "caption": tpl["tiktok"], "hashtags": tpl["hashtags"]}
    if res is None:
        key, why = _by_filename(video_path, settings)
        item = next((it for it in settings["items"] if it["key"] == key), None)
        tags = cap.parse_tags(settings.get("default_hashtags", ""))
        tpl = cap.template_caption("Khác", {"name": item["name"], "note": ""} if item else None, "", tags)
        res = {"item_key": key, "confidence": 40 if key else 30,
               "best": (ocr or {}).get("best") if (ocr or {}).get("best") is not None else len(frames) // 2,
               "note": error + why, "caption": tpl["tiktok"], "hashtags": tpl["hashtags"]}

    if not res.get("item_key"):  # video kiến thức: viết riêng, không theo lời dặn bán hàng
        moi = {}
        if model and model != "khong_ai" and ai_key(settings, model):
            try:
                moi = viet_kien_thuc(frames, video_path, channel, settings, model)
            except Exception as e:
                if kt:
                    raise  # viết lại mà lỗi thì giữ mô tả cũ
                res["note"] += f" | AI viết mô tả kiến thức lỗi: {str(e)[:100]}"
        moi = moi or _kien_thuc_du_phong(video_path)
        if kt and not moi:
            raise RuntimeError("Chưa bật AI và tên file không có chủ đề, bác gõ tay mô tả giúp em")
        res.update(moi)

    if caption_only:
        warn = cap.check_policy(res["caption"])
        return {"caption": res["caption"], "hashtags": ", ".join(res["hashtags"]),
                "ai_note": "✍️ Đã viết lại caption. " + res["note"]
                + (f" | ⚠️ Có từ dễ bị bóp: {', '.join(warn)}" if warn else "")}
    res["best"] = bo_mui_ten(frames, res["best"], settings)
    cover = work / "cover.jpg"
    export_frame(video_path, frames[res["best"]]["t"], str(cover), width=1080)
    _keep_ai(cover)
    products, cart = prod.resolve(settings, channel, res["item_key"])
    warn = cap.check_policy(res["caption"])
    note = res["note"] + (f" | ⚠️ Có từ dễ bị bóp: {', '.join(warn)}" if warn else "")
    return {"item_key": res["item_key"], "confidence": res["confidence"], "ai_note": note,
            "caption": res["caption"], "hashtags": ", ".join(res["hashtags"]), "frames": frames,
            "cover_path": str(cover), "products": products, "cart_name": cart}


def co_mui_ten(path) -> bool:
    """Khung hình có dính nhãn dán mũi tên đỏ (hay đặt ở góc dưới bên trái, vùng phụ đề) không.
    Đo tỉ lệ điểm đỏ rực ở vùng dưới khung: ảnh có mũi tên ~2%, ảnh sạch ~0%."""
    try:
        import numpy as np
        from PIL import Image
        a = np.asarray(Image.open(path).convert("RGB").resize((224, 398))).astype(int)
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        m = (r > 170) & (g < 80) & (b < 80) & (r - g > 120)
        h = m.shape[0]
        return float(m[int(h * .68):int(h * .92)].mean()) * 100 > 0.5
    except Exception:
        return False


def bo_mui_ten(frames, best, settings) -> int:
    """Luật nhớ trong app: không lấy khung dính mũi tên đỏ làm ảnh bìa -> lấy khung sạch gần nhất."""
    if not (settings or {}).get("bia_tranh_mui_ten", True) or not frames:
        return best
    if not co_mui_ten(frames[best]["thumb"]):
        return best
    sach = [i for i, f in enumerate(frames) if not co_mui_ten(f["thumb"])]
    return min(sach, key=lambda i: abs(i - best)) if sach else best


def _keep_ai(cover):
    """Lưu riêng ảnh bìa AI chọn (cover_ai.jpg) để bác lỡ đổi bìa vẫn trả về được."""
    try:
        import shutil
        shutil.copyfile(cover, Path(cover).with_name("cover_ai.jpg"))
    except Exception:
        pass


def ai_cover(job) -> str:
    """Ảnh bìa AI chọn (khung thấy rõ sản phẩm nhất) của video. '' nếu chưa có."""
    d = WORK_DIR / str(job["id"])
    for n in ("cover_ai.jpg", "cover.jpg"):
        if (d / n).exists():
            return str(d / n)
    return ""


def set_cover(job, frame_index) -> str:
    """Người dùng chọn khung khác làm ảnh bìa (lưu file riêng, không đè ảnh AI chọn)."""
    f = job["frames"][frame_index]
    d = WORK_DIR / str(job["id"])
    if (d / "cover.jpg").exists() and not (d / "cover_ai.jpg").exists():
        _keep_ai(d / "cover.jpg")
    cover = d / f"cover_khung_{frame_index}.jpg"
    for old in d.glob("cover_khung_*.jpg"):
        old.unlink(missing_ok=True)
    export_frame(job["video_path"], f["t"], str(cover), width=1080)
    return str(cover)


# ======================= Facebook: video chia sẻ kiến thức (chưa gắn sản phẩm) =======================
FB_SYSTEM = """Bạn viết caption cho Reels của trang Facebook «{page}». Mục tiêu: người xem dừng lại xem hết, bình luận, và bấm theo dõi trang.

Bạn được xem các khung hình đánh số của 1 video. Trong video có phụ đề tiếng Việt: đọc kỹ phụ đề để hiểu đúng nội dung.
Trang đăng NHIỀU LOẠI nội dung (kiến thức, chuyện lạ, hoạt hình, giải trí, mẹo làm vườn...). Dựa vào tên file, chữ trên hình và khung hình để xác định video thuộc loại nào, rồi viết ĐÚNG chủ đề đó. Video về cá, muỗi, củ hành thì nói về cá, muỗi, củ hành; không lái sang làm vườn, bón phân, không gọi là «mẹo» nếu video không phải mẹo.

Viết:
1. caption:
   - Giọng miền Nam, gần gũi, xưng "em", gọi người xem là "bác". Câu ngắn, dễ hiểu. Không dùng từ tiếng Anh.
   - Dòng 1: câu móc dưới 80 ký tự, gây tò mò, đúng loại nội dung (vd mẹo vườn: "Tỉa ngọn ớt sai lúc này là mất cả lứa trái"; chuyện lạ: "Con cá này bơi cả đời không dám dừng"), có thể 1 emoji.
   - 1-3 dòng thân: ý chính trong video, đúng những gì thấy/đọc được. Không bịa số liệu, liều lượng, giống cây.
   - Dòng cuối: hỏi 1 câu hợp nội dung video để người xem bình luận, rồi mời theo dõi trang (vd "Theo dõi trang để xem thêm mỗi ngày nha").
   - Tối đa {mx} ký tự, không chứa hashtag.
   - Cấm dùng: tốt nhất, số 1, 100%, cam kết, thần kỳ, chữa khỏi, vĩnh viễn, rẻ nhất, duy nhất, diệt sạch, trị dứt điểm. Không hứa năng suất bằng con số.
2. title: tên ngắn của video 3-8 chữ (vd "Mẹo tỉa ngọn ớt"), để chủ trang dễ nhận ra.
3. best_frame: số thứ tự khung hình đẹp, rõ nội dung nhất.
4. hashtags: tiếng Việt không dấu, viết liền, chữ thường, không có dấu #. {luat_tag}
5. {luat_loai}"""

NEN_TANG_MO = {  # đổi câu mở đầu + câu mời cuối cho đúng nền tảng
    "youtube": ("Bạn viết mô tả cho video YouTube Shorts của kênh «{page}». Mục tiêu: người xem xem hết, bình luận, và bấm đăng ký kênh.",
                "Theo dõi trang để xem thêm mỗi ngày nha", "Bấm đăng ký kênh để xem thêm mỗi ngày nha", "theo dõi trang", "đăng ký kênh"),
    "shopee": ("Bạn viết chú thích cho Shopee Video của shop «{page}». Mục tiêu: người xem xem hết, bình luận, và bấm theo dõi shop.",
               "Theo dõi trang để xem thêm mỗi ngày nha", "Theo dõi shop để xem thêm mỗi ngày nha", "theo dõi trang", "theo dõi shop"),
}


def _fb_system(settings, page, nen_tang="facebook", pg=None) -> str:
    if pg is None:
        pg = next((p for p in settings.get("facebook_pages", []) if p.get("name") == page), {}) or {}
    mx = int(pg.get("caption_max") or settings.get("fb_caption_max_chars") or 350)
    s = FB_SYSTEM
    if nen_tang in NEN_TANG_MO:
        mo, c1, c2, c3, c4 = NEN_TANG_MO[nen_tang]
        s = mo + s[s.index("\n"):]
        s = s.replace(c1, c2).replace(c3, c4)
    s = s.replace("{page}", page).replace("{mx}", str(mx)).replace("{luat_tag}", cap.LUAT_TAG).replace("{luat_loai}", cap.LUAT_LOAI)
    if mx <= 160:  # caption ngắn: bỏ khuôn 3 phần, chỉ 1-2 câu
        a = s.index("   - Dòng 1:")
        b = s.index("   - Tối đa")
        s = s[:a] + ("   - CHỈ 1-2 câu ngắn trên 1 dòng: nói ý chính hoặc đặt câu hỏi gây tò mò mà lời giải nằm "
                     "trong video. Không thêm câu mời theo dõi, không giải thích dài. Có thể 1 emoji.\n") + s[b:]
        s = s.replace(f"Tối đa {mx} ký tự", f"TUYỆT ĐỐI không quá {mx} ký tự")
    g = (pg.get("caption_guide") or "").strip()
    if g:
        s += ("\n\nHƯỚNG DẪN RIÊNG CỦA CHỦ TRANG (ưu tiên cao nhất, nhưng vẫn giữ danh sách từ cấm):\n" + g)
    return s, mx


def _trim_fb(text, mx):
    """Facebook: vượt giới hạn quá 10% thì cắt ở cuối câu gần nhất (không thì cắt chữ + '…')."""
    if len(text) <= mx * 1.1:
        return text
    cut = text[:mx]
    pos = max(cut.rfind("\n"), cut.rfind(". "), cut.rfind("! "), cut.rfind("? "), cut.rfind("?"))
    return (cut[: pos + 1] if pos > mx * 0.4 else cut.rstrip(" ,.") + "…").strip()


def analyze_fb(job_id, video_path, page, settings, model, nen_tang="facebook", fixed=None, pg=None, luat_tieu_de="") -> dict:
    """Video Facebook: AI xem khung hình + phụ đề -> caption, tên ngắn, khung bìa, hashtag.
    luat_tieu_de: có thì AI viết thêm tiêu đề gây tò mò theo luật này (trả về ở khoá tieu_de)."""
    work = WORK_DIR / str(job_id)
    work.mkdir(parents=True, exist_ok=True)
    frames = []
    for i, t in enumerate(frame_times(video_path, 8)):
        out = work / f"f{i}.jpg"
        if export_frame(video_path, t, str(out), width=448):
            frames.append({"t": t, "thumb": str(out)})
    if not frames:
        raise RuntimeError("Không đọc được video (file hỏng hoặc định dạng lạ)")
    if pg is None:
        pg = next((p for p in settings.get("facebook_pages", []) if p.get("name") == page), {}) or {}
    if fixed is None:
        fixed = cap.tag_luon_gan(pg.get("hashtags"))
    ngang = False
    if nen_tang == "youtube":
        try:
            from .video_utils import la_ngang
            ngang = la_ngang(video_path)
        except Exception:
            pass
    system, mx = _fb_system(settings, page, nen_tang, pg)
    if luat_tieu_de:
        system += "\n\nVIẾT THÊM TRƯỜNG «tieu_de» (khác trường title):\n" + luat_tieu_de
    res, note = None, ""
    if model and model != "khong_ai" and ai_key(settings, model):
        content = [{"type": "text", "text": f"VIDEO: {Path(video_path).name}. Các khung hình:"}]
        for i, f in enumerate(frames):
            content.append({"type": "text", "text": f"Khung {i}:"})
            content.append(_img(f["thumb"]))
        content.append({"type": "text", "text": "Trả lời theo đúng định dạng."})
        schema = {"type": "object", "properties": {
            "caption": {"type": "string"}, "title": {"type": "string"}, "best_frame": {"type": "integer"},
            "hashtags": {"type": "array", "items": {"type": "string"}},
            "nong_nghiep": {"type": "boolean"}, "ban_hang": {"type": "boolean"}},
            "required": ["caption", "title", "best_frame", "hashtags", "nong_nghiep", "ban_hang"], "additionalProperties": False}
        if luat_tieu_de:
            schema["properties"]["tieu_de"] = {"type": "string"}
            schema["required"].append("tieu_de")
        try:
            data = (_gemini if str(model).startswith("gemini") else _claude)(content, schema, settings, model, system)
            text, tail = cap.split_tail_tags(data["caption"])
            ai_tags = tail + data.get("hashtags", [])
            tags = cap.ghep_tag(ai_tags, nen_tang, fixed, nong=bool(data.get("nong_nghiep")), ban_hang=bool(data.get("ban_hang")), ngang=ngang)
            res = {"caption": _trim_fb(text.strip(), mx), "hashtags": tags,
                   "best": max(0, min(len(frames) - 1, int(data["best_frame"]))),
                   "note": "AI: " + (data.get("title") or "").strip(), "tieu_de": (data.get("tieu_de") or "").strip()}
        except Exception as e:
            note = f"AI lỗi ({type(e).__name__}: {str(e)[:120]}) → dùng caption mẫu. "
    if res is None:
        name = pg.get("name") or page
        res = {"caption": f"{ten_chu_de(video_path) or 'Chuyện này hay nha'}, bác xem tới cuối nha.\nTheo dõi {name} để xem thêm mỗi ngày.",
               "hashtags": cap.ghep_tag([], nen_tang, fixed, ngang=ngang), "best": len(frames) // 2,
               "note": note + "Caption mẫu"}
    res["best"] = bo_mui_ten(frames, res["best"], settings)
    cover = work / "cover.jpg"
    export_frame(video_path, frames[res["best"]]["t"], str(cover), width=720)
    _keep_ai(cover)
    warn = cap.check_policy(res["caption"])
    return {**({"tieu_de": res.get("tieu_de") or ""} if luat_tieu_de else {}),
            "caption": res["caption"], "hashtags": ", ".join(res["hashtags"]), "frames": frames,
            "cover_path": str(cover), "confidence": 0,
            "ai_note": res["note"] + (f" | Có từ dễ bị bóp: {', '.join(warn)}" if warn else "")}
