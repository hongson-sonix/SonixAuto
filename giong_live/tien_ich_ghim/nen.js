const goi = async (than) => (await fetch("http://127.0.0.1:8795/api/ghim", {
  method: "POST", headers: { "X-Giong-Live": "1" }, body: JSON.stringify(than)
})).json();

// Chạy trong chính trang TikTok LIVE, dùng bộ gọi API trang đã nạp sẵn.
async function ghimTrongTrang(productId) {
  const chunk = window.webpackChunkecom_streamer;
  if (!Array.isArray(chunk)) return { ok: false, loi: "Trang LIVE chưa tải xong" };
  let req = null;
  chunk.push([[`giong-live-${Date.now()}`], {}, (r) => { req = r; }]);
  let api = null;
  for (const [id, f] of Object.entries(req?.m || {})) {
    if (!Function.prototype.toString.call(f).includes("/streamer_desktop/live_product/pin")) continue;
    try { api = Object.values(req(id) || {}).find((v) => v?.PinLiveProduct && v?.ListLiveProduct); } catch {}
    if (api) break;
  }
  if (!api) return { ok: false, loi: "Không tìm thấy chức năng ghim của TikTok" };
  const timPhong = (o, sau = 0) => {
    if (!o || typeof o !== "object" || sau > 6) return "";
    for (const k of ["room_id", "roomId", "room_id_str"]) if (/^[1-9]\d+$/.test(typeof o[k] === "string" ? o[k] : "")) return o[k];
    for (const v of Object.values(o)) { const r = timPhong(v, sau + 1); if (r) return r; }
    return "";
  };
  const phong = timPhong((await api.GetLiveRoomInfo({}))?.data);
  if (!phong) return { ok: false, loi: "Chưa có phiên LIVE" };
  const ds = (await api.ListLiveProduct({ room_id: phong }))?.data || {};
  if (String(ds.introduce_id || ds.pin_id || ds.pinned_product_id || "") === productId) return { ok: true };
  if (Array.isArray(ds.products) && ds.products.length && !JSON.stringify(ds.products).includes(productId))
    return { ok: false, loi: "Sản phẩm không có trong giỏ LIVE" };
  const kq = await api.PinLiveProduct({ room_id: phong, product_id: productId, op: 1 });
  return Number(kq?.code ?? -1) === 0 ? { ok: true } : { ok: false, loi: String(kq?.message || `TikTok trả mã ${kq?.code}`) };
}

chrome.runtime.onMessage.addListener((tin, nguoiGui) => {
  if (tin !== "hoi_viec" || !nguoiGui.tab?.id) return;
  (async () => {
    const viec = await goi({});
    if (!viec.id) return;
    let kq;
    try {
      const [r] = await chrome.scripting.executeScript({
        target: { tabId: nguoiGui.tab.id }, world: "MAIN", func: ghimTrongTrang, args: [viec.id] });
      kq = r?.result || { ok: false, loi: "Trang LIVE không phản hồi" };
    } catch (e) { kq = { ok: false, loi: String(e?.message || e) }; }
    await goi({ xong: viec.id, ...kq });
  })().catch(() => {});  // app Giọng Live đang tắt thì thôi
});
