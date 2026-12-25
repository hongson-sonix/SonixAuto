/* Màn hình edit của Xưởng Reup. Nhận dự án từ Python (reup_edit_ui.py), gửi lại dự án + việc cần làm. */
"use strict";
const $ = s => document.querySelector(s), id8 = () => Math.random().toString(16).slice(2, 10);
const kep = (x, a, b) => Math.min(b, Math.max(a, x)), sao = o => JSON.parse(JSON.stringify(o)), tron = (x, n = 2) => +(+x).toFixed(n);
const gui = (type, d) => parent.postMessage({isStreamlitMessage: true, type, ...d}, "*");

let A = null, D = null, ban = "", chon = null, t = 0, dangChay = false, tab = "tp", ptab = "sub", pps = 0, bat = false;
let lui = [], toi = [], hen = null, so = 0, vung = {}, keo = null, canhGiua = {x: false, y: false};
const v = $("#v"), goc = $("#tieng_goc"), cv = $("#cv"), cx = cv.getContext("2d", {willReadFrequently: false});
const phuongTien = {}, tieng = {}, phien = id8();

/* ---------- nói chuyện với app ---------- */
function goiApp(viec, them) { clearTimeout(hen); gui("streamlit:setComponentValue", {value: {n: phien + (++so), viec, id: A.id, du_an: D, ten_video: A.ten, ...them}, dataType: "json"}); }
let ngheN = "";
function choApp(chu) { dung(); $("#che_chu").textContent = chu; $("#che").style.display = "flex"; }
function daDoi(nhe) {
  caVideo();
  $("#luu_tt").textContent = "Đang lưu..."; clearTimeout(hen);
  hen = setTimeout(() => { goiApp("luu"); if (!$("#luu_tt").style.color) $("#luu_tt").textContent = "Đã lưu"; }, 500);
  if (!nhe) veHet(); else { veTimeline(); if (tab === "chu") veTrai(); }
}
function caVideo() { const n = tron(tong()); D.muc.forEach(m => { if (m.ca_video) { m.bd = 0; m.kt = n; } }); }  // phần «hiện suốt video» luôn dài bằng cả video
function nho() { lui.push(JSON.stringify(D)); if (lui.length > 80) lui.shift(); toi = []; }
function quayLai(tu, sang) { if (!tu.length) return; sang.push(JSON.stringify(D)); D = JSON.parse(tu.pop()); if (chon && !tim(chon)) chon = null; dongBo(); daDoi(); }

window.addEventListener("message", e => {
  if (e.data.type !== "streamlit:render") return;
  const a = e.data.args; if (!a || !a.du_an) return;
  nhanXong(a.nhan); if (a.nghe && a.nghe.n !== ngheN) { ngheN = a.nghe.n; if (ngheN.startsWith(phien)) ngheThu(a.nghe.url); } if (a.bao) baoNho(a.bao);
  const khac = !A || a.id !== A.id, moi = khac || a.ban !== ban; A = a;
  if (!boCuc) { boCuc = {...a.bo_cuc}; datBoCuc(); }
  if (khac) { v.src = a.url.proxy; goc.src = a.url.proxy; lui = []; toi = []; t = 0; chon = null; }
  if (moi) {
    if (!khac) nho();
    ban = a.ban; D = a.du_an; [D.phu_de, ...D.muc].forEach(m => { if (PHONG_THAY[m.font]) m.font = PHONG_THAY[m.font]; }); D.muc.forEach(m => { m.mo == null && m.loai !== "sub" && (m.mo = 1); }); caVideo();
    $("#che").style.display = "none"; if (chon && !tim(chon)) chon = null;
    Promise.all(PHONG.map(f => document.fonts.load(`800 40px "${f}"`, "ấ").catch(() => 0))).then(veHet); veHet();
  } else if (tab !== "chu") veTrai();
  if (document.activeElement !== $("#ten")) $("#ten").value = a.ten || "";
});

/* Nhập file vào kho: gửi từng khúc 6 MB qua app, khúc nào app nhận rồi mới gửi khúc sau. */
let choNhan = null;
function nhanXong(n) { if (n && choNhan && n.ma === choNhan.ma && n.phan === choNhan.phan) { const c = choNhan; choNhan = null; c.xong(n); } }
async function nhapFile(ds) {
  ds = [...ds]; if (!ds.length) return; const KHUC = 6e6, loi = []; let coNhac = false, coHinh = false;
  for (const f of ds) {
    const ma = id8() + id8(), tongP = Math.max(1, Math.ceil(f.size / KHUC)); let kq;
    for (let i = 0; i < tongP; i++) {
      choApp(i === tongP - 1 ? `Đang xử lý ${f.name}...` : `Đang nhập ${f.name}: ${Math.round(i / tongP * 100)}%`);
      const b64 = await new Promise(ok => { const r = new FileReader(); r.onload = () => ok(r.result.slice(r.result.indexOf(",") + 1)); r.readAsDataURL(f.slice(i * KHUC, (i + 1) * KHUC)); });
      kq = await new Promise(xong => { choNhan = {ma, phan: i, xong}; goiApp("nhap", {ma, phan: i, tong: tongP, ten_file: f.name, du_lieu: b64}); });
      if (kq.loi) break;
    }
    if (kq.loi) loi.push(`${f.name}: ${kq.loi}`); else if (kq.loai === "nhac") coNhac = true; else coHinh = true;
  }
  $("#che").style.display = "none"; goiApp("luu"); if (coHinh) tab = "tp"; else if (coNhac) tab = "nhac"; veTrai(); baoNho(loi.length ? loi.join(" · ") : `Đã nhập ${ds.length} file.`);
}

/* ---------- thời gian ---------- */
const daiHinh = () => D.doan.reduce((s, d) => s + (d.e - d.s) / (d.toc || 1), 0);
const tong = () => Math.max(daiHinh(), ...D.muc.filter(m => m.loai === "sub" && m.tieng).map(m => m.kt));
function taiGiay(x) { let c = 0; for (const d of D.doan) { const n = (d.e - d.s) / (d.toc || 1); if (x < c + n) return {d, s: d.s + (x - c) * (d.toc || 1), bd: c}; c += n; } const d = D.doan.at(-1); return {d, s: d.e - 0.04, bd: c, het: true}; }
const tim = i => D.muc.find(m => m.id === i) || D.doan.find(d => d.id === i);
const laDoan = i => D.doan.some(d => d.id === i);
const fmt = x => { x = Math.max(0, x); return `${Math.floor(x / 60)}:${String(Math.floor(x % 60)).padStart(2, "0")}.${Math.floor(x * 10 % 10)}`; };
const lopTT = i => D.lop.findIndex(l => l.id === i);

/* Đổi các đoạn video (cắt, xóa, tốc độ): dời mọi thành phần theo hình, câu nằm trong đoạn bị xóa thì xóa theo. */
function doiDoan(moi) {
  const cu = sao(D.doan), daiCu = daiHinh();
  const raSrc = x => { let c = 0; for (const d of cu) { const n = (d.e - d.s) / (d.toc || 1); if (x < c + n + 1e-6) return d.s + (x - c) * (d.toc || 1); c += n; } return cu.at(-1).e + (x - c); };
  const con = s => moi.some(d => s >= d.s - 1e-6 && s < d.e);
  const raMoi = s => { let c = 0; for (const d of moi) { if (s < d.s) return c; if (s <= d.e) return c + (s - d.s) / (d.toc || 1); c += (d.e - d.s) / (d.toc || 1); } return c; };
  D.doan = moi; const dai = daiHinh();
  D.muc = D.muc.filter(m => {
    if (m.ca_video) { m.bd = 0; m.kt = dai; return true; }
    const sb = raSrc(m.bd), sk = raSrc(Math.min(m.kt, daiCu)), n = m.kt - m.bd;
    if (m.loai === "sub") { if (!con(raSrc(Math.min((m.bd + m.kt) / 2, daiCu - 0.02)))) return false; m.bd = tron(raMoi(sb)); m.kt = tron(m.bd + n); return true; }
    m.bd = tron(raMoi(sb)); m.kt = tron(raMoi(sk)); return m.kt - m.bd > 0.15;
  });
  let c = 0; D.muc.filter(m => m.loai === "sub").sort((a, b) => a.bd - b.bd).forEach(m => { if (m.bd < c) { const n = m.kt - m.bd; m.bd = tron(c); m.kt = tron(c + n); } c = m.kt; });
  t = Math.min(t, tong());
}

