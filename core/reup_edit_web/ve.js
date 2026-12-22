/* Hàm vẽ dùng CHUNG cho màn hình edit và lúc xuất video (core/reup_edit.py mở ve.html trong Chrome ẩn).
   Sửa cách vẽ ở đây là đổi cả hai nơi. Vị trí / cỡ là tỉ lệ khung hình; co, vien_day tính theo %. */
const PHONG = ["Arial", "Be Vietnam Pro", "Montserrat SX", "Baloo 2", "Oswald", "Anton", "Bangers", "Lobster", "Pacifico",
  "Tahoma", "Segoe UI", "Verdana", "Times New Roman"];
/* Arial Black, Impact của Windows thiếu chữ có dấu (ấ, ớ, ư, ế...): dự án cũ lỡ chọn thì vẽ bằng phông gần giống. */
const PHONG_THAY = {"Arial Black": "Montserrat SX", "Impact": "Anton"};

function rgba(hex, a) {
  const h = (hex || "#000000").replace("#", "");
  return `rgba(${parseInt(h.slice(0, 2), 16)},${parseInt(h.slice(2, 4), 16)},${parseInt(h.slice(4, 6), 16)},${a == null ? 1 : a})`;
}
function phongCua(k, px) { return `${k.nghieng ? "italic " : ""}${k.dam === false ? 500 : 800} ${px}px "${PHONG_THAY[k.font] || k.font || "Arial"}", Arial, sans-serif`; }

function hopBo(c, x, y, w, h, r) {
  r = Math.max(0, Math.min(r, w / 2, h / 2));
  c.beginPath(); c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r);
  c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
}

function chiaDong(c, chu, toiDa) {
  const ra = [];
  for (const doan of String(chu || "").split("\n")) {
    let d = "";
    for (const tu of doan.split(/\s+/).filter(Boolean)) {
      const thu = d ? d + " " + tu : tu;
      if (d && c.measureText(thu).width > toiDa) { ra.push(d); d = tu; } else d = thu;
    }
    ra.push(d);
  }
  return ra;
}

/* Vẽ chữ quanh tâm (0,0) của ctx. Trả về {w,h}. */
function veChu(c, W, H, chu, k) {
  const px = Math.max(4, (k.co || 4) / 100 * H);
  c.font = phongCua(k, px); c.textAlign = "center"; c.textBaseline = "alphabetic"; c.lineJoin = "round";
  const dong = chiaDong(c, k.hoa ? String(chu || "").toUpperCase() : chu, (k.rong || 0.9) * W);
  const lh = px * 1.24, rongs = dong.map(d => c.measureText(d).width), cao = lh * dong.length;
  const dx = px * 0.28, dy = px * 0.1, bw = Math.max(...rongs, 1);
  if (k.nen) {
    c.fillStyle = rgba(k.nen, k.nen_mo == null ? 1 : k.nen_mo);
    const r = (k.bo || 0) / 100 * px;
    if (k.nen_kieu === "dong") {  // ôm sát từng dòng: gộp thành 1 đường để chỗ chồng nhau không bị đậm màu
      const p = new Path2D();
      dong.forEach((d, i) => {
        if (!d) return;
        const w = rongs[i] + dx * 2, y = -cao / 2 + i * lh - (i ? 0 : dy);
        const h = lh + (i ? 0 : dy) + (i === dong.length - 1 ? dy : 0.6);
        r ? p.roundRect(-w / 2, y, w, h, Math.min(r, h / 2)) : p.rect(-w / 2, y, w, h);
      });
      c.fill(p);
    } else { hopBo(c, -bw / 2 - dx * 1.3, -cao / 2 - dy * 2, bw + dx * 2.6, cao + dy * 4, r); c.fill(); }
  }
  dong.forEach((d, i) => {
    const y = -cao / 2 + i * lh + lh * 0.5 + px * 0.355;
    const vien = (k.vien && k.vien_day) ? k.vien_day / 100 * px * 2 : 0;
    if (k.bong === "noi") {
      c.fillStyle = c.strokeStyle = k.bong_mau || "#000000";
      const n = Math.max(2, Math.round(px * 0.09));
      for (let j = n; j > 0; j--) { if (vien) { c.lineWidth = vien; c.strokeText(d, j, y + j); } c.fillText(d, j, y + j); }
    }
    c.save();
    if (k.bong === "mem") { c.shadowColor = "rgba(0,0,0,.65)"; c.shadowBlur = px * 0.16; c.shadowOffsetY = px * 0.05; }
    if (k.bong === "neon") { c.shadowColor = k.bong_mau || k.mau; c.shadowBlur = px * 0.45; }
    if (vien) { c.lineWidth = vien; c.strokeStyle = k.vien; c.strokeText(d, 0, y); if (k.bong !== "neon") c.shadowColor = "transparent"; }
    c.fillStyle = k.mau || "#FFFFFF"; c.fillText(d, 0, y);
    if (k.bong === "neon") c.fillText(d, 0, y);
    c.restore();
  });
  return {w: bw + dx * 2.6, h: cao + dy * 4};
}

