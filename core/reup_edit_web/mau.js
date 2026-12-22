/* KIEU = kiểu dựng sẵn cho phụ đề. HINH = hình khối. VAO, LAP = chuyển động. */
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
const HINH = [["Ô vuông", "hop", 0.5, 0.12, "#FFD900"], ["Hình tròn", "tron", 0.3, 0.169, "#DC2626"], ["Khung viền", "khung", 0.6, 0.25, "#FFE600"], ["Vòng khoanh", "vong", 0.36, 0.2, "#EF4444"], ["Mũi tên", "mui_ten", 0.36, 0.08, "#EF4444"]];
const VAO = [["", "Không"], ["mo", "Mờ dần"], ["to", "Phóng to"], ["len", "Trượt lên"], ["xuong", "Trượt xuống"], ["trai", "Từ trái"], ["phai", "Từ phải"]];
const LAP = [["", "Không"], ["nhun", "Nhún"], ["lac", "Lắc"]];
