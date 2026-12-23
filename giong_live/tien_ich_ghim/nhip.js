// Giữ nhịp hỏi việc: tiện ích nền của Chrome tự ngủ, tin nhắn từ trang LIVE đánh thức nó.
const nhip = setInterval(() => {
  try { chrome.runtime.sendMessage("hoi_viec").catch(() => {}); } catch { clearInterval(nhip); }
}, 1500);
