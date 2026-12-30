# Sonix Auto: ghi chú cho Claude

- Đọc `MAY_TINH.md` trước: anh Sơn gọi máy bằng tên thường gọi ("Sơn ở nhà" = DESKTOP-D0VNNOR, "Sơn đi làm" = DESKTOP-N1VK96B).
- Trả lời bằng tiếng Việt, gọi anh Sơn là "bác", xưng "em"; từ tiếng Anh phải kèm nghĩa.
- Chỉ phát hành lên `main` khi anh Sơn xác nhận "phát hành".
- Thư mục video: khi mở app (cả máy mới cập nhật lên), app tự tạo thư mục còn thiếu trong thư mục gốc (`core/thu_muc.py`): kênh TikTok, `SHOPEE/<tài khoản>`, `YOUTUBE/<tài khoản>`, `FACEBOOK/<nick hoặc Trang>` (CHƯA UP · ĐÃ UP · VIDEO LỖI · ẢNH BÀI ĐĂNG), `REUP DOUYIN`. Thêm nền tảng mới thì thêm vào đây.
- Bác trỏ thư mục nào thì lấy video đúng thư mục đó (`vq.tro_thu_muc`). CHƯA UP do app tạo cho kênh: đăng xong chuyển sang ĐÃ UP. Thư mục khác trên máy: không chuyển file gốc, chỉ nhớ đã đăng tới đâu. `vq.move` xét theo chỗ file đang nằm, không theo cài đặt hiện tại.
- Ảnh đại diện thật của mọi kênh (`core/anh_dai_dien.py`, lưu `data/avatar`): đăng nhập kênh nào xong là lấy ảnh ngay (`khi_dang_nhap`). Thêm nền tảng mới thì gọi hàm này.
- Kho video chung (`core/kho.py`, `core/kho_ui.py`, mục "Kho video" ở Trang chủ): 1 file video đăng nhiều nơi (Shopee, YouTube, Trang, FB cá nhân), không chép file. Nguồn: `REUP DOUYIN` (Xưởng Reup, không chuyển file), `KHO VIDEO/XƯỞNG DỰNG VIDEO`, `KHO VIDEO/NGUỒN KHÁC`, kênh TikTok chọn ở tab Nguồn. Tab đăng xong không được chuyển file của kho (`kho.la_cua_kho`); mọi nơi xong hết thì `kho.don` chuyển file trong KHO VIDEO sang `ĐÃ ĐĂNG HẾT`. Thư mục riêng từng tài khoản vẫn giữ.