function veKhoi(c, W, H, m) {
  const w = m.w * W, h = m.h * H; c.fillStyle = c.strokeStyle = m.mau || "#FFD900";
  if (m.hinh === "tron") { c.beginPath(); c.ellipse(0, 0, w / 2, h / 2, 0, 0, 7); c.fill(); }
  else if (m.hinh === "khung" || m.hinh === "vong") {
    c.lineWidth = Math.max(2, W * 0.009);
    if (m.hinh === "vong") { c.beginPath(); c.ellipse(0, 0, w / 2, h / 2, 0, 0, 7); } else hopBo(c, -w / 2, -h / 2, w, h, (m.bo || 0) / 100 * W * 0.1);
    c.stroke();
  } else if (m.hinh === "mui_ten") {
    const d = Math.min(w * 0.45, h);
    c.beginPath(); c.moveTo(-w / 2, -h * 0.2); c.lineTo(w / 2 - d, -h * 0.2); c.lineTo(w / 2 - d, -h / 2); c.lineTo(w / 2, 0);
    c.lineTo(w / 2 - d, h / 2); c.lineTo(w / 2 - d, h * 0.2); c.lineTo(-w / 2, h * 0.2); c.closePath(); c.fill();
  } else { hopBo(c, -w / 2, -h / 2, w, h, (m.bo || 0) / 100 * W * 0.1); c.fill(); }
  return {w, h};
}

/* Xóa nền theo màu, cùng công thức với bộ lọc chromakey + despill của ffmpeg. */
function xoaNen(anh, xn) {
  const p = anh.data, h = xn.mau.replace("#", ""), R = parseInt(h.slice(0, 2), 16), G = parseInt(h.slice(2, 4), 16), B = parseInt(h.slice(4, 6), 16);
  const U = -0.169 * R - 0.331 * G + 0.5 * B, V = 0.5 * R - 0.419 * G - 0.081 * B, bien = xn.bien == null ? 0.06 : xn.bien;
  const khu = xn.khu && Math.max(G, B) > R + 40 ? (G >= B ? 1 : 2) : 0;
  for (let i = 0; i < p.length; i += 4) {
    const r = p[i], g = p[i + 1], b = p[i + 2];
    const du = -0.169 * r - 0.331 * g + 0.5 * b - U, dv = 0.5 * r - 0.419 * g - 0.081 * b - V;
    const d = Math.sqrt((du * du + dv * dv) / 130050);
    const a = bien > 0.0001 ? Math.min(1, Math.max(0, (d - xn.do) / bien)) : (d > xn.do ? 1 : 0);
    p[i + 3] = p[i + 3] * a;
    if (khu === 1) p[i + 1] = g - Math.max(0, g - (r + b) / 2);
    else if (khu === 2) p[i + 2] = b - Math.max(0, b - (r + g) / 2);
  }
  return anh;
}
const _tam = document.createElement("canvas");
function veAnh(c, W, H, m, nguon, nw, nh) {
  const w = m.w * W, h = w / (m.tl || nw / nh);
  let ng = nguon;
  if (m.xoa_nen) {
    const k = Math.min(1, Math.max(w / nw, 0.05)); _tam.width = Math.max(2, Math.round(nw * k)); _tam.height = Math.max(2, Math.round(nh * k));
    const t = _tam.getContext("2d", {willReadFrequently: true}); t.drawImage(nguon, 0, 0, _tam.width, _tam.height);
    t.putImageData(xoaNen(t.getImageData(0, 0, _tam.width, _tam.height), m.xoa_nen), 0, 0); ng = _tam;
  }
  if (m.lat) c.scale(-1, 1);
  c.drawImage(ng, -w / 2, -h / 2, w, h);
  return {w, h};
}