/* ---------- phát ---------- */
const khoCua = m => (A.kho || []).find(x => x.tep === m.tep) || {};
/* Video nhân vật / nhạc: s = bắt đầu lấy từ giây nào của file, lap = hết file thì lặp lại từ giây nào. Phải khớp _nguon() trong reup_edit.py. */
const coNguon = m => m.loai === "vid" || m.loai === "nhac";
function giayNguon(m, u) { const n = khoCua(m).dai || 1e9, s = m.s || 0, dau = n - s, lap = m.lap || 0; return u < dau ? s + u : lap + (u - dau) % Math.max(0.1, n - lap); }
function boDau(m, dt, s0 = m.s || 0, lap0 = m.lap || 0) {  // dời điểm bắt đầu đi dt giây; phần bị bỏ không hiện lại khi lặp
  if (!coNguon(m)) return; const n = khoCua(m).dai || 1e9, s = dt <= 0 ? Math.max(0, s0 + dt) : giayNguon({...m, s: s0, lap: lap0}, dt);
  m.s = tron(s, 3); m.lap = dt > 0 && s0 + dt >= n || n - s < 5 ? Math.min(lap0, m.s) : m.s;
}
const tepVe = m => m.tach && khoCua(m).tach || m.tep;  // video đã tách người thì dùng bản nền trong suốt
function pt(tep) {
  if (!phuongTien[tep]) {
    const k = (A.kho || []).find(x => x.tep === tep || x.tach === tep), u = A.url.kho[tep]; if (!u) return null;
    let e; if (k && k.loai === "vid") { e = document.createElement("video"); e.muted = true; e.loop = true; e.playsInline = true; e.preload = "auto"; e.addEventListener("seeked", veKhung); e.addEventListener("loadeddata", veKhung); }
    else { e = new Image(); e.onload = veKhung; }
    e.src = u; phuongTien[tep] = e;
  }
  return phuongTien[tep];
}
function am(khoa, url, lap) { if (!tieng[khoa] || tieng[khoa]._u !== url) { tieng[khoa] && tieng[khoa].pause(); const a = new Audio(url); a._u = url; a.preload = "auto"; a.loop = !!lap; tieng[khoa] = a; } return tieng[khoa]; }
function dongBo(cuong) {  // đưa hình và tiếng về đúng thời điểm t
  if (!D) return;
  const q = taiGiay(t), toc = q.d.toc || 1, le = Math.abs(v.currentTime - q.s);
  if (v.playbackRate !== toc) v.playbackRate = toc;
  if (dangChay && !q.het) { if (le > 0.25 || cuong) v.currentTime = q.s; if (v.paused) v.play().catch(() => 0); }
  else { v.pause(); if (le > 0.02) v.currentTime = q.s; }
  const g = D.am.goc || 0;
  if (dangChay && g > 0 && !q.het) { goc.volume = Math.min(1, g); goc.playbackRate = toc; if (Math.abs(goc.currentTime - q.s) > 0.3 || cuong) goc.currentTime = q.s; if (goc.paused) goc.play().catch(() => 0); } else goc.pause();
  for (const m of D.muc) {
    if (m.loai === "vid") {
      const tep = tepVe(m), e = pt(tep); if (!e || !e.duration) continue; const trong = t >= m.bd && t < m.kt, s = Math.min(giayNguon(m, t - m.bd), e.duration - 0.02);
      if (!trong && D.muc.some(q => q !== m && q.loai === "vid" && dangHien(q) && tepVe(q) === tep)) continue;  // khúc khác của cùng file đang phát
      if (trong && dangChay && e._m !== m.id) { e._m = m.id; e.currentTime = s; }
      if (trong && dangChay) { if (Math.abs(e.currentTime - s) > 0.4 && Math.abs(e.currentTime - s) < e.duration - 0.4 || cuong) e.currentTime = s; if (e.paused) e.play().catch(() => 0); }
      else { e.pause(); if (trong && Math.abs(e.currentTime - s) > 0.05) e.currentTime = s; }
    } else if (m.loai === "nhac" || m.loai === "sub" && m.tieng) {
      const nh = m.loai === "nhac", u = nh ? A.url.kho[m.tep] : A.url.giong[m.tieng]; if (!u) continue;
      const a = am(m.id, u, nh), r = nh ? 1 : (m.toc || 1), het = nh ? m.kt : m.bd + (m.dai || 0) / r;
      if (dangChay && t >= m.bd && t < het) {
        a.volume = kep(nh ? (m.am == null ? 0.3 : m.am) : (D.am.giong == null ? 1 : D.am.giong), 0, 1); a.playbackRate = r;
        const s = nh ? giayNguon(m, t - m.bd) : (t - m.bd) * r;
        if (a.paused || cuong) { if (Math.abs(a.currentTime - s) > 0.15) a.currentTime = s; a.play().catch(() => 0); } else if (Math.abs(a.currentTime - s) > 0.35 && (!nh || Math.abs(a.currentTime - s) < (a.duration || 1e9) - 0.5)) a.currentTime = s;
      } else if (!a.paused) a.pause();
    }
  }
}
let moc = 0;
function chay() { tatNghe(); if (t >= tong() - 0.05) t = 0; dangChay = true; moc = performance.now(); $("#b_chay").textContent = "⏸"; dongBo(true); requestAnimationFrame(nhip); }
function dung() { dangChay = false; $("#b_chay").textContent = "▶"; if (D) { dongBo(); veKhung(); } }
function nhip(now) {
  if (!dangChay) return;
  t += Math.min(0.2, (now - moc) / 1000); moc = now;
  if (t >= tong()) { t = tong(); dung(); return; }
  dongBo(); veKhung(); datVach(true); danhDauCau(true); requestAnimationFrame(nhip);
}
function denGiay(x) { t = kep(x, 0, tong()); dongBo(true); veKhung(); datVach(); danhDauCau(); }
v.addEventListener("seeked", () => veKhung()); v.addEventListener("loadeddata", () => { veKhung(); });

/* ---------- vẽ khung xem ---------- */
function coKhung() {
  const q = D.W / D.H; $("#app").className = q > 1.2 ? "ngang" : q > 0.8 ? "vuong" : "";
  const b = $("#khung").getBoundingClientRect(), k = Math.min((b.width - 16) / D.W, (b.height - 16) / D.H), d = Math.min(2, devicePixelRatio || 1);
  const w = Math.max(80, Math.round(D.W * k)), h = Math.max(80, Math.round(D.H * k));
  if (cv.width !== Math.round(w * d) || cv.height !== Math.round(h * d)) { cv.width = Math.round(w * d); cv.height = Math.round(h * d); cv.style.width = w + "px"; cv.style.height = h + "px"; }
}
const dangHien = m => t >= m.bd && t < m.kt;
function veKhung() {
  if (!D || !cv.width) return;
  const W = cv.width, H = cv.height; vung = {};
  cx.setTransform(1, 0, 0, 1, 0, 0); cx.fillStyle = "#000"; cx.fillRect(0, 0, W, H);
  if (v.readyState >= 2) { cx.save(); cx.translate(W / 2, H / 2); const z = D.zoom || 1; cx.scale(D.lat ? -z : z, z); cx.drawImage(v, -W / 2, -H / 2, W, H); cx.restore(); }
  const ds = D.muc.filter(m => m.loai !== "nhac" && dangHien(m)).map((m, i) => [lopTT(m.lop), i, m]).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
  for (const [, , m] of ds) {
    if (m.loai === "mo") {
      const w = m.w * W, h = m.h * H, x = m.x * W - w / 2, y = m.y * H - h / 2, r = Math.max(1, (m.manh || 60) / 100 * W * 0.04);
      cx.save(); cx.beginPath(); cx.rect(x, y, w, h); cx.clip(); cx.filter = `blur(${r}px)`; cx.drawImage(cv, 0, 0); cx.restore();
      vung[m.id] = {x: m.x * W, y: m.y * H, w, h, goc: 0}; continue;
    }
    let ng = null; if (m.loai === "anh" || m.loai === "vid") { ng = pt(tepVe(m)); if (!ng || (ng.videoWidth === undefined ? !ng.complete || !ng.naturalWidth : ng.readyState < 2)) continue; }
    const cd = chuyenDong(m.loai === "sub" ? {...D.phu_de, bd: m.bd} : m, t, W, H);
    vung[m.id] = veMuc(cx, W, H, m.loai === "sub" ? {...m, chu: m.chu.replace("{ten}", A.ten)} : m.chu ? {...m, chu: m.chu.replace("{ten}", A.ten)} : m, D.phu_de, ng, cd);
  }
  const b = vung[chon];
  if (b && !dangChay) {
    cx.save(); cx.translate(b.x, b.y); cx.rotate(b.goc * Math.PI / 180); const n = W / cv.clientWidth;
    cx.strokeStyle = "#fff"; cx.lineWidth = 1.5 * n; cx.setLineDash([6 * n, 4 * n]); cx.strokeRect(-b.w / 2, -b.h / 2, b.w, b.h); cx.setLineDash([]);
    cx.restore();
    const h = gocKeo(b, n); cx.fillStyle = "#14b8a6"; cx.strokeStyle = "#fff"; cx.lineWidth = 1.5 * n; cx.beginPath(); cx.arc(h.x, h.y, 7 * n, 0, 7); cx.fill(); cx.stroke();
  }
  cx.strokeStyle = "#22d3ee"; cx.lineWidth = 2;
  if (keo && canhGiua.x) { cx.beginPath(); cx.moveTo(W / 2, 0); cx.lineTo(W / 2, H); cx.stroke(); }
  if (keo && canhGiua.y) { cx.beginPath(); cx.moveTo(0, H / 2); cx.lineTo(W, H / 2); cx.stroke(); }
  $("#gio").textContent = `${fmt(t)} / ${fmt(tong())}`; $("#thanh").value = Math.round(t / Math.max(0.1, tong()) * 1000);
}

function gocKeo(b, n) { const g = b.goc * Math.PI / 180; return {x: kep(b.x + b.w / 2 * Math.cos(g) - b.h / 2 * Math.sin(g), 10 * n, cv.width - 10 * n), y: kep(b.y + b.w / 2 * Math.sin(g) + b.h / 2 * Math.cos(g), 10 * n, cv.height - 10 * n)}; }  // nút phóng to, luôn nằm trong hình

/* ---------- kéo thả trên khung xem ---------- */
const diem = e => { const r = cv.getBoundingClientRect(); return {x: (e.clientX - r.left) / r.width * cv.width, y: (e.clientY - r.top) / r.height * cv.height}; };
function trong(b, p, le = 0) { const g = -b.goc * Math.PI / 180, dx = p.x - b.x, dy = p.y - b.y; return Math.abs(dx * Math.cos(g) - dy * Math.sin(g)) <= b.w / 2 + le && Math.abs(dx * Math.sin(g) + dy * Math.cos(g)) <= b.h / 2 + le; }
cv.addEventListener("pointerdown", e => {
  if (!D) return; if (dangChay) dung();
  const p = diem(e), n = cv.width / cv.clientWidth; let b = vung[chon];
  if (b) { const {x: hx, y: hy} = gocKeo(b, n);
    if (Math.hypot(p.x - hx, p.y - hy) < 14 * n) { nho(); const k = kieuCua(tim(chon)); keo = {kieu: "to", k, m: tim(chon), d0: Math.hypot(p.x - b.x, p.y - b.y), w: k.w, h: k.h, co: k.co, p}; cv.setPointerCapture(e.pointerId); return; } }
  const ds = Object.keys(vung).map(tim).filter(Boolean).sort((a, b) => lopTT(a.lop) - lopTT(b.lop) || D.muc.indexOf(b) - D.muc.indexOf(a));
  let m = ds.find(m => m.id === chon && trong(vung[m.id], p) && m.loai !== "mo") || ds.find(m => trong(vung[m.id], p) && m.loai !== "mo") || ds.find(m => trong(vung[m.id], p));
  chonMuc(m ? m.id : null); if (!m) return;
  const k = kieuCua(m); keo = {kieu: "doi", k, m, x: k.x, y: k.y, p, nho: false}; cv.setPointerCapture(e.pointerId);
});
cv.addEventListener("pointermove", e => {
  if (!keo) return; const p = diem(e), k = keo.k;
  if (keo.kieu === "doi") {
    if (!keo.nho) { if (Math.hypot(p.x - keo.p.x, p.y - keo.p.y) < 3) return; nho(); keo.nho = true; }
    let x = keo.x + (p.x - keo.p.x) / cv.width, y = keo.y + (p.y - keo.p.y) / cv.height;
    canhGiua = {x: Math.abs(x - 0.5) < 0.012, y: Math.abs(y - 0.5) < 0.008}; if (canhGiua.x) x = 0.5; if (canhGiua.y) y = 0.5;
    k.x = tron(kep(x, -0.3, 1.3), 4); k.y = tron(kep(y, -0.3, 1.3), 4); if (k === D.phu_de) k.tu_y = false;
  } else {
    const b = vung[chon], loai = keo.m.loai;
    if (loai === "mo" || loai === "hinh_khoi") { k.w = tron(kep(Math.abs(p.x - k.x * cv.width) * 2 / cv.width, 0.02, 1.4), 4); k.h = tron(kep(Math.abs(p.y - k.y * cv.height) * 2 / cv.height, 0.01, 1.4), 4); }
    else { const s = Math.hypot(p.x - b.x, p.y - b.y) / Math.max(1, keo.d0); if (k.co) k.co = tron(kep(keo.co * s, 1, 30), 2); else k.w = tron(kep(keo.w * s, 0.03, 4), 4); }
  }
  veKhung();
});
cv.addEventListener("pointerup", () => { if (!keo) return; const doi = keo.kieu === "to" || keo.nho; keo = null; canhGiua = {x: false, y: false}; if (doi) daDoi(); else veKhung(); });
cv.addEventListener("dblclick", () => { const x = $(".cau.on textarea") || $("#pn textarea"); if (x) { x.focus(); x.select(); } });
const kieuCua = m => m.loai === "sub" ? D.phu_de : m;

