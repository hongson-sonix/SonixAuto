"""Edit video cho Xưởng Reup: dự án edit (timeline) của từng video, khuôn dùng lại, kho thành phần, xuất MP4.

Dự án lưu trong viec.json, khóa "edit":
  doan: các đoạn giữ lại của video gốc [{id, s, e, toc}] (giây trong video gốc)
  lop : thứ tự lớp, lớp đứng TRƯỚC nằm TRÊN cùng [{id, ten, loai}]   loai: sub | hinh | nhac
  muc : mọi thành phần trên timeline [{id, lop, loai, bd, kt, ...}]  loai: sub | chu | hinh_khoi | anh | vid | mo | nhac
  phu_de: kiểu chữ + vị trí chung của phụ đề;  am: âm lượng giọng / tiếng gốc;  zoom, lat
Mọi vị trí / cỡ đều tính theo tỉ lệ khung hình (0-1), nên khuôn dùng được cho video cỡ khác.

Chữ, hình khối, ảnh được vẽ bằng ĐÚNG hàm JavaScript của màn hình edit (reup_edit_web/ve.js, chạy trong Chrome ẩn)
rồi ffmpeg ghép vào video: xem trên màn hình sao thì xuất ra vậy."""
import base64
import copy
import json
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

from core import reup
from core.video_utils import _ffmpeg, probe

WEB = Path(__file__).resolve().parent / "reup_edit_web"
KHO = reup.REUP_DIR / "kho"
KHUON_DIR = reup.REUP_DIR / "khuon"
SR = 44100
ANH = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VID = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".gif", ".m4v"}
NHAC = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}

# Kiểu mặc định của bản đầu (nền vàng): chỉ còn dùng để nhận ra dự án chưa chỉnh gì mà đổi về kiểu mặc định hiện nay
PHU_DE_CU = {"font": "Arial", "co": 3.6, "mau": "#000000", "vien": "", "vien_day": 0, "nen": "#FFD900", "nen_mo": 1,
          "nen_kieu": "dong", "bo": 0, "dam": True, "rong": 0.94, "x": 0.5, "y": 0.8}


def phu_de_goc(S: dict) -> dict:
    """Kiểu phụ đề mặc định = đúng kiểu ở tab «Giọng & phụ đề» (chữ có viền, nằm trên vùng làm mờ), giống bản không edit.
    tu_y: vị trí lên xuống theo từng video (đúng chỗ phụ đề gốc); người dùng kéo đi chỗ khác thì tắt."""
    co = float(reup.cai(S, "reup_sub_co"))
    y = {"giua": 0.6}.get(reup.cai(S, "reup_sub_vi_tri"), 0.84) - co / 200
    # libass tính cỡ chữ theo cả phần trên + dưới của phông (Arial: 1,117 lần), viền = 1/12 cỡ chữ
    return {"font": reup.cai(S, "reup_sub_font"), "co": round(co / 1.117, 2), "mau": reup.cai(S, "reup_sub_mau"),
            "vien": reup.cai(S, "reup_sub_vien"), "vien_day": 9, "nen": "", "nen_mo": 1, "nen_kieu": "dong", "bo": 0,
            "dam": True, "rong": 0.9, "x": 0.5, "y": round(y, 3), "tu_y": True}


def ve_mac_dinh(v: dict, S: dict):
    """Dự án tạo lúc mặc định còn là nền vàng mà bác chưa đổi kiểu phụ đề: đưa về kiểu mặc định hiện nay."""
    pd = (v.get("edit") or {}).get("phu_de") or {}
    if pd and {k: x for k, x in pd.items() if k not in "xy"} == {k: x for k, x in PHU_DE_CU.items() if k not in "xy"}:
        v["edit"]["phu_de"] = {**phu_de_goc(S), "x": pd["x"], "y": pd["y"]}


def _id() -> str:
    return uuid.uuid4().hex[:8]


def _codec(path) -> str:
    err = reup._run([_ffmpeg(), "-hide_banner", "-i", str(path)]).stderr.decode("utf-8", "ignore")
    return next((ln for ln in err.splitlines() if "Video:" in ln), "")


# =============================== kho thành phần (ảnh, nhân vật, nhạc dùng chung) ===============================
def ds_kho() -> list:
    try:
        ds = json.loads((KHO / "kho.json").read_text(encoding="utf-8"))
    except Exception:
        ds = []
    return [x for x in ds if (KHO / x["tep"]).exists()]


def _ghi_kho(ds: list):
    KHO.mkdir(parents=True, exist_ok=True)
    (KHO / "kho.json").write_text(json.dumps(ds, ensure_ascii=False, indent=1), encoding="utf-8")


def them_kho(ten: str, du_lieu: bytes) -> dict:
    """Thêm 1 file vào kho. Video đổi về MP4 (hoặc WebM nếu có nền trong suốt) để trình duyệt nào cũng xem được."""
    duoi = Path(ten).suffix.lower()
    KHO.mkdir(parents=True, exist_ok=True)
    ma = _id()
    tam = KHO / f"_{ma}{duoi}"
    tam.write_bytes(du_lieu)
    x = {"ten": Path(ten).stem[:60], "luc": time.time()}
    try:
        if duoi in ANH:
            out = KHO / f"{ma}{duoi}"
            tam.replace(out)
            i = probe(str(out))
            if not i["width"]:
                raise RuntimeError("Không đọc được ảnh này.")
            x.update(loai="anh", tl=i["width"] / i["height"], dai=0)
        elif duoi in VID:
            trong = bool(re.search(r"yuva|rgba|bgra|argb|abgr|gbrap|pal8", _codec(tam))) or duoi == ".webm" and \
                "alpha_mode" in reup._run([_ffmpeg(), "-hide_banner", "-i", str(tam)]).stderr.decode("utf-8", "ignore")
            vf = "scale='min(1080,iw)':-2,fps=30"
            if trong:
                out = KHO / f"{ma}.webm"
                vao = ["-c:v", "libvpx-vp9"] if duoi == ".webm" else []
                a = [*vao, "-i", str(tam), "-vf", vf + ",format=yuva420p", "-c:v", "libvpx-vp9", "-b:v", "0", "-crf",
                     "30", "-deadline", "realtime", "-cpu-used", "6", "-row-mt", "1", "-auto-alt-ref", "0", "-an"]
            else:
                out = KHO / f"{ma}.mp4"
                a = ["-i", str(tam), "-vf", vf + ",format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf",
                     "19", "-g", "15", "-an", "-movflags", "+faststart"]
            p = reup._run([_ffmpeg(), "-y", "-v", "error", *a, str(out)])
            i = probe(str(out))
            if p.returncode or not i["width"]:
                raise RuntimeError("Không đọc được video này: " + p.stderr.decode("utf-8", "ignore")[-200:])
            x.update(loai="vid", tl=i["width"] / i["height"], dai=i["duration"], trong=trong)
        elif duoi in NHAC:
            out = KHO / f"{ma}{duoi}"
            tam.replace(out)
            d = probe(str(out))["duration"]
            if not d:
                raise RuntimeError("Không đọc được file nhạc này.")
            x.update(loai="nhac", dai=d)
        else:
            raise RuntimeError(f"Chưa hỗ trợ loại file {duoi}.")
    finally:
        tam.unlink(missing_ok=True)
    x["tep"] = out.name
    _ghi_kho(ds_kho() + [x])
    return x