/* Độ lệch / độ mờ / độ phóng theo thời gian. Phải khớp _bieu_thuc() và _vao_mo() trong reup_edit.py. */
function chuyenDong(m, t, W, H) {
  const r = {dx: 0, dy: 0, a: 1, s: 1}, p = Math.min(1, Math.max(0, (t - m.bd) / 0.35));
  if (m.vao === "mo") r.a = p; else if (m.vao === "to") r.s = 0.3 + 0.7 * p;
  else if (m.vao === "len") r.dy = (1 - p) * 0.12 * H; else if (m.vao === "xuong") r.dy = -(1 - p) * 0.12 * H;
  else if (m.vao === "trai") r.dx = -(1 - p) * 0.6 * W; else if (m.vao === "phai") r.dx = (1 - p) * 0.6 * W;
  if (m.lap_cd === "nhun") r.dy += 0.008 * H * Math.sin((t - m.bd) * 7);
  else if (m.lap_cd === "lac") r.dx += 0.012 * W * Math.sin((t - m.bd) * 7);
  return r;
}

/* Vẽ 1 thành phần tĩnh ở đúng chỗ. nguon = ảnh (cho loại anh/vid). Trả về {x,y,w,h,goc} theo điểm ảnh. */
function veMuc(c, W, H, m, pd, nguon, cd) {
  cd = cd || {dx: 0, dy: 0, a: 1, s: 1};
  const k = m.loai === "sub" ? pd : m, x = k.x * W + cd.dx, y = k.y * H + cd.dy, goc = k.goc || 0;
  c.save(); c.translate(x, y); if (goc) c.rotate(goc * Math.PI / 180);
  if (cd.s !== 1) c.scale(cd.s, cd.s);
  c.globalAlpha = (k.mo == null ? 1 : k.mo) * cd.a;
  let b;
  if (m.loai === "sub" || m.loai === "chu") b = veChu(c, W, H, m.chu, k);
  else if (m.loai === "hinh_khoi") b = veKhoi(c, W, H, m);
  else b = veAnh(c, W, H, m, nguon, nguon.videoWidth || nguon.naturalWidth, nguon.videoHeight || nguon.naturalHeight);
  c.restore();
  return {x, y, w: b.w, h: b.h, goc};
}

/* Dùng lúc xuất: vẽ 1 thành phần ở cỡ thật, cắt sát mép, trả PNG. */
async function xuatMuc(m, pd, W, H, duLieuAnh) {
  const k = m.loai === "sub" ? pd : m;
  if (k.font) { try { await document.fonts.load(phongCua(k, 40), m.chu || "a"); } catch (e) {} }
  let im = null;
  if (duLieuAnh) { im = new Image(); im.src = duLieuAnh; await im.decode(); }
  const cv = document.createElement("canvas"); cv.width = W; cv.height = H;
  const c = cv.getContext("2d", {willReadFrequently: true});
  veMuc(c, W, H, m, pd, im);
  const d = new Uint32Array(c.getImageData(0, 0, W, H).data.buffer);
  let x0 = W, y0 = H, x1 = -1, y1 = -1;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (d[y * W + x] >>> 24) {
    if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; y1 = y;
  }
  if (x1 < 0) return null;
  const w = x1 - x0 + 1, h = y1 - y0 + 1, o = document.createElement("canvas"); o.width = w; o.height = h;
  o.getContext("2d").drawImage(cv, -x0, -y0);
  return {png: o.toDataURL("image/png"), x: x0, y: y0, w, h};
}