/* ---------- thêm / xóa / cắt ---------- */
function lopMoi(ten, loai, bd, kt, gioi) {  // dùng lại lớp cùng loại còn trống chỗ, không thì thêm lớp mới lên trên cùng
  const cu = !gioi && D.lop.find(l => l.loai === loai && l.id !== "che" && l.ten === ten && !D.muc.some(m => m.lop === l.id && m.bd < kt - 0.01 && m.kt > bd + 0.01));
  if (cu) return cu.id;
  const l = {id: id8(), ten, loai}; loai === "nhac" ? D.lop.push(l) : D.lop.unshift(l); return l.id;
}
function them(ds, ten, caVideo) {
  nho(); const het = tong(); let bd = caVideo ? 0 : Math.min(t, het - 0.5), kt = caVideo ? het : Math.min(het, bd + 4), cuoi;
  bd = Math.max(0, tron(bd));
  ds.forEach((m, i) => { const x = {...sao(m), id: id8(), bd, kt: tron(kt), ca_video: !!caVideo}; x.mo == null && (x.mo = 1);
    x.lop = lopMoi(x.loai === "chu" ? "Chữ" : x.loai === "nhac" ? "Nhạc" : x.loai === "mo" ? "Làm mờ" : x.loai === "hinh_khoi" ? "Hình khối" : "Ảnh / nhân vật", x.loai === "nhac" ? "nhac" : "hinh", bd, kt); D.muc.push(x); cuoi = x; });
  chon = cuoi.id; ptab = "chinh"; if (dangChay) dung(); daDoi(); dongBo();
}
function donLop() { const co = new Set(D.muc.map(m => m.lop)); D.lop = D.lop.filter(l => l.id === "sub" || co.has(l.id)); }
function xoa() {
  if (!chon) return;
  if (laDoan(chon)) { if (D.doan.length < 2) { baoNho("Video chỉ còn 1 đoạn. Cắt ra trước (nút ✂) rồi mới xóa bớt được."); return; } nho(); doiDoan(D.doan.filter(d => d.id !== chon)); }
  else {
    nho(); const x = tim(chon); D.muc = D.muc.filter(m => m.id !== chon);
    if (x.loai === "sub" && dangKhop() && D.muc.some(m => m.loai === "sub" && m.tieng)) { donLop(); chon = null; khopHinh(true); return; }  // hình của câu bị xóa dồn vào câu liền trước
    if (coNguon(x)) {  // xóa 1 khúc đã tách: các khúc sau của cùng file dồn lên lấp chỗ trống, khúc cuối kéo dài cho đủ như cũ
      let cuoi = x.kt, k, sau = null; const n = x.kt - x.bd, da = new Set();
      while ((k = D.muc.find(m => !da.has(m) && m.tep === x.tep && m.lop === x.lop && Math.abs(m.bd - cuoi) < 0.05))) { da.add(k); cuoi = k.kt; k.bd = tron(k.bd - n); k.kt = tron(k.kt - n); sau = k; }
      if (sau) sau.kt = cuoi;
    }
    donLop();
  }
  chon = null; daDoi(); dongBo(true);
}
function cat() {
  const m = chon && !laDoan(chon) ? tim(chon) : null;
  if (m) {
    if (t <= m.bd + 0.1 || t >= m.kt - 0.1) { baoNho("Đưa vạch trắng vào giữa khối đang chọn rồi bấm Cắt."); return; }
    nho(); const b = sao(m); b.id = id8(); b.bd = tron(t); boDau(b, t - m.bd); b.ca_video = m.ca_video = false;
    if (m.loai === "sub") {  // chia chữ theo tỉ lệ thời gian, 2 nửa phải đọc lại giọng
      const tu = m.chu.split(/\s+/), n = kep(Math.round(tu.length * (t - m.bd) / (m.kt - m.bd)), 1, tu.length - 1);
      if (tu.length < 2) { lui.pop(); return; } m.chu = tu.slice(0, n).join(" "); b.chu = tu.slice(n).join(" "); m.doc_lai = true; b.tieng = ""; b.dai = 0;
    }
    m.kt = tron(t); D.muc.push(b); chon = b.id; daDoi(); return;
  }
  const q = taiGiay(t); if (q.het || q.s - q.d.s < 0.15 || q.d.e - q.s < 0.15) { baoNho("Vạch trắng sát mép quá, dời ra một chút rồi cắt."); return; }
  nho(); const i = D.doan.indexOf(q.d), b = {...q.d, id: id8(), s: tron(q.s, 3)}; q.d.e = b.s; D.doan.splice(i + 1, 0, b); chon = b.id; daDoi();
}
function nhanDoi() { const m = chon && tim(chon); if (!m || laDoan(chon) || m.loai === "sub") return; nho(); const b = {...sao(m), id: id8()}; if (b.x) { b.x = tron(b.x + 0.04, 4); b.y = tron(b.y + 0.03, 4); } b.lop = lopMoi(D.lop[lopTT(m.lop)].ten, D.lop[lopTT(m.lop)].loai, 0, 1e9, true); D.muc.push(b); chon = b.id; daDoi(); }
/* Ctrl + C / X / V. Nhớ trong localStorage: chép ở video này dán được sang video khác. */
let nhoChep = null;
function chep(cat_) {
  const m = chon && tim(chon); if (!m) { baoNho("Bấm chọn 1 khối trước rồi Ctrl + C."); return; }
  if (laDoan(chon)) { baoNho("Đoạn video gốc không chép được. Chọn chữ, ảnh, video nhân vật hoặc nhạc."); return; }
  nhoChep = {vid: A.id, m: sao(m), ten: (D.lop[lopTT(m.lop)] || {}).ten}; try { localStorage.setItem("sx_chep", JSON.stringify(nhoChep)); } catch (e) {}
  if (cat_) xoa(); baoNho(`Đã ${cat_ ? "cắt" : "chép"} «${TEN_K(m).slice(0, 30)}». Đưa vạch trắng tới chỗ cần rồi Ctrl + V.`);
}
function dan() {
  try { nhoChep = JSON.parse(localStorage.getItem("sx_chep")) || nhoChep; } catch (e) {}
  if (!nhoChep) { baoNho("Chưa chép gì. Bấm chọn 1 khối rồi Ctrl + C."); return; }
  const g = nhoChep.m, n = g.kt - g.bd, het = tong(), m = {...sao(g), id: id8(), ca_video: false};
  if (m.tep && !khoCua(m).tep) { baoNho("File của phần này đã bị xóa khỏi kho."); return; }
  const lop = D.lop.find(l => l.id === g.lop && nhoChep.vid === A.id) || (g.loai === "sub" ? D.lop.find(l => l.loai === "sub") : null), cung = lop ? D.muc.filter(q => q.lop === lop.id).sort((a, b) => a.bd - b.bd) : [];
  let bd = t, tran = het;
  if (coNguon(g) || g.loai === "sub") for (const q of cung) if (bd < q.kt - 0.01 && q.bd < bd + 0.2) bd = q.kt;  // vạch đang nằm trên khối có sẵn: dán nối ngay phía sau
  if (coNguon(g) || g.loai === "sub") { const sau = cung.find(q => q.bd >= bd - 0.01); if (sau) tran = Math.min(het, sau.bd); }
  const sub = g.loai === "sub"; if (sub && tran < het) { if (tran - bd < n - 0.05) { baoNho("Chỗ này không đủ dài cho câu phụ đề. Đưa vạch trắng tới chỗ trống hơn rồi dán."); return; } }
  else if (!sub && tran - bd < 0.2) { baoNho("Phía sau hết chỗ trống. Đưa vạch trắng tới chỗ khác rồi dán."); return; }
  nho(); m.bd = tron(bd); m.kt = tron(sub ? bd + n : Math.min(bd + n, tran));
  if (m.loai === "sub") { delete m.cau; if (nhoChep.vid !== A.id) { m.tieng = ""; m.dai = 0; } m.lop = lop.id; }
  else {
    const trong = lop && !cung.some(q => q.bd < m.kt - 0.01 && q.kt > m.bd + 0.01);
    m.lop = trong ? lop.id : lopMoi(nhoChep.ten || "Ảnh / nhân vật", g.loai === "nhac" ? "nhac" : "hinh", m.bd, m.kt);
    if (!trong && m.x != null && D.muc.some(q => q.loai === m.loai && q.x === m.x && q.y === m.y && q.bd < m.kt && q.kt > m.bd)) { m.x = tron(m.x + 0.04, 4); m.y = tron(m.y + 0.03, 4); }  // khỏi nằm đè khít lên bản cũ
  }
  if (dangChay) dung(); D.muc.push(m); chon = m.id; ptab = m.loai === "sub" ? "sub" : "chinh"; if (!dangHien(m)) t = m.bd + 0.005;
  daDoi(); dongBo(); datVach(); baoNho(`Đã dán ở ${fmt(m.bd)} - ${fmt(m.kt)}`);
}
function doiLop(h) { const m = chon && !laDoan(chon) && tim(chon); if (!m || m.loai === "nhac") return; const i = lopTT(m.lop), j = i + h; if (j < 0 || j >= D.lop.length || D.lop[j].loai === "nhac") return; nho(); [D.lop[i], D.lop[j]] = [D.lop[j], D.lop[i]]; daDoi(); }
let henBao; function baoNho(s) { const e = $("#luu_tt"); e.textContent = s; e.style.color = "#fbbf24"; clearTimeout(henBao); henBao = setTimeout(() => { e.style.color = ""; e.textContent = ""; }, Math.max(4500, s.length * 90)); }
function chonMuc(i) { chon = i; const m = i && tim(i); if (m) ptab = m.loai === "sub" ? (ptab === "kieu" ? "kieu" : "sub") : "chinh"; vePhai(); veTimeline(); veKhung(); }