def xoa_kho(tep: str):
    ds = ds_kho()
    if any(x["tep"] == tep for x in ds):
        for x in ds:
            if x["tep"] == tep and x.get("tach"):
                (KHO / x["tach"]).unlink(missing_ok=True)
        _ghi_kho([x for x in ds if x["tep"] != tep])
        (KHO / tep).unlink(missing_ok=True)


def tach_nguoi(du: dict, id_muc: str, bat: bool, buoc=None):
    """Bật / tắt «Tách người (AI)» cho 1 video trong dự án. Lần đầu AI làm rồi giữ trong kho, lần sau bật là có ngay.
    Bản tách đã cắt sát người nên đổi luôn cỡ + vị trí khung, người vẫn đứng đúng chỗ cũ."""
    from core import tach_nguoi as ai
    m = next((m for m in du["muc"] if m["id"] == id_muc and m["loai"] == "vid"), None)
    x = next((x for x in ds_kho() if m and x["tep"] == m["tep"]), None)
    if not x or bool(m.get("tach")) == bat:
        return
    if bat and not (x.get("tach") and (KHO / x["tach"]).exists()):
        ten = f"{Path(x['tep']).stem}_tach.webm"
        hop = ai.tach(KHO / x["tep"], KHO / ten, buoc)
        x.update(tach=ten, tach_hop=hop, tach_tl=x["tl"] * hop[2] / hop[3])
        _ghi_kho([x if y["tep"] == x["tep"] else y for y in ds_kho()])
    hx, hy, hw, hh = x["tach_hop"]
    rong = m["w"] if bat else m["w"] / hw  # bề rộng cả khung video gốc
    cao = rong * du["W"] / x["tl"] / du["H"]
    dx, dy = (hx + hw / 2 - 0.5) * rong * (-1 if m.get("lat") else 1), (hy + hh / 2 - 0.5) * cao
    d = 1 if bat else -1
    m["x"], m["y"] = round(m["x"] + d * dx, 4), round(m["y"] + d * dy, 4)
    m["w"], m["tl"], m["tach"] = round(rong * hw if bat else rong, 4), x["tach_tl"] if bat else x["tl"], bat
    if bat:
        m["xoa_nen"] = None


def _tep_vid(m: dict) -> Path:
    x = next((x for x in ds_kho() if x["tep"] == m["tep"]), {}) if m.get("tach") else {}
    return KHO / (x.get("tach") or m["tep"])


# =============================== dự án edit ===============================
def tong_dai(du: dict) -> float:
    """Thời lượng video sau khi cắt (giọng cuối dài hơn hình thì giữ khung cuối cho đọc hết)."""
    d = sum((x["e"] - x["s"]) / (x.get("toc") or 1) for x in du["doan"])
    return max([d] + [m["kt"] for m in du["muc"] if m["loai"] == "sub" and m.get("tieng")])


def chuan_bi(vid: str) -> dict:
    """File nhẹ để xem trong màn hình edit: proxy.mp4 (tua mượt) + strip.jpg (dải ảnh trên timeline)."""
    td = reup.VIEC_DIR / str(vid)
    goc, px, st_ = td / "goc.mp4", td / "proxy.mp4", td / "strip.jpg"
    if not px.exists():
        tam = td / "proxy_tam.mp4"
        p = reup._run([_ffmpeg(), "-y", "-v", "error", "-i", str(goc), "-vf",
                       "scale='if(gt(iw,ih),960,540)':-2,fps=30,format=yuv420p", "-c:v", "libx264", "-preset",
                       "veryfast", "-crf", "24", "-g", "10", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
                       str(tam)])
        if p.returncode or not tam.exists():
            raise RuntimeError("Không tạo được bản xem thử: " + p.stderr.decode("utf-8", "ignore")[-300:])
        tam.replace(px)
    dai = probe(str(px))["duration"] or 1
    n = max(1, min(100, int(dai) + 1))
    if not st_.exists():
        reup._run([_ffmpeg(), "-y", "-v", "error", "-i", str(px), "-frames:v", "1", "-vf",
                   f"fps={n / dai:.5f},scale=-2:54,tile={n}x1", "-q:v", "4", str(st_)])
    return {"dai": dai, "strip_n": n}


def _sap_giong(du: dict):
    """Xếp các câu có giọng cho không đè nhau: dài hơn chỗ trống thì đọc nhanh lên (tối đa 1.4), vẫn dài thì đẩy câu sau."""
    ds = sorted((m for m in du["muc"] if m["loai"] == "sub"), key=lambda m: m["bd"])
    het = sum((x["e"] - x["s"]) / (x.get("toc") or 1) for x in du["doan"])
    con = 0.0
    for i, m in enumerate(ds):
        if not m.get("tieng"):
            continue
        trong = (ds[i + 1]["bd"] if i + 1 < len(ds) else max(het, m["bd"] + 0.5)) - m["bd"]
        m["toc"] = round(min(1.4, max(1.0, m["dai"] / trong)), 3) if trong > 0.3 else 1.0
        m["bd"] = round(max(m["bd"], con), 2)
        m["kt"] = round(m["bd"] + m["dai"] / m["toc"], 2)
        con = m["kt"] + 0.05


# =============================== hình chạy theo giọng đọc ===============================
NGHI = 0.12                    # nghỉ giữa 2 câu (giây)
TOC_CHAM, TOC_NHANH = 0.4, 2.0  # hình tua chậm / nhanh nhất


def bat_khop(du: dict, S: dict) -> bool:
    """Video này có cho hình chạy theo giọng không (chưa chỉnh riêng thì theo cài đặt chung)."""
    return bool(reup.cai(S, "reup_khop") if du.get("khop") is None else du["khop"])


def _ban_do(doan: list):
    """(giây trên timeline -> giây của video gốc, chiều ngược lại, tổng dài)."""
    def ra_goc(x):
        c = 0.0
        for d in doan:
            n = (d["e"] - d["s"]) / (d.get("toc") or 1)
            if x < c + n - 1e-6:
                return d["s"] + (x - c) * (d.get("toc") or 1)
            c += n
        return doan[-1]["e"] + (x - c)

    def ra_tl(s):
        c = 0.0
        for d in doan:
            if s < d["s"]:
                return c
            if s <= d["e"]:
                return c + (s - d["s"]) / (d.get("toc") or 1)
            c += (d["e"] - d["s"]) / (d.get("toc") or 1)
        return c + max(0.0, s - doan[-1]["e"])
    return ra_goc, ra_tl, sum((d["e"] - d["s"]) / (d.get("toc") or 1) for d in doan)


def nguon_cau(v: dict, du: dict) -> dict:
    """{id câu: câu đó nói về giây thứ mấy của video gốc}. Lần khớp trước đã nhớ (khop_s) mà câu chưa bị dời thì dùng lại."""
    ra_goc = _ban_do(du["doan"])[0]
    dem = {}
    for m in du["muc"]:
        if m["loai"] == "sub":
            dem[m.get("cau")] = dem.get(m.get("cau"), 0) + 1
    ra = {}
    for m in du["muc"]:
        if m["loai"] != "sub":
            continue
        s, n = ra_goc(m["bd"]), m.get("cau")
        if m.get("khop_s") is not None:
            if abs(m["bd"] - m.get("khop_bd", -9)) < 0.02:
                s = m["khop_s"]
        elif n is not None and n < len(v["cau"]) and dem[n] == 1 and abs(v["cau"][n]["bd"] - s) < 3:
            s = v["cau"][n]["bd"]  # lần đầu: lấy đúng mốc câu gốc (câu có thể đã bị câu trước đẩy lùi)
        ra[m["id"]] = s
    return ra


