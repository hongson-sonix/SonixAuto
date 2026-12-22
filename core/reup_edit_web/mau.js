/* Mẫu chữ. KIEU = kiểu dùng cho cả phụ đề lẫn chữ. MAU = bố cục có sẵn (1 hoặc nhiều chữ / hình đặt cùng lúc). */
const GOC_KIEU = {font: "Arial", co: 4, mau: "#FFFFFF", vien: "", vien_day: 0, nen: "", nen_mo: 1, nen_kieu: "khoi", bo: 0, dam: true, nghieng: false, hoa: false, bong: "", bong_mau: "", rong: 0.9};
const KIEU = {
  "Nền vàng chữ đen": {mau: "#000000", nen: "#FFD900", nen_kieu: "dong"},
  "Trắng viền đen": {mau: "#FFFFFF", vien: "#000000", vien_day: 9},
  "Vàng viền đen": {mau: "#FFE600", vien: "#000000", vien_day: 9, font: "Be Vietnam Pro"},
  "Nền đỏ chữ trắng": {mau: "#FFFFFF", nen: "#DC2626", nen_kieu: "dong", bo: 14},
  "Nền xanh lá": {mau: "#FFFFFF", nen: "#15803D", nen_kieu: "khoi", bo: 25, font: "Be Vietnam Pro"},
  "Nền đen mờ": {mau: "#FFFFFF", nen: "#000000", nen_mo: 0.55, bo: 20, font: "Be Vietnam Pro"},
  "Nền trắng chữ đỏ": {mau: "#DC2626", nen: "#FFFFFF", nen_kieu: "dong", bo: 16, font: "Montserrat SX"},
  "Chữ nổi 3D": {mau: "#FFE600", vien: "#7C2D12", vien_day: 5, bong: "noi", bong_mau: "#431407", font: "Baloo 2"},
  "Đèn neon": {mau: "#FFFFFF", bong: "neon", bong_mau: "#22D3EE", font: "Baloo 2"},
  "Đậm cao": {mau: "#FFFFFF", vien: "#000000", vien_day: 7, font: "Anton", hoa: true},
  "Truyện tranh": {mau: "#FFE600", vien: "#1D1D1D", vien_day: 7, bong: "noi", bong_mau: "#1D1D1D", font: "Bangers"},
  "Viết tay": {mau: "#FFFFFF", bong: "mem", font: "Pacifico"},
};
const kieu = (ten, them) => ({...GOC_KIEU, ...KIEU[ten], ...them});
const C = (chu, x, y, k) => ({loai: "chu", chu, x, y, ...k});
const HK = (hinh, x, y, w, h, mau, them) => ({loai: "hinh_khoi", hinh, x, y, w, h, mau, mo: 1, goc: 0, ...them});
const MAU = [
  ["Tiêu đề 2 dòng", [C("BÍ QUYẾT NĂNG SUẤT CAO", 0.5, 0.13, kieu("Vàng viền đen", {co: 4.8, hoa: true, font: "Montserrat SX", vao: "to"})), C("Bà con nên biết sớm", 0.5, 0.245, kieu("Nền đỏ chữ trắng", {co: 3.4, vao: "len"}))]],
  ["Tiêu đề theo tên video", [C("{ten}", 0.5, 0.14, kieu("Trắng viền đen", {co: 4.6, font: "Montserrat SX", vien: "#B91C1C", vien_day: 11}))]],
  ["Khung tiêu đề trên", [HK("hop", 0.5, 0.075, 1, 0.15, "#15803D"), C("KỸ THUẬT NHÀ NÔNG", 0.5, 0.085, kieu("Trắng viền đen", {co: 4.2, vien_day: 0, font: "Montserrat SX"}))]],
  ["Đậm cao", [C("Sai một ly\nđi cả vườn", 0.5, 0.2, kieu("Đậm cao", {co: 7, vao: "to"}))]],
  ["Cảnh báo", [C("⚠️ CẢNH BÁO", 0.5, 0.13, kieu("Nền đỏ chữ trắng", {co: 5, bo: 20, font: "Montserrat SX", lap_cd: "nhun"})), C("Đừng làm sai bước này", 0.5, 0.215, kieu("Nền vàng chữ đen", {co: 3.4}))]],
  ["Bước số", [HK("tron", 0.13, 0.15, 0.17, 0.0956, "#F59E0B"), C("1", 0.13, 0.15, kieu("Trắng viền đen", {co: 6, vien_day: 0, font: "Montserrat SX"})), C("Tên bước làm", 0.58, 0.15, kieu("Nền đen mờ", {co: 3.8, rong: 0.66}))]],
  ["Giá sốc", [C("CHỈ CÒN", 0.5, 0.13, kieu("Trắng viền đen", {co: 3.6, font: "Montserrat SX"})), C("99K", 0.5, 0.215, kieu("Chữ nổi 3D", {co: 10, mau: "#FFE600", lap_cd: "nhun"}))]],
  ["Mời bấm giỏ hàng", [C("Bấm giỏ hàng góc trái 👇", 0.44, 0.67, kieu("Nền vàng chữ đen", {co: 3.4, bo: 25, lap_cd: "nhun"}))]],
  ["Hỏi đáp", [C("Bác đang trồng cây gì?", 0.5, 0.16, kieu("Nền trắng chữ đỏ", {co: 4.4, bo: 30, nen_kieu: "khoi", vao: "to"})), C("Bình luận bên dưới nha", 0.5, 0.245, kieu("Viết tay", {co: 3.4}))]],
  ["Truyện tranh", [C("Trời ơi, coi nè!", 0.5, 0.18, kieu("Truyện tranh", {co: 7, goc: -5, vao: "to"}))]],
  ["Chữ viết tay", [C("Chúc bà con được mùa", 0.5, 0.18, kieu("Viết tay", {co: 5}))]],
  ["Đèn neon", [C("Mẹo hay mỗi ngày", 0.5, 0.18, kieu("Đèn neon", {co: 5.4}))]],
  ["Tên kênh góc dưới", [HK("hop", 0.27, 0.93, 0.5, 0.05, "#0F172A", {mo: 0.75, bo: 40}), C("@tenkenh", 0.27, 0.93, kieu("Trắng viền đen", {co: 2.5, vien_day: 0, font: "Be Vietnam Pro", rong: 0.5}))]],
];
const HINH = [["Ô vuông", "hop", 0.5, 0.12, "#FFD900"], ["Hình tròn", "tron", 0.3, 0.169, "#DC2626"], ["Khung viền", "khung", 0.6, 0.25, "#FFE600"], ["Vòng khoanh", "vong", 0.36, 0.2, "#EF4444"], ["Mũi tên", "mui_ten", 0.36, 0.08, "#EF4444"]];
const VAO = [["", "Không"], ["mo", "Mờ dần"], ["to", "Phóng to"], ["len", "Trượt lên"], ["xuong", "Trượt xuống"], ["trai", "Từ trái"], ["phai", "Từ phải"]];
const LAP = [["", "Không"], ["nhun", "Nhún"], ["lac", "Lắc"]];