/* ---------- cột trái ---------- */
const el = (tag, thuoc, ...con) => { const e = document.createElement(tag); for (const [k, x] of Object.entries(thuoc || {})) k.startsWith("on") ? e.addEventListener(k.slice(2), x) : k in e ? e[k] = x : e.setAttribute(k, x); e.append(...con.filter(c => c != null)); return e; };
function anhMau(ds, w = 300, h = 170) {  // ảnh xem trước 1 mẫu: vẽ thật rồi dồn vào giữa ô
  const c = document.createElement("canvas"); c.width = w; c.height = h; const g = c.getContext("2d"), W = 420, H = 747;
  const y = ds.map(m => m.y), o = document.createElement("canvas"); o.width = W; o.height = H; const og = o.getContext("2d");
  let y0 = H, y1 = 0; ds.forEach(m => { const b = veMuc(og, W, H, {mo: 1, ...m, chu: (m.chu || "").replace("{ten}", "Tên video")}, null, null); y0 = Math.min(y0, b.y - b.h / 2); y1 = Math.max(y1, b.y + b.h / 2); });
  y0 = Math.max(0, y0 - 14); y1 = Math.min(H, y1 + 14); const k = Math.min(w / W, h / (y1 - y0)); g.drawImage(o, 0, y0, W, y1 - y0, (w - W * k) / 2, (h - (y1 - y0) * k) / 2, W * k, (y1 - y0) * k); return c;
}
const HINH_TAB = {tp: '<path d="M3 6h6l2 2h10v11H3z"/>', nhac: '<path d="M9 18V5l11-2v13"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>', chu: '<path d="M5 7V4h14v3M12 4v16M9 20h6"/>', hinh: '<circle cx="8.5" cy="8.5" r="5"/><path d="M12 12h9v9h-9z"/>', khuon: '<path d="M6 3h12v18l-6-4-6 4z"/>'};
const nutNhap = () => el("button", {className: "nhap", textContent: "＋ Nhập ảnh / video / nhạc", title: "Lấy file trong máy. Nhập 1 lần, dùng được cho mọi video", onclick: () => $("#chon_file").click()});
function veTrai() {
  const nd = $("#nd"), cuon = nd.scrollTop; nd.innerHTML = "";
  $("#tabs").replaceChildren(...[["tp", "Tệp"], ["nhac", "Âm thanh"], ["chu", "Văn bản"], ["hinh", "Hình / mờ"], ["khuon", "Cài đặt sẵn"]].map(([k, x]) => { const b = el("button", {className: tab === k ? "on" : "", onclick: () => { tab = k; veTrai(); }}); b.innerHTML = `<svg viewBox="0 0 24 24">${HINH_TAB[k]}</svg>`; b.append(x); return b; }));
  if (tab === "chu") {
    const ds = D.muc.filter(m => m.loai === "chu").sort((a, b) => a.bd - b.bd);
    nd.append(el("button", {className: "nhap", textContent: "＋ Thêm chữ", onclick: () => { them([C("Nhập chữ", 0.5, 0.2, kieu("Trắng viền đen", {co: 5}))], "Chữ"); const o = $("#pn textarea"); if (o) { o.focus(); o.select(); } }}),
      el("p", {className: "ghi", textContent: "Chữ hiện tại vạch trắng. Gõ nội dung, chọn phông, màu, viền, nền, hiệu ứng ở cột bên cạnh. Kéo thẳng trên hình để dời hoặc phóng to."}));
    if (ds.length) nd.append(el("h4", {textContent: "CHỮ TRONG VIDEO NÀY"}), ...ds.map(m => el("div", {className: "nh" + (m.id === chon ? " on" : ""), style: "cursor:pointer", onclick: () => { if (!dangHien(m)) denGiay(m.bd + 0.01); chonMuc(m.id); veTrai(); }}, el("b", {textContent: m.chu.replace(/\n/g, " ") || "(trống)"}), el("span", {textContent: fmt(m.bd)}))));
  } else if (tab === "tp") {
    const hinh = (A.kho || []).filter(k => k.loai !== "nhac"); nd.append(nutNhap());
    if (!hinh.length) nd.append(el("p", {className: "ghi", textContent: "Chưa có file nào. Nhập logo, ảnh sản phẩm (PNG nền trong), video nhân vật (bấm vào video rồi chọn Tách người khỏi nền). Kéo thả file vào đây cũng được."}));
    nd.append(el("div", {className: "luoi"}, ...hinh.slice().reverse().map(k => el("button", {className: "o", title: k.ten, onclick: () => themKho(k)}, k.loai === "vid" ? el("video", {src: A.url.kho[k.tep], muted: true, preload: "metadata", onmouseenter: e => e.target.play(), onmouseleave: e => e.target.pause()}) : el("img", {src: A.url.kho[k.tep]}), el("span", {textContent: (k.loai === "vid" ? "🎬 " : "") + k.ten}), nutBo(k)))));
  } else if (tab === "hinh") {
    nd.append(el("div", {className: "luoi"}, el("button", {className: "o", onclick: () => them([{loai: "mo", x: 0.5, y: 0.3, w: 0.6, h: 0.09, manh: 60}], "Làm mờ", true)}, el("span", {style: "height:78px;display:grid;place-items:center;white-space:normal;background:#26262b", textContent: "Làm mờ"}), el("span", {textContent: "Ô che chữ"})),
      ...HINH.map(([ten, h, w, cao, mau]) => el("button", {className: "o", onclick: () => them([HK(h, 0.5, 0.4, w, cao, mau)], ten)}, anhMau([HK(h, 0.5, 0.4, w, cao, mau)]), el("span", {textContent: ten})))));
  } else if (tab === "nhac") veNhac(nd);
  else {
    nd.append(el("p", {className: "ghi", textContent: "Chỉnh 1 video mẫu theo ý, bấm nút tím «Lưu cài đặt sẵn» ở góc trên, đặt tên. Video khác chỉ cần chọn tên đó. Bấm vào tên để đổi."}),
      el("div", {className: "kh"}, el("b", {textContent: "Mặc định (che mờ + phụ đề)"}), el("div", {className: "d"}, el("button", {textContent: "Dùng", onclick: () => { choApp("Đang đổi về mặc định..."); goiApp("ap_khuon", {ten: ""}); }}))));
    (A.khuon || []).forEach(k => { const o = el("input", {type: "text", value: k, maxLength: 60, title: "Gõ tên mới rồi Enter", onkeydown: e => { if (e.key === "Enter") o.blur(); }, onchange: () => { const m = o.value.trim(); if (!m) { o.value = k; return; } goiApp("doi_ten_khuon", {ten: k, moi: m}); }});
      nd.append(el("div", {className: "kh"}, o, el("div", {className: "d"}, el("button", {textContent: "Dùng", onclick: () => { choApp("Đang áp cài đặt..."); goiApp("ap_khuon", {ten: k}); }}), el("button", {textContent: "Xóa", onclick: e => haiLan(e.target, () => goiApp("xoa_khuon", {ten: k}))})))); });
  }
  nd.scrollTop = cuon;
}
/* Nhạc: nghe thử rồi chọn 1 bài làm nhạc nền cả video. Bài có sẵn trên máy được chép vào kho khi chọn. */
const nghe = new Audio(); let ngheUrl = "";
nghe.addEventListener("ended", () => { ngheUrl = ""; if (tab === "nhac") veTrai(); });
function ngheThu(u) { if (ngheUrl === u) { nghe.pause(); ngheUrl = ""; } else { if (dangChay) dung(); nghe.src = ngheUrl = u; nghe.volume = 0.6; nghe.play().catch(() => 0); } veTrai(); }
function tatNghe() { nghe.pause(); ngheUrl = ""; }
const nhacNen = () => D.muc.find(m => m.loai === "nhac" && m.ca_video);
function chonNhac(k) {
  tatNghe(); const cu = nhacNen(); if (cu) { nho(); cu.tep = k.tep; cu.ten = k.ten; cu.s = cu.lap = 0; chon = cu.id; daDoi(); dongBo(true); }
  else them([{loai: "nhac", tep: k.tep, ten: k.ten, am: 0.25}], k.ten, true);
}
function veNhac(nd) {
  const dang = nhacNen(), kho = (A.kho || []).filter(k => k.loai === "nhac"), may = A.nhac_may || [];
  nd.append(nutNhap(), el("div", {className: "nh" + (dang ? "" : " on")}, el("b", {textContent: "Không dùng nhạc"}), el("button", {textContent: dang ? "Chọn" : "✓", disabled: !dang, onclick: () => { nho(); D.muc = D.muc.filter(m => m !== dang); donLop(); chon = null; daDoi(); dongBo(); }})));
  if (dang) nd.append(truot("Âm lượng", dang, "am", 0, 1, 0.05, pc, 0.25));
  const hang = (ten, u, chonNo, goi, bo) => el("div", {className: "nh" + (chonNo ? " on" : "")}, el("button", {textContent: ngheUrl === u ? "❚❚" : "▶", title: "Nghe thử", onclick: () => ngheThu(u)}), el("b", {textContent: ten, title: ten}), el("button", {textContent: chonNo ? "✓" : "Chọn", disabled: chonNo, onclick: goi}), bo);
  if (kho.length) nd.append(el("h4", {textContent: "TRONG KHO"}), ...kho.map(k => hang(`${k.ten} (${fmt(k.dai).slice(0, -2)})`, A.url.kho[k.tep], !!dang && dang.tep === k.tep, () => chonNhac(k), el("button", {textContent: "🗑", title: "Xóa khỏi kho", onclick: e => haiLan(e.target, () => { if (D.muc.some(m => m.tep === k.tep)) { baoNho("Video này đang dùng bài đó, chọn bài khác trước."); return; } goiApp("xoa_kho", {tep: k.tep}); })}))));
  if (may.length) nd.append(el("h4", {textContent: "CÓ SẴN TRÊN MÁY"}), ...may.map(k => hang(k.ten, k.url, false, () => { tatNghe(); choApp("Đang lấy nhạc..."); goiApp("lay_nhac", {duong: k.duong}); })));
  nd.append(el("p", {className: "ghi", textContent: "Nhạc ngắn hơn video thì tự lặp lại."}));
}
/* Hộp đặt tên khi lưu cài đặt sẵn */
function moHop() {
  if (dangChay) dung(); const o = $("#hop_ten"), ds = A.khuon || []; $("#hop").style.display = "flex"; o.value = "";
  $("#hop_cu").replaceChildren(...(ds.length ? ["Lưu đè lên:", ...ds.map(k => el("button", {textContent: k, onclick: () => { o.value = k; tenHop(); }}))] : [])); tenHop(); o.focus();
}
function tenHop() { const x = $("#hop_ten").value.trim(), b = $("#hop_luu"); b.disabled = !x; b.textContent = (A.khuon || []).some(k => k.toLowerCase() === x.toLowerCase()) ? "Lưu đè" : "Lưu"; }
function luuHop() { const x = $("#hop_ten").value.trim(); if (!x) return; const cu = (A.khuon || []).find(k => k.toLowerCase() === x.toLowerCase()); $("#hop").style.display = "none"; choApp("Đang lưu cài đặt..."); goiApp("luu_khuon", {ten: cu || x}); }
function haiLan(b, viec) { if (b._cho) { viec(); return; } const cu = b.textContent; b._cho = true; b.textContent = "Chắc chưa?"; setTimeout(() => { b._cho = false; b.textContent = cu; }, 3000); }
const nutBo = k => el("a", {className: "bo", style: "background:#b91c1c;color:#fff", textContent: "Xóa", onclick: e => { e.stopPropagation(); haiLan(e.target, () => { if (D.muc.some(m => m.tep === k.tep)) { baoNho("Video này đang dùng file đó, xóa khỏi timeline trước."); return; } goiApp("xoa_kho", {tep: k.tep}); }); }});
function themKho(k) {
  const tl0 = k.tach ? k.tach_tl : k.tl, cao = D.H / D.W, w = tron(Math.min(k.loai === "vid" ? 0.6 : 0.4, 0.4 * cao * tl0), 3), h = w / tl0 / cao, m = {loai: k.loai, tep: k.tep, ten: k.ten, tl: tl0, tach: !!k.tach, w, goc: 0, lat: false, mo: 1, x: k.loai === "vid" ? tron(1 - w / 2 - 0.02, 3) : 0.5, y: k.loai === "vid" ? tron(1 - h / 2, 3) : 0.3};
  if (k.loai === "vid" && !k.trong && !k.tach) { const mau = doMauNen(phuongTien[k.tep] || pt(k.tep)); if (mau) m.xoa_nen = mau; else { const e = pt(k.tep); if (e && e.readyState < 2) { e.addEventListener("loadeddata", () => { const n = doMauNen(e); if (n && !m2().xoa_nen) { m2().xoa_nen = n; daDoi(); } }, {once: true}); } } }
  const m2 = () => D.muc.find(x => x.tep === k.tep && x.id === moiThem) || {}; them([m], k.ten, k.loai === "vid"); const moiThem = chon;
}
function doMauNen(e) {  // 4 góc trên cùng màu xanh lá / xanh dương: tự bật xóa nền
  if (!e || !e.videoWidth || e.readyState < 2) return null;
  const c = document.createElement("canvas"); c.width = 40; c.height = 40; const g = c.getContext("2d"); g.drawImage(e, 0, 0, 40, 40);
  const ds = [[1, 1], [38, 1], [1, 12], [38, 12]].map(([x, y]) => g.getImageData(x, y, 1, 1).data);
  const tb = [0, 1, 2].map(i => Math.round(ds.reduce((s, d) => s + d[i], 0) / 4));
  if (ds.some(d => Math.abs(d[0] - tb[0]) + Math.abs(d[1] - tb[1]) + Math.abs(d[2] - tb[2]) > 90) || Math.max(tb[1], tb[2]) < tb[0] + 50) return null;
  return {mau: "#" + tb.map(x => x.toString(16).padStart(2, "0")).join(""), do: 0.12, bien: 0.06};
}
/* Danh sách toàn bộ phụ đề: sửa thẳng trong từng dòng. Giữ nguyên ô đang gõ, chỉ dựng lại khi thêm / bớt / đổi thứ tự câu. */
const cauDs = () => D.muc.filter(m => m.loai === "sub").sort((a, b) => a.bd - b.bd);
const gianO = o => { o.style.height = "auto"; o.style.height = o.scrollHeight + 2 + "px"; };
let dauCu = "";
function danhDauCau(cuon) {
  if (ptab !== "sub") return; const s = chon && tim(chon), m = !dangChay && s && s.loai === "sub" ? s : cauDs().find(dangHien), i = m ? m.id : "";
  document.querySelectorAll(".cau").forEach(e => { const on = e.dataset.id === i; e.classList.toggle("on", on); if (on && i !== dauCu && !e.contains(document.activeElement)) { const p = $("#pn"), a = e.offsetTop - p.offsetTop; if (a < p.scrollTop || a + e.offsetHeight > p.scrollTop + p.clientHeight) p.scrollTop = a - p.clientHeight / 3; } }); dauCu = i;
}
function docCau(ids) { choApp("Đang đọc giọng..."); goiApp("doc_giong", {ids}); }
/* Giọng đọc của video này (chưa chọn = giọng chung ở tab Giọng & phụ đề). Đổi giọng thì các câu chờ đọc lại. */
const giongDang = () => D.giong || A.giong_chung;
function doiGiong(g) { nho(); D.giong = g; D.muc.forEach(m => { if (m.loai === "sub" && m.tieng) m.doc_lai = true; }); daDoi(); }
function thanhGiong() {
  const g = giongDang(), ds = A.ds_giong || [], i0 = ds.findIndex(x => x.eng === g.eng && x.ma === g.ma), nhomG = [...new Set(ds.map(x => x.nhom))], tocs = [...new Set([0.8, 0.9, 1, 1.05, 1.1, 1.2, 1.3, 1.4, g.toc])].sort((a, b) => a - b).filter(x => g.eng !== "eleven" || x <= 1.2);
  return el("div", {className: "giong"}, el("div", {className: "d"}, el("b", {textContent: "Giọng đọc"}),
    el("select", {id: "s_giong", title: "Giọng đọc của video này", onchange: e => { const x = ds[e.target.value]; doiGiong({eng: x.eng, ma: x.ma, toc: x.eng === g.eng ? g.toc : {mien_phi: 1.2, vbee: 1.05}[x.eng] || 1}); }}, ...(i0 < 0 ? [el("option", {value: -1, textContent: g.ma || g.eng, selected: true})] : []), ...nhomG.map(t => el("optgroup", {label: t}, ...ds.map((x, i) => x.nhom === t ? el("option", {value: i, textContent: x.ten, selected: i === i0, disabled: !!x.khoa}) : null)))),
    el("select", {id: "s_toc", title: "Tốc độ đọc", onchange: e => doiGiong({...g, toc: +e.target.value})}, ...tocs.map(x => el("option", {value: x, textContent: x + "x", selected: x === g.toc}))),
    el("button", {id: "b_nghe", textContent: "▶ Nghe thử", onclick: () => { choApp("Đang đọc thử..."); goiApp("nghe_thu", {giong: g}); }})),
    el("div", {className: "d khop"}, el("button", {id: "b_khop", className: dangKhop() ? "on" : "", textContent: "Hình chạy theo giọng: " + (dangKhop() ? "ĐANG BẬT" : "ĐANG TẮT"), title: "Tự tua nhanh / chậm hình từng câu cho vừa giọng đọc", onclick: () => khopHinh(!dangKhop()) }),
      dangKhop() ? el("button", {id: "b_khoplai", textContent: "↻ Khớp lại", title: "Bấm sau khi dời, xóa câu hoặc cắt video", onclick: () => khopHinh(true)}) : null));
}
const dangKhop = () => D.khop == null ? !!A.khop : !!D.khop;
function khopHinh(bat) { choApp(bat ? "Đang khớp hình theo giọng..." : "Đang trả hình về tốc độ gốc..."); goiApp("khop", {bat}); }
function vaGiong() { const o = $(".giong"); if (o) o.replaceWith(thanhGiong()); }
function vePhuDe(p) {
  const ds = cauDs(), ky = "s" + ds.map(m => m.id).join();
  if (p.dataset.ky !== ky) {
    p.innerHTML = ""; p.dataset.ky = ky; dauCu = "";
    p.append(thanhGiong());
    if (!ds.length) p.append(el("p", {className: "ghi", textContent: "Video này không còn câu phụ đề nào."}));
    ds.forEach((m0, i) => { const id = m0.id, m = () => tim(id);
      const o = el("textarea", {rows: 1, value: m0.chu, spellcheck: false, onfocus: () => { if (dangChay) dung(); chon = id; if (!dangHien(m())) denGiay(m().bd + 0.01); veTimeline(); veKhung(); danhDauCau(); },
        oninput: () => { gianO(o); if (m().chu !== o.value) { m().doc_lai = true; doi(m(), "chu", o.value, true); vaCau(); vaGiong(); } },
        onkeydown: e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); const s = o.closest(".cau").nextElementSibling; s && s.querySelector("textarea") ? s.querySelector("textarea").focus() : o.blur(); } else if (e.key === "Escape") o.blur(); }});
      p.append(el("div", {className: "cau", "data-id": id, onclick: e => { if (e.target.closest("button,textarea")) return; denGiay(m().bd + 0.01); chonMuc(id); }}, el("i", {textContent: i + 1}), el("div", {}, o, el("small", {})),
        el("div", {className: "n"}, el("button", {className: "doc", title: "Đọc lại giọng câu này theo chữ đang có", textContent: "Đọc lại", onclick: () => docCau([id])}), el("button", {title: "Xóa câu này (Ctrl+Z để lấy lại)", textContent: "✕", onclick: () => { chon = id; xoa(); }}))));
    });
  }
  vaGiong(); vaCau(); danhDauCau();
}
function vaCau() {
  document.querySelectorAll(".cau").forEach(e => { const m = tim(e.dataset.id), o = e.querySelector("textarea"); if (!m) return; if (o !== document.activeElement && o.value !== m.chu) o.value = m.chu; if (o !== document.activeElement) gianO(o);
    const thieu = !m.tieng || m.doc_lai; e.querySelector("small").replaceChildren(`${fmt(m.bd)} → ${fmt(m.kt)}`, ...(thieu ? [" · ", el("b", {textContent: m.tieng ? "cần đọc lại" : "chưa có giọng"})] : [])); const b = e.querySelector(".doc"); b.className = "doc" + (thieu ? " cam" : ""); b.textContent = m.tieng ? "Đọc lại" : "Tạo giọng"; });
}