def _doi_doan(du: dict, moi: list, cau: dict):
    """Thay các đoạn hình: câu phụ đề về chỗ trong `cau` {id: (bd, kt)}, thành phần khác dời theo hình."""
    ra_goc, _, dai_cu = _ban_do(du["doan"])
    du["doan"] = moi
    ra_tl = _ban_do(moi)[1]
    for m in du["muc"]:
        if m["id"] in cau:
            m["bd"], m["kt"] = cau[m["id"]]
    dai = round(tong_dai(du), 2)
    for m in du["muc"]:
        if m.get("ca_video"):
            m["bd"], m["kt"] = 0, dai
        elif m["loai"] != "sub":
            het = m["kt"] >= dai_cu - 0.06
            m["bd"] = round(ra_tl(ra_goc(m["bd"])), 2)
            m["kt"] = dai if het else round(ra_tl(ra_goc(m["kt"])), 2)
    du["muc"] = [m for m in du["muc"] if m["kt"] - m["bd"] > 0.05]


def _giu_lai(du: dict) -> list:
    """Các khoảng [s, e] của video gốc còn giữ (đoạn liền nhau gộp lại)."""
    giu = []
    for d in du["doan"]:
        if giu and abs(giu[-1][1] - d["s"]) < 0.01:
            giu[-1][1] = d["e"]
        else:
            giu.append([d["s"], d["e"]])
    return giu


def khop_hinh(v: dict, du: dict, nguon: dict = None) -> bool:
    """Tua nhanh / chậm từng đoạn hình cho vừa giọng đọc của từng câu: tiếng liền mạch, hình vẫn đúng câu đang nói."""
    nguon = nguon or nguon_cau(v, du)
    subs = sorted((m for m in du["muc"] if m["loai"] == "sub"), key=lambda m: (nguon[m["id"]], m["bd"]))
    if not any(m.get("tieng") for m in subs):
        return False
    if not du.get("khop_da"):  # trước đây giọng bị ép nhanh cho vừa hình: trả về đúng tốc độ bác chọn
        for m in subs:
            m["toc"] = 1
    giu = _giu_lai(du)
    nhom = []  # các câu cùng nằm trên 1 đoạn hình
    for m in subs:
        s = max(giu[0][0], nguon[m["id"]])
        if nhom and s - nhom[-1][0] < 0.3:
            nhom[-1][1].append(m)
        else:
            nhom.append((s, [m]))
    moc = [giu[0][0]] + [s for s, _ in nhom] + [giu[-1][1]]
    moi, cau, t, con = [], {}, 0.0, 0.0
    for i, (a, b) in enumerate(zip(moc, moc[1:])):
        khuc = [[max(a, s), min(b, e)] for s, e in giu if min(b, e) - max(a, s) > 0.04]
        dai = sum(e - s for s, e in khuc)
        ds = nhom[i - 1][1] if i else []
        can = sum((m["dai"] / (m.get("toc") or 1) if m.get("tieng") else m["kt"] - m["bd"]) + NGHI for m in ds)
        if not i:
            toc = min(TOC_NHANH, max(1.0, dai / 0.6))  # đoạn dạo đầu chưa có lời
        elif not all(m.get("tieng") for m in ds):
            toc = 1.0
        else:
            toc = min(TOC_NHANH, max(TOC_CHAM, dai / can))
        toc = 1 if abs(toc - 1) < 0.02 else round(toc, 4)
        c = max(t, con)
        for m in ds:
            n = m["dai"] / (m.get("toc") or 1) if m.get("tieng") else m["kt"] - m["bd"]
            cau[m["id"]] = (round(c, 2), round(c + n, 2))
            m["khop_s"], m["khop_bd"] = round(nguon[m["id"]], 3), round(c, 2)
            c += n + NGHI
        con = c
        for s, e in khuc:
            moi.append({"id": _id(), "s": round(s, 3), "e": round(e, 3), "toc": toc})
            t += (e - s) / toc
    if not moi:
        return False
    _doi_doan(du, moi, cau)
    du["khop"], du["khop_da"] = True, True
    return True


def cho_ho(du: dict) -> str:
    """Lời nhắc nếu khớp xong vẫn còn chỗ hình chạy mà không có tiếng (hình dài gấp hơn 2 lần giọng)."""
    ds = sorted((m for m in du["muc"] if m["loai"] == "sub" and m.get("tieng")), key=lambda m: m["bd"])
    ho = [a["kt"] for a, b in zip(ds, [*ds[1:], {"bd": tong_dai(du)}]) if b["bd"] - a["kt"] > 0.6]
    if not ho:
        return ""
    return (f"Còn {len(ho)} chỗ hình dài hơn giọng quá nhiều (đầu tiên ở giây {ho[0]:.0f}). "
            "Cắt bớt hình chỗ đó (Ctrl + B rồi Delete), sau đó bấm Khớp lại.")


def bo_khop(v: dict, du: dict):
    """Tắt: hình về tốc độ gốc, câu về đúng mốc trong video gốc."""
    nguon = nguon_cau(v, du)
    moi = [{"id": _id(), "s": s, "e": e, "toc": 1} for s, e in _giu_lai(du)]
    ra_tl = _ban_do(moi)[1]
    cau = {m["id"]: (round(ra_tl(nguon[m["id"]]), 2), round(ra_tl(nguon[m["id"]]) + m["kt"] - m["bd"], 2))
           for m in du["muc"] if m["loai"] == "sub"}
    _doi_doan(du, moi, cau)
    for m in du["muc"]:
        m.pop("khop_s", None)
        m.pop("khop_bd", None)
    du["khop"] = False
    du.pop("khop_da", None)
    _sap_giong(du)
    for m in du["muc"]:
        if m.get("ca_video"):
            m["kt"] = round(tong_dai(du), 2)