/* ---------- cột phải: chỉnh thành phần đang chọn ---------- */
let gopNho = 0;
function doi(o, k, x, nhe) { const n = performance.now(); if (n - gopNho > 700) nho(); gopNho = n; o[k] = x; veKhung(); daDoi(true); if (!nhe) vePhai(); }
const D_ = (ten, ...c) => el("div", {className: "d"}, el("label", {textContent: ten}), ...c);
function truot(ten, o, k, a, b, buoc, hien, md) { const out = el("output", {}), x0 = o[k] == null ? md : o[k]; out.textContent = hien(x0); return D_(ten, el("input", {type: "range", min: a, max: b, step: buoc, value: x0, oninput: e => { out.textContent = hien(+e.target.value); doi(o, k, +e.target.value, true); }}), out); }
const mau = (o, k, md) => el("input", {type: "color", value: o[k] || md || "#000000", oninput: e => doi(o, k, e.target.value, true)});
const nhom = (ds, dang, goi) => el("div", {className: "nhom"}, ...ds.map(([k, x]) => el("button", {textContent: x, className: (dang || "") === k ? "on" : "", onclick: () => goi(k)})));
const pc = x => Math.round(x * 100) + "%";
function phanKieu(k) {
  return [D_("Phông chữ", el("select", {onchange: e => doi(k, "font", e.target.value)}, ...PHONG.map(f => el("option", {value: f, textContent: f.replace(" SX", ""), selected: f === k.font, style: `font-family:"${f}"`})))),
    truot("Cỡ chữ", k, "co", 1.5, 16, 0.1, x => x.toFixed(1)), truot("Bề ngang", k, "rong", 0.2, 1, 0.01, pc, 0.9),
    D_("Màu chữ", mau(k, "mau"), el("div", {className: "nhom"}, ...[["dam", "Đậm"], ["nghieng", "Nghiêng"], ["hoa", "IN HOA"]].map(([a, x]) => el("button", {textContent: x, className: k[a] ? "on" : "", onclick: () => doi(k, a, !k[a])})))),
    D_("Viền chữ", mau(k, "vien"), el("input", {type: "range", min: 0, max: 18, step: 1, value: k.vien ? k.vien_day || 0 : 0, oninput: e => { if (!k.vien) k.vien = "#000000"; doi(k, "vien_day", +e.target.value, true); }})),
    D_("Nền chữ", mau(k, "nen", "#FFD900"), nhom([["", "Không"], ["dong", "Ôm dòng"], ["khoi", "Cả khối"]], k.nen ? k.nen_kieu || "khoi" : "", x => { if (x) { if (!k.nen) k.nen = "#FFD900"; doi(k, "nen_kieu", x); } else doi(k, "nen", ""); })),
    ...(k.nen ? [truot("Nền đậm", k, "nen_mo", 0.1, 1, 0.05, pc, 1), truot("Bo góc", k, "bo", 0, 60, 2, x => x, 0)] : []),
    D_("Bóng", nhom([["", "Không"], ["mem", "Mềm"], ["noi", "Nổi 3D"], ["neon", "Neon"]], k.bong, x => doi(k, "bong", x))), ...(k.bong === "noi" || k.bong === "neon" ? [D_("Màu bóng", mau(k, "bong_mau", "#000000"))] : [])];
}
const phanCD = k => [D_("Hiện ra", nhom(VAO, k.vao, x => { doi(k, "vao", x); })), D_("Lặp lại", nhom(LAP, k.lap_cd, x => doi(k, "lap_cd", x)))];
const phanGio = m => [el("h4", {textContent: "THỜI GIAN"}), D_("Từ - đến", el("input", {type: "number", step: 0.1, min: 0, value: m.bd, onchange: e => { m.ca_video = false; const x = kep(+e.target.value, 0, m.kt - 0.2), dt = x - m.bd; doi(m, "bd", x); boDau(m, dt); daDoi(); }}), el("input", {type: "number", step: 0.1, min: 0, value: m.kt, onchange: e => { m.ca_video = false; doi(m, "kt", kep(+e.target.value, m.bd + 0.2, tong())); }})),
  ...(coNguon(m) ? [D_("Bỏ đầu (giây)", el("input", {type: "number", step: 0.1, min: 0, id: "o_bodau", value: m.s || 0, title: "Bỏ hẳn đoạn đầu của file này, vẫn giữ chỗ trên timeline", onchange: e => { const s = kep(+e.target.value || 0, 0, Math.max(0, (khoCua(m).dai || 1e9) - 0.5)); doi(m, "s", tron(s, 3)); m.lap = m.s; daDoi(); }})), el("p", {className: "ghi", textContent: "Bỏ khúc bị lỗi ở giữa: đưa vạch trắng tới đầu khúc lỗi bấm Ctrl + B, tới cuối khúc lỗi bấm Ctrl + B, rồi chọn khúc đó bấm Delete."})] : []),
  D_("", el("button", {className: m.ca_video ? "on" : "", textContent: "Hiện suốt video", onclick: () => { if (!m.ca_video) { nho(); gopNho = performance.now(); m.bd = 0; m.kt = tron(tong()); } doi(m, "ca_video", !m.ca_video); }}))];
function vePhai() {
  const p = $("#pn"), m = chon && tim(chon);
  $("#ptabs").replaceChildren(...[["sub", `Phụ đề (${cauDs().length})`], ["kieu", "Kiểu phụ đề"], ["chinh", m && m.loai !== "sub" ? "Chỉnh phần đang chọn" : "Cả video"]].map(([k, x]) => el("button", {textContent: x, className: ptab === k ? "on" : "", onclick: () => { ptab = k; if (k === "chinh" && m && m.loai === "sub") { chon = null; veTimeline(); veKhung(); } vePhai(); }})));
  if (ptab === "sub") { vePhuDe(p); return; }
  const cuon = p.dataset.ky === ptab ? p.scrollTop : 0; p.innerHTML = ""; p.dataset.ky = ptab; veChinh(p, m); p.scrollTop = cuon;
}
function veChinh(p, m) {
  if (ptab === "kieu") {
    const s = m && m.loai === "sub" ? m : null;
    if (s && s.tieng) { const o = truot("Tốc độ đọc", s, "toc", 0.8, 1.6, 0.05, x => (+x).toFixed(2) + "x", 1); o.querySelector("input").addEventListener("input", () => { s.kt = tron(s.bd + s.dai / s.toc); veTimeline(); }); o.querySelector("input").addEventListener("change", () => { if (dangKhop()) khopHinh(true); }); p.append(el("h4", {textContent: "CÂU ĐANG CHỌN"}), o); }
    p.append(el("h4", {textContent: "CHỈNH KIỂU (ÁP DỤNG CHO MỌI CÂU)"}), ...phanKieu(D.phu_de), ...phanCD(D.phu_de), el("h4", {textContent: "KIỂU DỰNG SẴN"}), el("div", {className: "luoi"}, ...Object.keys(KIEU).map(ten => el("button", {className: "o", onclick: () => { nho(); const {x, y, co, rong, vao, lap_cd, tu_y} = D.phu_de; D.phu_de = {...kieu(ten), x, y, co, rong, vao, lap_cd, tu_y}; daDoi(); }}, anhMau([C("Phụ đề", 0.5, 0.4, kieu(ten, {co: 11}))], 300, 150), el("span", {textContent: ten})))));
    return;
  }
  if (!m || m.loai === "sub") {
    p.append(el("h4", {textContent: "CẢ VIDEO"}), truot("Giọng đọc", D.am, "giong", 0, 1, 0.05, pc, 1), truot("Tiếng gốc", D.am, "goc", 0, 1, 0.05, pc, 0), truot("Phóng to", D, "zoom", 1, 1.5, 0.01, pc, 1), D_("Lật gương", el("button", {className: D.lat ? "on" : "", textContent: D.lat ? "Đang lật" : "Lật trái ↔ phải", onclick: () => doi(D, "lat", !D.lat)})),
      el("p", {className: "ghi", textContent: "Bấm vào chữ, nhân vật trên hình hoặc một khối dưới timeline để chỉnh riêng phần đó."}),
      el("h4", {textContent: "PHÍM TẮT"}), el("p", {className: "ghi", innerHTML: "Ctrl + lăn chuột: giãn / thu timeline<br>Phím cách: phát / dừng<br>Ctrl + B (hoặc S): cắt, tách tại vạch trắng<br>Ctrl + C, Ctrl + V: chép, dán tại vạch trắng (dán được sang video khác)<br>Ctrl + X: cắt đem đi chỗ khác<br>Ctrl + D: nhân đôi tại chỗ<br>Delete: xóa<br>Ctrl+Z / Ctrl+Y: lùi / tới<br>← →: nhích từng khung (giữ Shift: 1 giây)"})); return;
  }
  if (laDoan(chon)) {
    p.append(el("h4", {textContent: "ĐOẠN VIDEO"}), D_("Tốc độ", nhom([["0.5", "0.5x"], ["0.75", "0.75x"], ["1", "1x"], ["1.25", "1.25x"], ["1.5", "1.5x"], ["2", "2x"]], String(m.toc || 1), x => { nho(); doiDoan(D.doan.map(d => d.id === chon ? {...d, toc: +x} : {...d})); daDoi(); dongBo(true); })),
      el("p", {className: "ghi", textContent: `Lấy từ giây ${fmt(m.s)} đến ${fmt(m.e)} của video gốc. Kéo 2 mép khối dưới timeline để lấy ngắn / dài. Xóa đoạn thì phần sau tự dồn lên, câu phụ đề nằm trong đoạn đó bị xóa theo.`})); return;
  }
  if (m.loai === "nhac") { p.append(el("h4", {textContent: "NHẠC: " + (m.ten || "")}), truot("Âm lượng", m, "am", 0, 1, 0.05, pc, 0.3), ...phanGio(m)); return; }
  if (m.loai === "mo") { p.append(el("h4", {textContent: "Ô LÀM MỜ"}), truot("Độ mờ", m, "manh", 15, 150, 5, x => x, 60), truot("Rộng", m, "w", 0.03, 1, 0.01, pc), truot("Cao", m, "h", 0.02, 1, 0.01, pc), ...phanGio(m)); return; }
  if (m.loai === "chu") p.append(el("h4", {textContent: "CHỮ"}), el("textarea", {value: m.chu, oninput: e => doi(m, "chu", e.target.value, true)}), el("p", {className: "ghi", textContent: "Gõ {ten} để tự điền tên video (hợp khi lưu cài đặt sẵn)."}), ...phanKieu(m));
  else if (m.loai === "hinh_khoi") p.append(el("h4", {textContent: "HÌNH KHỐI"}), D_("Màu", mau(m, "mau")), truot("Rộng", m, "w", 0.02, 1.2, 0.01, pc), truot("Cao", m, "h", 0.01, 1.2, 0.01, pc), ...(m.hinh === "hop" || m.hinh === "khung" ? [truot("Bo góc", m, "bo", 0, 100, 5, x => x, 0)] : []));
  else {
    const xn = m.xoa_nen;
    p.append(el("h4", {textContent: (m.loai === "vid" ? "VIDEO: " : "ẢNH: ") + (m.ten || "")}), truot("Kích cỡ", m, "w", 0.05, 2, 0.01, pc), D_("", el("button", {textContent: "Phủ kín màn hình", onclick: () => { nho(); gopNho = performance.now(); m.x = m.y = 0.5; doi(m, "w", tron(Math.max(1, m.tl * D.H / D.W), 4)); }}), el("button", {className: m.lat ? "on" : "", textContent: "Lật", onclick: () => doi(m, "lat", !m.lat)})),
      ...(m.loai === "vid" ? [el("h4", {textContent: "TÁCH NGƯỜI KHỎI NỀN (AI)"}), el("button", {id: "b_tach", className: m.tach ? "on" : "cam", style: "width:100%", textContent: m.tach ? "Đang bật, bấm để tắt" : "Tách người khỏi nền", onclick: () => { choApp(m.tach ? "Đang tắt..." : khoCua(m).tach ? "Đang bật..." : "AI đang tách người, video 30 giây mất khoảng 1-2 phút. Chỉ làm 1 lần, lần sau dùng lại ngay."); goiApp("tach_nguoi", {muc: m.id, bat: !m.tach}); }}),
        el("p", {className: "ghi", textContent: "Quay ở đâu cũng được, không cần phông xanh. Đồ vật để rời quanh người (bàn, ghế, chai lọ) có thể bị xóa theo."})] : []),
      ...(m.tach ? [] : [el("h4", {textContent: "XÓA NỀN THEO MÀU (PHÔNG XANH)"}), D_("", el("button", {className: xn ? "on" : "", textContent: xn ? "Đang bật" : "Bật xóa nền", onclick: () => doi(m, "xoa_nen", xn ? null : (doMauNen(pt(m.tep)) || {mau: "#00ff00", do: 0.12, bien: 0.06}))}), ...(xn ? [mau(xn, "mau"), window.EyeDropper ? el("button", {textContent: "Chấm màu", onclick: async () => { try { const r = await new EyeDropper().open(); doi(xn, "mau", r.sRGBHex); } catch (e) {} }}) : null].filter(Boolean) : [])),
      ...(xn ? [truot("Xóa mạnh", xn, "do", 0.02, 0.45, 0.01, pc), truot("Mép mềm", xn, "bien", 0, 0.3, 0.01, pc), D_("", el("button", {className: xn.khu ? "on" : "", textContent: "Khử ánh xanh ở mép", title: "Đừng bật nếu nhân vật mặc đồ xanh: áo sẽ bị đổi màu", onclick: () => doi(xn, "khu", !xn.khu)}))] : [el("p", {className: "ghi", textContent: "Chỉ hợp video / ảnh quay trước phông xanh, nền phẳng 1 màu."})])]));
  }
  p.append(el("h4", {textContent: "HIỂN THỊ"}), truot("Xoay", m, "goc", -180, 180, 1, x => x + "°", 0), truot("Độ rõ", m, "mo", 0.05, 1, 0.05, pc, 1), ...phanCD(m), ...phanGio(m));
}