def tao_du_an(v: dict, S: dict, khuon: dict = None) -> dict:
    """Dự án edit ban đầu từ video đã dịch: phụ đề theo câu (kèm giọng đã đọc nếu có), vùng che chữ Trung."""
    td = reup.VIEC_DIR / str(v["id"])
    i = probe(str(td / "goc.mp4"))
    dai = round(i["duration"], 2)
    pd = phu_de_goc(S)
    du = {"v": 1, "W": i["width"], "H": i["height"], "goc_dai": dai, "doan": [{"id": _id(), "s": 0, "e": dai, "toc": 1}],
          "lop": [{"id": "sub", "ten": "Phụ đề", "loai": "sub"}], "muc": [], "phu_de": pd,
          "am": {"giong": 1, "goc": round(int(reup.cai(S, "reup_tieng_goc") or 0) / 100, 2)},
          "zoom": round(1 + int(reup.cai(S, "reup_phong_to") or 0) / 100, 2), "lat": bool(reup.cai(S, "reup_lat"))}
    vung = v.get("vung") or []
    if vung and vung[0][1] > 0.45 and reup.cai(S, "reup_sub_vi_tri") == "tu_dong":
        pd["y"] = round(min(0.93, vung[0][1] + vung[0][3] / 2), 3)
    da_doc = any(c.get("bd_doc") is not None for c in v["cau"])
    gd = td / "giong_edit"
    for n, c in enumerate(v["cau"]):
        chu = (c.get("viet") or "").strip()
        if not chu:
            continue
        m = {"id": _id(), "lop": "sub", "loai": "sub", "bd": c["bd"], "kt": c["kt"], "chu": chu, "cau": n, "tieng": "",
             "dai": 0, "toc": 1}
        f = td / "giong" / f"{n:03d}.mp3"
        if da_doc and f.exists() and f.stat().st_size > 500:
            gd.mkdir(exist_ok=True)
            m["tieng"] = f"{m['id']}.mp3"
            shutil.copy(f, gd / m["tieng"])
            m["dai"] = round(len(reup._pcm(f)) / 24000, 2)
        du["muc"].append(m)
    _sap_giong(du)
    che = reup.cai(S, "reup_che")
    if vung and che != "khong":
        du["lop"].append({"id": "che", "ten": "Che chữ gốc", "loai": "hinh"})
        for x, y, w, h in vung:
            m = {"id": _id(), "lop": "che", "bd": 0, "kt": dai, "ca_video": True, "x": round(x + w / 2, 4),
                 "y": round(y + h / 2, 4), "w": round(w, 4), "h": round(h, 4)}
            m.update({"loai": "mo", "manh": max(30, min(75, round(24 / (i["width"] * 0.045) * 100)))} if che != "dai" else
                     {"loai": "hinh_khoi", "hinh": "hop", "mau": reup.cai(S, "reup_mau_dai"), "mo": 1, "goc": 0})
            du["muc"].append(m)
    if khuon:
        ap_khuon(du, khuon)
    return du


# =============================== nhạc có sẵn trên máy ===============================
def nhac_may(S: dict) -> list:
    """Nhạc trong TÀI NGUYÊN của Xưởng Dựng Phim và thư mục nhạc đăng video, chưa đưa vào kho."""
    from core import channels, edit_video
    ds = []
    for lay in (lambda: edit_video.nhac_nen(edit_video.input_root(S)), lambda: channels.music_files(S.get("root_folder"))):
        try:
            ds += lay()
        except Exception:
            pass
    da = {x.get("nguon") for x in ds_kho()}
    return [p for p in dict.fromkeys(ds) if str(p) not in da]


def lay_nhac(S: dict, duong: str) -> dict:
    """Đưa 1 bài có sẵn trên máy vào kho (file video thì tách lấy tiếng). Chỉ nhận file nằm trong nhac_may."""
    p = next((p for p in nhac_may(S) if str(p) == duong), None)
    if not p:
        raise RuntimeError("Không tìm thấy bài nhạc này trên máy.")
    if p.suffix.lower() in NHAC:
        x = them_kho(p.name, p.read_bytes())
    else:
        KHO.mkdir(parents=True, exist_ok=True)
        tam = KHO / f"_{_id()}.m4a"
        try:
            r = reup._run([_ffmpeg(), "-y", "-v", "error", "-i", str(p), "-vn", "-c:a", "aac", "-b:a", "192k", str(tam)])
            if r.returncode or not tam.exists():
                raise RuntimeError("File này không có tiếng.")
            x = them_kho(p.stem + ".m4a", tam.read_bytes())
        finally:
            tam.unlink(missing_ok=True)
    ds = ds_kho()
    for k in ds:
        if k["tep"] == x["tep"]:
            k["nguon"] = str(p)
    _ghi_kho(ds)
    return x


def dat_nhac(du: dict, x: dict):
    """Dùng 1 bài làm nhạc nền cả video, thay bài nền đang có (giữ âm lượng cũ)."""
    cu = [m for m in du["muc"] if m["loai"] == "nhac" and m.get("ca_video")]
    du["muc"] = [m for m in du["muc"] if m not in cu]
    lop = next((k["id"] for k in du["lop"] if k["loai"] == "nhac" and not any(m["lop"] == k["id"] for m in du["muc"])), "")
    if not lop:
        lop = _id()
        du["lop"].append({"id": lop, "ten": "Nhạc", "loai": "nhac"})
    du["muc"].append({"id": _id(), "lop": lop, "loai": "nhac", "tep": x["tep"], "ten": x["ten"], "bd": 0,
                      "kt": round(tong_dai(du), 2), "ca_video": True, "am": cu[0].get("am", 0.25) if cu else 0.25})


# =============================== cài đặt sẵn (trong code gọi là khuôn: mẫu edit dùng lại cho video khác) ================
def _ten_file(ten: str) -> str:
    return re.sub(r"[^\w\- ]", "", ten).strip()[:60] or "khuon"


def ds_khuon() -> list:
    return sorted(p.stem for p in KHUON_DIR.glob("*.json")) if KHUON_DIR.exists() else []