/* ---------- timeline ---------- */
function nutGiong() { const n = D.muc.filter(m => m.loai === "sub" && m.chu.trim() && (!m.tieng || m.doc_lai)).length, b = $("#b_giong"); b.style.display = n ? "" : "none"; b.textContent = `Tạo giọng ${n} câu`; }
function tinhPps() { const w = $("#tl_cuon").clientWidth - 30, nho = w / Math.max(1, tong()); return nho * Math.pow(Math.max(1.01, 160 / nho), +$("#r_zoom").value / 100); }
const TEN_K = m => m.loai === "sub" || m.loai === "chu" ? m.chu.replace(/\n/g, " ") : m.loai === "mo" ? "Làm mờ" : m.loai === "hinh_khoi" ? (HINH.find(h => h[1] === m.hinh) || ["Hình"])[0] : m.ten || "";
function veTimeline() {
  if (!D) return; pps = tinhPps(); const rong = tong() * pps + 30; $("#tl_nd").style.width = rong + "px";
  const buoc = [0.5, 1, 2, 5, 10, 15, 30, 60].find(b => b * pps > 62) || 60, th = $("#thuoc"); th.innerHTML = ""; for (let i = 0; i <= tong(); i += buoc) th.append(el("i", {textContent: buoc < 1 ? i.toFixed(1) : fmt(i).slice(0, -2), style: `left:${i * pps}px`}));
  const hang = $("#hang"), ten = $("#tl_ten"); hang.innerHTML = ""; ten.innerHTML = ""; const lc = chon && !laDoan(chon) && tim(chon) ? tim(chon).lop : "";
  const ve = l => { ten.append(el("div", {textContent: l.ten, className: l.id === lc ? "on" : ""})); const h = el("div", {className: "h", "data-lop": l.id}); D.muc.filter(m => m.lop === l.id).forEach(m => h.append(khoi(m))); hang.append(h); };
  D.lop.filter(l => l.loai !== "nhac").forEach(ve);
  ten.append(el("div", {className: "chinh_v", textContent: "Video gốc"})); const h = el("div", {className: "h chinh_v"}); let c = 0;
  for (const d of D.doan) { const n = (d.e - d.s) / (d.toc || 1); h.append(khoiDoan(d, c, n)); c += n; } hang.append(h);
  D.lop.filter(l => l.loai === "nhac").forEach(ve); datVach(); nutGiong();
  const m = chon && !laDoan(chon) && tim(chon); $("#b_len").disabled = $("#b_xuong").disabled = !m || m.loai === "nhac"; $("#b_nhan").disabled = !m || m.loai === "sub"; $("#b_xoa").disabled = !chon; $("#b_lui").disabled = !lui.length; $("#b_toi").disabled = !toi.length;
}
function khoi(m) {
  const e = el("div", {className: `k ${m.loai}${m.id === chon ? " on" : ""}${m.loai === "sub" && (!m.tieng || m.doc_lai) ? " thieu" : ""}`, title: TEN_K(m), textContent: TEN_K(m), style: `left:${m.bd * pps}px;width:${Math.max(6, (m.kt - m.bd) * pps - 1)}px`}, el("span", {className: "mep t"}), el("span", {className: "mep p"}));
  e.addEventListener("pointerdown", ev => keoKhoi(ev, m, ev.target.classList.contains("t") ? "t" : ev.target.classList.contains("p") ? "p" : "")); return e;
}
function khoiDoan(d, bd, n) {
  const e = el("div", {className: "k doan" + (d.id === chon ? " on" : ""), style: `left:${bd * pps}px;width:${Math.max(6, n * pps - 1)}px`}), N = A.url.strip_n, w = 50 * D.W / D.H, rong = n * pps;
  for (let x = 0; x < rong; x += w) { const s = d.s + (x + w / 2) / rong * (d.e - d.s), i = kep(Math.floor(s / A.goc_dai * N), 0, N - 1); e.append(el("u", {style: `left:${x}px;width:${w}px;background-image:url("${A.url.strip}");background-size:${w * N}px 100%;background-position:${-i * w}px 0`})); }
  if ((d.toc || 1) !== 1) e.append(el("b", {textContent: +(+d.toc).toFixed(2) + "x", style: "position:absolute;left:10px;top:3px;background:#000a;padding:1px 5px;border-radius:5px"}));
  e.append(el("span", {className: "mep t"}), el("span", {className: "mep p"}));
  e.addEventListener("pointerdown", ev => {
    const mep = ev.target.classList.contains("t") ? "s" : ev.target.classList.contains("p") ? "e" : ""; if (chon !== d.id) chonMuc(d.id);
    if (!mep) { giayTu(ev, true); return; } ev.preventDefault(); const x0 = ev.clientX, g0 = d[mep], i = D.doan.indexOf(d); let g = g0;
    const truoc = i ? D.doan[i - 1].e : 0, sau = i < D.doan.length - 1 ? D.doan[i + 1].s : A.goc_dai;
    const di = e2 => { g = tron(kep(g0 + (e2.clientX - x0) / pps * (d.toc || 1), mep === "s" ? truoc : d.s + 0.3, mep === "s" ? d.e - 0.3 : sau), 3); v.currentTime = g; baoNho(`Lấy từ ${fmt(mep === "s" ? g : d.s)} đến ${fmt(mep === "e" ? g : d.e)} của video gốc`); };
    const tha = () => { removeEventListener("pointermove", di); removeEventListener("pointerup", tha); if (g !== g0) { nho(); doiDoan(D.doan.map(q => q.id === d.id ? {...q, [mep]: g} : {...q})); daDoi(); } dongBo(true); };
    addEventListener("pointermove", di); addEventListener("pointerup", tha);
  }); return e;
}
function keoKhoi(ev, m, mep) {
  ev.preventDefault(); if (dangChay) dung(); const da = chon === m.id; chon = m.id;
  const x0 = ev.clientX, bd0 = m.bd, kt0 = m.kt, lop0 = m.lop, s0 = m.s || 0, lap0 = m.lap || 0; let dong = false;
  const moc = [0, t, tong(), ...D.muc.filter(q => q !== m).flatMap(q => [q.bd, q.kt])], hut = x => { const g = moc.reduce((a, b) => Math.abs(b - x) < Math.abs(a - x) ? b : a, 1e9); return Math.abs(g - x) * pps < 7 ? g : x; };
  const di = e => {
    const dt = (e.clientX - x0) / pps; if (!dong && Math.abs(e.clientX - x0) < 3 && Math.abs(e.clientY - ev.clientY) < 12) return; if (!dong) { nho(); dong = true; }
    m.ca_video = false; const cs = m.loai === "sub" && m.tieng;
    if (mep === "t") { m.bd = tron(kep(hut(bd0 + dt), 0, kt0 - 0.2)); if (cs) m.kt = tron(m.bd + kt0 - bd0); if (m.bd !== bd0) boDau(m, m.bd - bd0, s0, lap0); else { m.s = s0; m.lap = lap0; } if (m.loai === "vid") { t = m.bd + 0.005; dongBo(); } if (coNguon(m)) baoNho(`Phát từ giây ${fmt(m.s)} của file`); }
    else if (mep === "p") { m.kt = tron(kep(hut(kt0 + dt), bd0 + 0.2, Math.max(tong(), kt0))); if (cs) { m.toc = tron(kep(m.dai / (m.kt - m.bd), 0.8, 1.6)); m.kt = tron(m.bd + m.dai / m.toc); } }
    else { const n = kt0 - bd0; let b = hut(bd0 + dt); if (b === bd0 + dt) { const k = hut(kt0 + dt); if (k !== kt0 + dt) b = k - n; } m.bd = tron(kep(b, 0, Math.max(0, daiHinh() - Math.min(n, 0.5)))); m.kt = tron(m.bd + n);
      if (m.loai !== "sub") { const h = document.elementFromPoint(e.clientX, e.clientY)?.closest?.(".h"), l = h && D.lop.find(q => q.id === h.dataset.lop); if (l && l.id !== "sub" && l.loai === D.lop[lopTT(lop0)].loai && !D.muc.some(q => q !== m && q.lop === l.id && q.bd < m.kt - 0.01 && q.kt > m.bd + 0.01)) m.lop = l.id; } }
    veTimeline(); veKhung();
  };
  const tha = () => { removeEventListener("pointermove", di); removeEventListener("pointerup", tha); if (dong) { donLop(); daDoi(); dongBo(); } else { if (!dangHien(m)) denGiay(m.bd + 0.01); chonMuc(m.id); } };
  addEventListener("pointermove", di); addEventListener("pointerup", tha); if (!da) { vePhai(); veTimeline(); }
}
function datVach(theo) { const x = t * pps, c = $("#tl_cuon"); $("#vach").style.left = x + "px"; if (theo && (x < c.scrollLeft || x > c.scrollLeft + c.clientWidth - 60)) c.scrollLeft = x - 60; }
function giayTu(ev, giu) { if (dangChay) dung(); const f = e => denGiay((e.clientX - $("#tl_nd").getBoundingClientRect().left) / pps); f(ev); const tha = () => { removeEventListener("pointermove", f); removeEventListener("pointerup", tha); }; addEventListener("pointermove", f); addEventListener("pointerup", tha); }
$("#thuoc").addEventListener("pointerdown", giayTu);
$("#hang").addEventListener("pointerdown", e => { if (e.target.classList.contains("h")) { chonMuc(null); giayTu(e); } });
function gianTL(buoc, clientX) {  // giữ nguyên thời điểm dưới con trỏ (hoặc vạch trắng) khi giãn / thu
  if (!D) return; const c = $("#tl_cuon"), r = c.getBoundingClientRect(), x = clientX >= r.left && clientX <= r.right ? clientX - r.left : kep(t * pps - c.scrollLeft, 0, r.width), s = (c.scrollLeft + x) / pps;
  $("#r_zoom").value = +$("#r_zoom").value + buoc; veTimeline(); c.scrollLeft = s * pps - x;
}
addEventListener("wheel", e => { if (e.ctrlKey) { e.preventDefault(); gianTL(-Math.sign(e.deltaY) * 6, e.clientX); } }, {passive: false, capture: true});
$("#tl_cuon").addEventListener("wheel", e => { if (!e.ctrlKey && e.shiftKey && Math.abs(e.deltaX) < Math.abs(e.deltaY)) { e.preventDefault(); $("#tl_cuon").scrollLeft += e.deltaY; } }, {passive: false});
$("#z_tru").onclick = () => gianTL(-10, -1); $("#z_cong").onclick = () => gianTL(10, -1);

/* ---------- nút + phím ---------- */
function veHet() { if (!D) return; coKhung(); veTrai(); vePhai(); veTimeline(); veKhung(); }
$("#b_chay").onclick = () => dangChay ? dung() : chay(); $("#b_dau").onclick = () => denGiay(0);
$("#b_cat").onclick = cat; $("#b_xoa").onclick = xoa; $("#b_nhan").onclick = nhanDoi; $("#b_len").onclick = () => doiLop(-1); $("#b_xuong").onclick = () => doiLop(1);
$("#b_lui").onclick = () => quayLai(lui, toi); $("#b_toi").onclick = () => quayLai(toi, lui); $("#r_zoom").oninput = veTimeline;
$("#b_giong").onclick = () => { choApp("Đang tạo giọng, đọc nhiều câu cùng lúc..."); goiApp("doc_giong"); };
$("#b_luuk").onclick = moHop; $("#hop_huy").onclick = () => { $("#hop").style.display = "none"; }; $("#hop_luu").onclick = luuHop; $("#hop_ten").oninput = tenHop;
$("#hop_ten").onkeydown = e => { if (e.key === "Enter") luuHop(); else if (e.key === "Escape") $("#hop").style.display = "none"; };
$("#ten").oninput = e => { if (e.target.value.trim()) { A.ten = e.target.value.trim(); veKhung(); daDoi(true); } }; $("#ten").onkeydown = e => { if (e.key === "Enter") e.target.blur(); }; $("#ten").onblur = e => { e.target.value = A.ten; };
$("#b_ve").onclick = () => { choApp("Đang lưu..."); goiApp("dong"); };
$("#chon_file").onchange = e => { nhapFile(e.target.files); e.target.value = ""; };
addEventListener("dragover", e => e.preventDefault()); addEventListener("drop", e => { e.preventDefault(); if (D && e.dataTransfer.files.length) nhapFile(e.dataTransfer.files); });
/* Hộp xuất: chọn thư mục + độ nét, app nhớ cho lần sau. */
let netX = "1080";
function veNet() { $("#x_net").replaceChildren(...(A.do_net_ds || []).map(([k, x]) => el("button", {textContent: x, className: k === netX ? "on" : "", onclick: () => { netX = k; veNet(); }}))); }
function kiemXuat() { const kh = $("#x_noi").value === "__khac"; $("#x_khac_d").style.display = kh ? "flex" : "none"; $("#x_xuat").disabled = kh && !/^([a-z]:[\\/]|[\\/])/i.test($("#x_khac").value.trim().replace(/^"/, "")); }
$("#b_xuat").onclick = () => {
  if (dangChay) dung(); const ds = A.noi_ds || [], co = ds.some(x => x[0] === A.noi); netX = A.do_net || "1080"; veNet();
  $("#x_noi").replaceChildren(...ds.map(([k, x]) => el("option", {value: k, textContent: x})), el("option", {value: "__khac", textContent: "Thư mục khác..."}));
  $("#x_noi").value = co ? A.noi : "__khac"; $("#x_khac").value = co ? "" : A.noi; kiemXuat(); $("#hopx").style.display = "flex";
};
$("#x_noi").onchange = kiemXuat; $("#x_khac").oninput = kiemXuat; $("#x_huy").onclick = () => { $("#hopx").style.display = "none"; };
$("#x_xuat").onclick = () => { const n = $("#x_noi").value; $("#hopx").style.display = "none"; choApp("Đang đưa video vào hàng xuất..."); goiApp("xuat", {noi: n === "__khac" ? $("#x_khac").value.trim() : n, do_net: netX}); };
/* Bấm vào timeline / khung xem thì thôi gõ chữ, để phím tắt ăn ngay. */
["#tl", "#khung"].forEach(q => $(q).addEventListener("pointerdown", () => { const a = document.activeElement; if (a && /INPUT|TEXTAREA|SELECT/.test(a.tagName)) a.blur(); }, true));
addEventListener("keydown", e => {
  if (!D || /TEXTAREA|SELECT/.test(e.target.tagName) || e.target.tagName === "INPUT" && /text|number/.test(e.target.type)) return;
  const k = e.key.toLowerCase(); let co = true;
  if (k === " ") dangChay ? dung() : chay(); else if (e.ctrlKey && k === "z") quayLai(lui, toi); else if (e.ctrlKey && k === "y") quayLai(toi, lui); else if (e.ctrlKey && k === "d") nhanDoi(); else if (e.ctrlKey && k === "c") chep(); else if (e.ctrlKey && k === "x") chep(true); else if (e.ctrlKey && k === "v") dan();
  else if (k === "s" && !e.ctrlKey || e.ctrlKey && (k === "b" || e.code === "KeyB")) cat(); else if (k === "delete" || k === "backspace") xoa(); else if (k === "arrowleft") denGiay(t - (e.shiftKey ? 1 : 1 / 30)); else if (k === "arrowright") denGiay(t + (e.shiftKey ? 1 : 1 / 30)); else co = false;
  if (co) { e.preventDefault(); if (e.target.blur) e.target.blur(); }
});
$("#thanh").oninput = e => denGiay(+e.target.value / 1000 * tong());
/* ---------- kéo chỉnh cỡ các ô ---------- boCuc = tỉ lệ theo cửa sổ {a: ô trái, p: ô xem video, f: timeline}; nhớ cho mọi video */
let boCuc = null;
function datBoCuc() {
  const o = $("#app"), R = o.clientWidth, C = o.clientHeight, b = boCuc || {}, st = o.style;
  const p = b.p ? kep(b.p * R, 220, R - 480) : 0, pt_ = p || $("#giua").offsetWidth, a = b.a ? kep(b.a * R, 200, Math.max(200, R - pt_ - 268)) : 0;
  p ? st.setProperty("--p", p + "px") : st.removeProperty("--p");
  a ? st.setProperty("--a", a + "px") : st.removeProperty("--a");
  b.f ? st.setProperty("--f", kep(b.f * C, 120, C - 250) + "px") : st.removeProperty("--f");
}
[["#k1", "a"], ["#k2", "p"], ["#k3", "f"]].forEach(([id, k]) => {
  const n = $(id);
  n.onpointerdown = e => { e.preventDefault(); n.setPointerCapture(e.pointerId); n.classList.add("on"); };
  n.onpointermove = e => {
    if (!n.classList.contains("on")) return;
    const o = $("#app"), R = o.clientWidth, C = o.clientHeight;
    boCuc = {...boCuc, [k]: k === "a" ? kep(e.clientX, 200, R - $("#giua").offsetWidth - 268) / R : k === "p" ? kep(R - e.clientX, 220, R - $("#trai").offsetWidth - 268) / R : kep(C - e.clientY, 120, C - 250) / C};
    datBoCuc();
  };
  n.onpointerup = n.onpointercancel = () => { if (n.classList.contains("on")) { n.classList.remove("on"); goiApp("luu", {bo_cuc: boCuc}); } };
  n.ondblclick = () => { boCuc = {...boCuc}; delete boCuc[k]; datBoCuc(); goiApp("luu", {bo_cuc: boCuc}); };
});
addEventListener("resize", datBoCuc);
new ResizeObserver(() => { if (D) { coKhung(); veTimeline(); veKhung(); } }).observe($("#khung"));
gui("streamlit:componentReady", {apiVersion: 1});