def doc_khuon(ten: str) -> dict:
    try:
        return json.loads((KHUON_DIR / f"{_ten_file(ten)}.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def luu_khuon(ten: str, du: dict) -> str:
    """Khuôn giữ: kiểu phụ đề, mọi chữ / ảnh / nhân vật / nhạc, âm lượng, phóng to. Không giữ câu phụ đề, đoạn cắt và vùng
    che chữ gốc (mỗi video mỗi khác)."""
    dai = tong_dai(du)
    muc = []
    for m in du["muc"]:
        if m["loai"] in ("sub", "mo") or m["lop"] == "che":
            continue
        m = copy.deepcopy(m)
        m["ca_video"] = bool(m.get("ca_video")) or (m["bd"] < 0.3 and m["kt"] > dai - 0.5)
        muc.append(m)
    dung = {m["lop"] for m in muc} | {"sub", "che"}
    k = {"v": 1, "ten": ten, "phu_de": du["phu_de"], "am": du["am"], "zoom": du.get("zoom", 1), "lat": du.get("lat", False),
         "giong": du.get("giong"), "lop": [x for x in du["lop"] if x["id"] in dung], "muc": muc}
    KHUON_DIR.mkdir(parents=True, exist_ok=True)
    ten = _ten_file(ten)
    (KHUON_DIR / f"{ten}.json").write_text(json.dumps(k, ensure_ascii=False, indent=1), encoding="utf-8")
    return ten


def khuon_goc(S: dict) -> dict:
    """«Mặc định»: che mờ + phụ đề như bản không edit, không chữ / nhân vật / nhạc thêm."""
    return {"ten": "Mặc định", "giong": None, "phu_de": phu_de_goc(S), "lop": [{"id": "sub", "ten": "Phụ đề", "loai": "sub"},
            {"id": "che", "ten": "Che chữ gốc", "loai": "hinh"}], "muc": [],
            "am": {"giong": 1, "goc": round(int(reup.cai(S, "reup_tieng_goc") or 0) / 100, 2)},
            "zoom": round(1 + int(reup.cai(S, "reup_phong_to") or 0) / 100, 2), "lat": bool(reup.cai(S, "reup_lat"))}


def khuon_cua(v: dict, S: dict) -> dict:
    """Cài đặt sẵn mà video này dùng. {} = mặc định. v["khuon"]: chưa có = theo cài đặt chung, "-" = mặc định, còn lại = tên."""
    ten = v.get("khuon")
    ten = reup.cai(S, "reup_khuon") if ten is None else ten
    return doc_khuon(ten) if ten and ten != "-" else {}


def chon_khuon(v: dict, S: dict, ten):
    """Chọn cài đặt sẵn cho 1 video. Video đã edit thì đổi kiểu ngay (giữ câu phụ đề, giọng, đoạn cắt)."""
    if ten is None:
        v.pop("khuon", None)
    else:
        v["khuon"] = ten
    if v.get("edit"):
        ap_khuon(v["edit"], khuon_cua(v, S) or khuon_goc(S))


def doi_ten_khuon(cu: str, moi: str) -> str:
    """Đổi tên cài đặt sẵn, các video đang dùng tên cũ cũng đổi theo."""
    f, m = KHUON_DIR / f"{_ten_file(cu)}.json", _ten_file(moi)
    if m == f.stem:
        return m
    if m.lower() != f.stem.lower() and any(m.lower() == x.lower() for x in ds_khuon()):
        raise RuntimeError(f"Đã có cài đặt tên «{m}», bác chọn tên khác.")
    k = doc_khuon(cu)
    if not k:
        raise RuntimeError("Không tìm thấy cài đặt này.")
    k["ten"] = m
    f.write_text(json.dumps(k, ensure_ascii=False, indent=1), encoding="utf-8")
    f.rename(KHUON_DIR / f"{m}.json")
    for v in reup.ds_viec():
        if v.get("khuon") == f.stem:
            v["khuon"] = m
            reup.ghi_viec(v)
    return m


def khuon_dung(tep: str) -> list:
    """Các cài đặt sẵn đang dùng 1 file trong kho."""
    return [t for t in ds_khuon() if any(m.get("tep") == tep for m in doc_khuon(t).get("muc", []))]


def xoa_khuon(ten: str):
    (KHUON_DIR / f"{_ten_file(ten)}.json").unlink(missing_ok=True)


def ap_khuon(du: dict, k: dict):
    """Áp khuôn vào dự án: giữ phụ đề, đoạn cắt, vùng che của video này; thay các thành phần còn lại bằng của khuôn."""
    dai = tong_dai(du)
    giu = [m for m in du["muc"] if m["loai"] in ("sub", "mo") or m["lop"] == "che"]
    lop_cu = {x["id"]: x for x in du["lop"]}
    lop = copy.deepcopy(k["lop"])
    co = {x["id"] for x in lop}
    lop += [lop_cu[i] for i in dict.fromkeys(m["lop"] for m in giu) if i not in co and i in lop_cu]
    if not any(m["lop"] == "che" for m in giu):
        lop = [x for x in lop if x["id"] != "che"]
    du["lop"], du["muc"] = lop, giu
    for m in copy.deepcopy(k["muc"]):
        m["id"] = _id()
        if m.get("tep") and not (KHO / m["tep"]).exists():
            continue
        if m.get("ca_video"):
            m["bd"], m["kt"] = 0, dai
        elif m["bd"] >= dai - 0.2:
            continue
        m["kt"] = min(m["kt"], dai)
        du["muc"].append(m)  # chữ «{ten}» giữ nguyên, lúc vẽ mới thay bằng tên video
    y = k["phu_de"].get("y")
    if k["phu_de"].get("tu_y") or y is None:  # vị trí tự động: giữ đúng chỗ phụ đề gốc của video này
        vung = next((m for m in giu if m["lop"] == "che" and m["y"] - m["h"] / 2 > 0.45), None)
        y = round(min(0.93, vung["y"]), 3) if vung else du["phu_de"].get("y") if du["phu_de"].get("tu_y") else y or 0.8
    du["phu_de"] = {**k["phu_de"], "y": y}
    du["am"], du["zoom"], du["lat"] = dict(k["am"]), k.get("zoom", 1), k.get("lat", False)
    if "giong" in k and (k["giong"] or None) != (du.get("giong") or None):  # đổi giọng: các câu phải đọc lại
        du["giong"] = k["giong"]
        for m in du["muc"]:
            if m["loai"] == "sub" and m.get("tieng"):
                m["doc_lai"] = True


# =============================== giọng đọc từng câu ===============================
def can_doc(du: dict) -> list:
    return [m for m in du["muc"] if m["loai"] == "sub" and m["chu"].strip() and (not m.get("tieng") or m.get("doc_lai"))]


KHOA_GIONG = {"vbee": ("vbee_voice", "vbee_speed"), "eleven": ("eleven_voice", "eleven_speed"),
              "mien_phi": ("free_voice", "free_speed"), "omnivoice": ("omni_giong", "omni_speed")}


def giong_chung(S: dict) -> dict:
    """Giọng đang cài ở tab «Giọng & phụ đề»: {eng, ma, toc}."""
    from core import giong_cua_toi, vbee
    e = S.get("edit_voice_engine") or "vbee"
    e = e if e in KHOA_GIONG else "vbee"
    ma, toc = (S.get(k) for k in KHOA_GIONG[e])
    if e == "omnivoice":
        ma = str(giong_cua_toi.thu_muc_giong(S))
    return {"eng": e, "ma": ma or {"vbee": vbee.DEFAULT_VOICE, "mien_phi": "vi-VN-HoaiMyNeural"}.get(e, ""),
            "toc": float(toc or {"vbee": vbee.DEFAULT_SPEED, "mien_phi": 1.2,
                                 "omnivoice": giong_cua_toi.TOC_DO_MAC_DINH}.get(e, 1.0))}


def S_giong(S: dict, g: dict) -> dict:
    """Cài đặt với giọng riêng của video (g rỗng = giọng chung)."""
    if not g or g.get("eng") not in KHOA_GIONG:
        return dict(S)
    ma, toc = KHOA_GIONG[g["eng"]]
    return {**S, "edit_voice_engine": g["eng"], ma: g.get("ma") or S.get(ma), toc: float(g.get("toc") or 1)}


def ds_giong(S: dict) -> list:
    """Mọi giọng máy này dùng được, để chọn trong màn hình edit: [{nhom, eng, ma, ten}]."""
    from core import elevenlabs, giong, giong_cua_toi, vbee
    ra = []
    if all(vbee.keys(S)):
        quen = {**vbee.VOICES, **(S.get("vbee_voices_extra") or {})}
        ra += [{"nhom": "Vbee hay dùng", "eng": "vbee", "ma": k, "ten": x} for k, x in quen.items()]
        ra += [{"nhom": "Vbee, tất cả giọng Việt", "eng": "vbee", "ma": k, "ten": x}
               for k, x in sorted(vbee.danh_sach_giong().items(), key=lambda x: x[1]) if k not in quen]
    if elevenlabs.key(S):
        try:
            ra += [{"nhom": "ElevenLabs", "eng": "eleven", "ma": k, "ten": x}
                   for k, x in elevenlabs.danh_sach_giong(elevenlabs.key(S)).items()]
        except Exception:
            pass
    cua_toi = giong_cua_toi.ds_giong_da_train(S)
    if cua_toi:  # máy nào đã train giọng thì tự hiện, đứng đầu danh sách
        ra = [{"nhom": "Giọng của tôi (OmniVoice)", "eng": "omnivoice", "ma": str(g), "ten": g.name} for g in cua_toi] + ra
    else:  # vẫn hiện ra cho biết, không chọn được
        ra.append({"nhom": "Giọng của tôi (OmniVoice)", "eng": "omnivoice", "ma": "-", "khoa": True,
                   "ten": "Máy này chưa cài OmniVoice / chưa có file giọng"})
    ra += [{"nhom": "Miễn phí", "eng": "mien_phi", "ma": k, "ten": x} for k, x in giong.FREE_VOICES.items()]
    g = giong_chung(S)
    if not any(x["eng"] == g["eng"] and x["ma"] == g["ma"] for x in ra):
        ra.insert(0, {"nhom": "Đang cài chung", "eng": g["eng"], "ma": g["ma"], "ten": g["ma"] or g["eng"]})
    return ra


def nghe_thu(S: dict, g: dict) -> Path:
    """Đọc thử 1 câu bằng giọng g. Đã đọc rồi thì dùng lại file cũ, khỏi tốn ký tự."""
    from core import edit_video
    ten = re.sub(r"[^\w-]", "_", f"{g['eng']}_{g.get('ma') or ''}_{g.get('toc')}")[:120]
    f = reup.REUP_DIR / "nghe_thu" / f"{ten}.mp3"
    if not f.exists() or f.stat().st_size < 500:
        f.parent.mkdir(parents=True, exist_ok=True)
        edit_video.tao_giong("Dạ em chào bác, mùa mưa này bác nhớ bón phân cho cà phê đúng cách nha.", f,
                             {**S_giong(S, g), "_free_thu": 12, "_vbee_cho": 25}, log=lambda x: None)
    return f


def doc_giong(v: dict, du: dict, S: dict, ids=None, log=print, buoc=None, du_phong=True) -> dict:
    """Đọc giọng (nhiều câu cùng lúc) cho các câu chưa có giọng / vừa sửa chữ, hoặc đúng các câu trong ids.
    Câu nào xong ghi vào dự án ngay, buoc(xong, tổng) để bên gọi lưu lại. Trả về {id câu: lỗi}."""
    gd = reup.VIEC_DIR / str(v["id"]) / "giong_edit"
    gd.mkdir(parents=True, exist_ok=True)
    ds = [m for m in du["muc"] if m["loai"] == "sub" and m["id"] in ids and m["chu"].strip()] if ids else can_doc(du)
    theo, tep = {m["id"]: m for m in ds}, {m["id"]: gd / f"{m['id']}_{_id()}.mp3" for m in ds}
    moc = sorted(m["bd"] for m in du["muc"] if m["loai"] == "sub")
    khop = bat_khop(du, S)
    nguon = nguon_cau(v, du)
    cam = {}

    def xong(k, i, n):
        m, dai = theo[k], len(reup._pcm(tep[k])) / 24000
        if dai < 0.1:
            cam[k] = "file giọng không có tiếng"
            return
        m["tieng"], m["dai"] = tep[k].name, round(dai, 2)
        m.pop("doc_lai", None)
        sau = min([x for x in moc if x > m["bd"] + 0.01] or [m["bd"] + dai + 1])
        m["toc"] = 1 if khop else round(min(1.4, max(1.0, dai / max(0.3, sau - m["bd"]))), 3)  # khớp hình: giọng giữ đúng tốc độ đã chọn
        m["kt"] = round(m["bd"] + dai / m["toc"], 2)
        if i % 5 == 0:
            log(f"   lồng tiếng {i}/{n} câu")
        if buoc:
            buoc(i, n)
    loi = {**reup.doc_loat([(m["id"], m["chu"].strip(), tep[m["id"]]) for m in ds], S_giong(S, du.get("giong")), log, xong,
                           du_phong), **cam}
    if khop:
        khop_hinh(v, du, nguon)
    con = 0.0
    for m in sorted((m for m in du["muc"] if m["loai"] == "sub" and m.get("tieng")), key=lambda m: m["bd"]):
        if not khop and m["bd"] < con:  # câu trước đọc lấn sang: đẩy câu này lùi lại, 2 giọng không đè nhau
            m["bd"], m["kt"] = round(con, 2), round(con + m["kt"] - m["bd"], 2)
        con = m["kt"] + 0.03
    for k, x in loi.items():
        log(f"   !! Câu «{theo[k]['chu'][:30]}» không tạo được giọng ({x[:120]}), chỉ hiện phụ đề.")
    if du_phong and len(loi) > max(2, len(ds) // 3):
        raise RuntimeError("Giọng đọc lỗi quá nhiều câu, thử lại sau hoặc đổi giọng khác.")
    return loi


def dong_bo_cau(v: dict):
    """Bác sửa ở bảng Duyệt sub sau khi đã edit: đưa chữ mới sang dự án edit (câu đó sẽ được đọc lại)."""
    du = v.get("edit")
    if not du:
        return
    dem = {}
    for m in du["muc"]:
        if m["loai"] == "sub":
            dem[m.get("cau")] = dem.get(m.get("cau"), 0) + 1
    for m in du["muc"]:
        n = m.get("cau")
        if m["loai"] != "sub" or n is None or n >= len(v["cau"]) or dem[n] > 1:  # câu đã cắt đôi trong edit: giữ
            continue
        moi = (v["cau"][n].get("viet") or "").strip()
        if moi != m["chu"].strip():
            m["chu"], m["doc_lai"] = moi, True


def nhan_du_an(v: dict, du: dict):
    """Lưu dự án từ màn hình edit vào việc, đồng bộ ngược chữ phụ đề về bảng dịch."""
    v["edit"] = du
    theo = {}
    for m in sorted((m for m in du["muc"] if m["loai"] == "sub"), key=lambda m: m["bd"]):
        if m.get("cau") is not None and m["cau"] < len(v["cau"]):
            theo.setdefault(m["cau"], []).append(m["chu"].strip())
    for n, c in enumerate(v["cau"]):
        c["viet"] = " ".join(theo.get(n, []))


# =============================== xuất video ===============================
def _pcm2(path, loc: str = ""):
    import numpy as np
    raw = reup._run([_ffmpeg(), "-v", "error", "-i", str(path), "-vn", *(["-filter:a", loc] if loc else []), "-ac", "2",
                     "-ar", str(SR), "-f", "f32le", "-"]).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2)


def _nguon(m: dict, dai_file: float, can: float) -> list:
    """Các khúc [(từ giây, dài)] của file cần nối để phủ `can` giây: bắt đầu từ m.s, hết file thì lặp lại từ m.lap.
    Phải khớp giayNguon() trong edit.js."""
    s, lap = min(m.get("s") or 0, max(0, dai_file - 0.1)), min(m.get("lap") or 0, max(0, dai_file - 0.1))
    ra = []
    while can > 0.02:
        n = min(can, dai_file - s)
        ra.append((s, n))
        can, s = can - n, lap
    return ra


def _tron_tieng(du: dict, td: Path, dai: float, co_tieng_goc: bool) -> Path:
    """Trộn giọng Việt + nhạc + tiếng gốc (theo đoạn cắt) thành 1 file wav."""
    import wave
    import numpy as np
    tong = np.zeros((int(dai * SR) + 1, 2), np.float32)

    def dat(a, bd, am):
        i = int(bd * SR)
        a = a[:max(0, len(tong) - i)]
        tong[i:i + len(a)] += a * am
    am = du["am"]
    for m in du["muc"]:
        if m["loai"] == "sub" and m.get("tieng"):
            f = td / "giong_edit" / m["tieng"]
            if f.exists():
                t = m.get("toc") or 1
                dat(_pcm2(f, f"atempo={t:.3f}" if abs(t - 1) > 0.01 else ""), m["bd"], am.get("giong", 1))
        elif m["loai"] == "nhac" and (KHO / m["tep"]).exists():
            a = _pcm2(KHO / m["tep"])
            n = int((m["kt"] - m["bd"]) * SR)
            if len(a) and n > 0:
                a = np.concatenate([a[int(s * SR):int((s + d) * SR) + 1] for s, d in _nguon(m, len(a) / SR, n / SR + 0.1)])
                a = a[:n].copy()
                n = len(a)
                k = min(int(0.8 * SR), n // 2)  # nhỏ dần ở cuối cho êm
                if k:
                    a[-k:] *= np.linspace(1, 0, k, dtype=np.float32)[:, None]
                dat(a, m["bd"], m.get("am", 0.3))
    if am.get("goc", 0) > 0 and co_tieng_goc:
        t0 = 0.0
        for d in du["doan"]:
            toc = d.get("toc") or 1
            loc = f"atrim={d['s']}:{d['e']},asetpts=PTS-STARTPTS"
            if abs(toc - 1) > 0.001:  # atempo chỉ nhận từ 0.5 trở lên
                loc += f",atempo={toc:.4f}" if toc >= 0.5 else f",atempo=0.5,atempo={toc / 0.5:.4f}"
            dat(_pcm2(td / "goc.mp4", loc), t0, am["goc"])
            t0 += (d["e"] - d["s"]) / toc
    out = td / "edit_tieng.wav"
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(tong, -1, 1) * 32767).astype(np.int16).tobytes())
    return out


def _trinh_duyet(p):
    """Chrome của máy; không có thì Edge (Windows nào cũng có); không có nữa thì trình duyệt của Playwright."""
    from core.tiktok import chrome_exe
    exe = chrome_exe()
    if exe:
        return p.chromium.launch(headless=True, executable_path=exe)
    if sys.platform == "win32":
        return p.chromium.launch(headless=True, channel="msedge")
    return p.chromium.launch(headless=True)


def _ve(du: dict, W: int, H: int, td: Path, ten: str = "") -> dict:
    """Vẽ mọi chữ / hình khối / ảnh thành PNG nền trong bằng Chrome ẩn -> {id: (file, x, y, w, h)}."""
    from playwright.sync_api import sync_playwright
    ds = [m for m in du["muc"] if m["loai"] in ("sub", "chu", "hinh_khoi", "anh")]
    if not ds:
        return {}
    ra = td / "edit_hinh"
    shutil.rmtree(ra, ignore_errors=True)
    ra.mkdir(parents=True)
    out = {}
    with sync_playwright() as p:
        b = _trinh_duyet(p)
        try:
            pg = b.new_page()
            pg.goto((WEB / "ve.html").as_uri())
            for m in ds:
                if m.get("chu"):
                    m = {**m, "chu": m["chu"].replace("{ten}", ten)}
                anh = ""
                if m["loai"] == "anh":
                    f = KHO / m["tep"]
                    if not f.exists():
                        continue
                    kieu = {".jpg": "jpeg"}.get(f.suffix.lower(), f.suffix.lower()[1:])
                    anh = f"data:image/{kieu};base64," + base64.b64encode(f.read_bytes()).decode()
                r = pg.evaluate("([m,pd,W,H,a])=>xuatMuc(m,pd,W,H,a)", [m, du["phu_de"], W, H, anh])
                if r:
                    f = ra / f"{m['id']}.png"
                    f.write_bytes(base64.b64decode(r["png"].split(",", 1)[1]))
                    out[m["id"]] = (f, r["x"], r["y"], r["w"], r["h"])
        finally:
            b.close()
    return out


def _bieu_thuc(m: dict, x: float, y: float, W: int, H: int) -> tuple:
    """Vị trí x, y (biểu thức ffmpeg theo t) có chuyển động. Phải khớp hàm chuyenDong() trong ve.js."""
    ex, ey = f"{x:.1f}", f"{y:.1f}"
    p = f"clip((t-{m['bd']:.3f})/0.35,0,1)"
    vao, lap = m.get("vao") or "", m.get("lap_cd") or ""
    if vao == "len":
        ey += f"+(1-{p})*{H * 0.12:.1f}"
    elif vao == "xuong":
        ey += f"-(1-{p})*{H * 0.12:.1f}"
    elif vao == "trai":
        ex += f"-(1-{p})*{W * 0.6:.1f}"
    elif vao == "phai":
        ex += f"+(1-{p})*{W * 0.6:.1f}"
    if lap == "nhun":
        ey += f"+{H * 0.008:.2f}*sin((t-{m['bd']:.3f})*7)"
    elif lap == "lac":
        ex += f"+{W * 0.012:.2f}*sin((t-{m['bd']:.3f})*7)"
    return ex, ey


def xuat(viec: dict, thu_muc: Path, S: dict, log=print) -> Path:
    """Xuất dự án edit ra MP4 đúng như màn hình edit."""
    du = copy.deepcopy(viec["edit"])
    for m in du["muc"]:
        if m.get("ca_video"):
            m["bd"], m["kt"] = 0, tong_dai(du)
    td = Path(thu_muc)
    goc = td / "goc.mp4"
    info = probe(str(goc))
    W, H = reup.co_xuat(S, info["width"], info["height"])  # chữ, hình vẽ thẳng ở cỡ này nên 2K / 4K vẫn sắc nét
    dai = tong_dai(du)
    hinh = sum((x["e"] - x["s"]) / (x.get("toc") or 1) for x in du["doan"])
    co_tieng = "Audio:" in reup._run([_ffmpeg(), "-hide_banner", "-i", str(goc)]).stderr.decode("utf-8", "ignore")
    log("   Trộn giọng, nhạc...")
    tieng = _tron_tieng(du, td, dai, co_tieng)
    log("   Vẽ chữ và thành phần...")
    png = _ve(du, W, H, td, viec.get("ten") or "")

    vao = ["-i", str(goc), "-i", str(tieng)]
    n_vao = 2
    f = []
    ds = du["doan"]
    f.append(f"[0:v]setsar=1,fps=30,split={len(ds)}" + "".join(f"[g{i}]" for i in range(len(ds))))
    for i, d in enumerate(ds):
        f.append(f"[g{i}]trim=start={d['s']}:end={d['e']},setpts=(PTS-STARTPTS)/{d.get('toc') or 1}[d{i}]")
    k = float(du.get("zoom") or 1)
    duoi = f"concat=n={len(ds)}:v=1:a=0,fps=30"
    if k > 1.001:
        duoi += f",scale={int(W * k) // 2 * 2}:{int(H * k) // 2 * 2}:flags=lanczos,crop={W}:{H}"
    else:
        duoi += f",scale={W}:{H}:flags=lanczos"
    if du.get("lat"):
        duoi += ",hflip"
    if dai > hinh + 0.05:
        duoi += f",tpad=stop_mode=clone:stop_duration={dai - hinh + 0.2:.2f}"
    f.append("".join(f"[d{i}]" for i in range(len(ds))) + duoi + "[v]")
    cur, z = "v", 0
    thu_tu = {x["id"]: i for i, x in enumerate(du["lop"])}
    muc = [m for m in du["muc"] if m["loai"] != "nhac" and m["bd"] < dai and m["kt"] > m["bd"]]
    muc.sort(key=lambda m: -thu_tu.get(m["lop"], 0))  # sắp ổn định: lớp dưới vẽ trước, cùng lớp theo thứ tự thêm
    for m in muc:
        if m["loai"] == "sub":  # chuyển động của phụ đề đặt chung ở phu_de
            m = {**m, "vao": du["phu_de"].get("vao", ""), "lap_cd": du["phu_de"].get("lap_cd", "")}
        bat = f"enable='between(t,{m['bd']:.3f},{m['kt'] - 0.001:.3f})'"
        z += 1
        if m["loai"] == "mo":
            ww, hh = max(8, int(m["w"] * W) // 2 * 2), max(8, int(m["h"] * H) // 2 * 2)
            ww, hh = min(ww, W), min(hh, H)
            X = max(0, min(W - ww, int((m["x"] - m["w"] / 2) * W))) // 2 * 2
            Y = max(0, min(H - hh, int((m["y"] - m["h"] / 2) * H))) // 2 * 2
            r0 = max(2, int(m.get("manh", 60) / 100 * W * 0.045))
            r, rc = max(1, min(r0, min(ww, hh) // 2 - 1)), max(1, min(r0 // 2, min(ww, hh) // 4 - 1))
            f.append(f"[{cur}]split[a{z}][b{z}];[b{z}]crop={ww}:{hh}:{X}:{Y},boxblur=luma_radius={r}:luma_power=3:"
                     f"chroma_radius={rc}:chroma_power=3[m{z}];[a{z}][m{z}]overlay={X}:{Y}:{bat}[c{z}]")
        elif m["loai"] == "vid":
            tep = _tep_vid(m)
            if not tep.exists():
                continue
            w = max(4, int(m["w"] * W) // 2 * 2)
            h = max(4, int(w / (m.get("tl") or 1)) // 2 * 2)
            giai = ["-c:v", "libvpx-vp9"] if tep.suffix == ".webm" else []
            if m.get("s") or m.get("lap"):  # có bỏ đoạn: nối từng khúc
                kh = _nguon(m, probe(str(tep))["duration"], m["kt"] - m["bd"] + 0.1)
                for i, (s, d) in enumerate(kh):
                    vao += ["-ss", f"{s:.3f}", "-t", f"{d:.3f}", *giai, "-i", str(tep)]
                    f.append(f"[{n_vao + i}:v]setpts=PTS-STARTPTS[n{z}_{i}]")
                f.append("".join(f"[n{z}_{i}]" for i in range(len(kh))) + f"concat=n={len(kh)}:v=1:a=0[n{z}]")
                n_vao += len(kh) - 1
                dau = f"[n{z}]"
            else:
                vao += ["-stream_loop", "-1", *giai, "-i", str(tep)]
                dau = f"[{n_vao}:v]"
            c = [f"{dau}setpts=PTS-STARTPTS", f"trim=duration={m['kt'] - m['bd'] + 0.1:.3f}",
                 f"setpts=PTS+{m['bd']:.3f}/TB", f"scale={w}:{h}", "format=yuva444p"]
            n_vao += 1
            xn = m.get("xoa_nen")
            if xn:
                mau = xn["mau"].lstrip("#")
                c.append(f"chromakey=0x{mau}:{max(0.01, xn['do']):.3f}:{xn.get('bien', 0.06):.3f}")
                r_, g_, b_ = (int(mau[i:i + 2], 16) for i in (0, 2, 4))
                if xn.get("khu") and max(g_, b_) > r_ + 40:
                    c.append(f"format=gbrap,despill=type={'green' if g_ >= b_ else 'blue'}")
            if m.get("lat"):
                c.append("hflip")
            goc_x = float(m.get("goc") or 0)
            if abs(goc_x) > 0.1:
                a = goc_x * 3.14159265 / 180
                c.append(f"format=rgba,rotate={a:.5f}:c=none:ow=rotw({a:.5f}):oh=roth({a:.5f})")
            if (m.get("mo") or 1) < 0.99:
                c.append(f"format=rgba,colorchannelmixer=aa={m['mo']:.2f}")
            c.append(_vao_mo(m))
            f.append(",".join(x for x in c if x) + f"[m{z}]")
            ex, ey = _bieu_thuc(m, m["x"] * W, m["y"] * H, W, H)
            f.append(f"[{cur}][m{z}]overlay=x='{ex}-w/2':y='{ey}-h/2':eval=frame:eof_action=pass:{bat}[c{z}]")
        elif m["id"] in png:
            tep, x, y, w, h = png[m["id"]]
            if m.get("vao") in ("mo", "to"):  # hiện dần / phóng to: cần ảnh chạy theo thời gian
                vao += ["-loop", "1", "-framerate", "30", "-t", f"{m['kt'] - m['bd'] + 0.1:.3f}", "-i", str(tep)]
                loc = [f"[{n_vao}:v]format=rgba,setpts=PTS+{m['bd']:.3f}/TB", _vao_mo(m)]
            else:
                vao += ["-i", str(tep)]
                loc = [f"[{n_vao}:v]format=rgba"]
            n_vao += 1
            f.append(",".join(q for q in loc if q) + f"[m{z}]")
            ex, ey = _bieu_thuc(m, x + w / 2, y + h / 2, W, H)
            f.append(f"[{cur}][m{z}]overlay=x='{ex}-w/2':y='{ey}-h/2':eval=frame:{bat}[c{z}]")
        else:
            continue
        cur = f"c{z}"
    f.append(f"[{cur}]format=yuv420p[vo]")
    kb = td / "edit_loc.txt"  # bộ lọc dài: để trong file cho khỏi vượt giới hạn độ dài lệnh của Windows
    kb.write_text(";\n".join(f), encoding="utf-8")
    reup.KQ_DIR.mkdir(parents=True, exist_ok=True)
    ten = re.sub(r"[^\w\- ]", "", (viec.get("ten") or viec["id"]))[:50].strip() or viec["id"]
    out = reup.KQ_DIR / f"{time.strftime('%Y%m%d')}_{ten}.mp4"
    tam = td / "edit_ra.mp4"
    log(f"   Ghép video {dai:.0f} giây, {len(muc)} thành phần...")
    sau = ["-map", "[vo]", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a",
           "192k", "-movflags", "+faststart", "-t", f"{dai:.2f}", str(tam)]
    for co in ("-filter_complex_script", "-/filter_complex"):  # ffmpeg 8 bỏ kiểu đầu
        p = subprocess.run([_ffmpeg(), "-y", "-v", "error", *vao, co, str(kb), *sau], capture_output=True,
                           creationflags=reup._NO_WINDOW)
        err = p.stderr.decode("utf-8", "ignore")
        if p.returncode == 0 or "Unrecognized option" not in err:
            break
    if p.returncode or not tam.exists():
        raise RuntimeError("Xuất video edit lỗi: " + err[-900:])
    shutil.move(str(tam), str(out))
    shutil.rmtree(td / "edit_hinh", ignore_errors=True)
    return out


def _vao_mo(m: dict) -> str:
    """Bộ lọc cho kiểu vào 'mờ dần' và 'phóng to'. Phải khớp hàm chuyenDong() trong ve.js."""
    if m.get("vao") == "mo":
        return f"format=rgba,fade=t=in:st={m['bd']:.3f}:d=0.35:alpha=1"
    if m.get("vao") == "to":
        s = f"(0.3+0.7*clip((t-{m['bd']:.3f})/0.35,0,1))"
        return f"scale=w='max(2,iw*{s})':h='max(2,ih*{s})':eval=frame"
    return ""
