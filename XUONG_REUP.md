# Xưởng Reup: quy trình và ghi chú lỗi

Xưởng Reup lấy video Douyin, dịch sang tiếng Việt, lồng tiếng, chèn phụ đề và che chữ Trung, rồi xuất ra file MP4.
Code nằm ở: `core/douyin.py` (Douyin), `core/reup.py` (xử lý video), `core/reup_viec.py` (việc chạy nền),
`core/reup_ui.py` (giao diện), `core/reup_edit.py` + `core/reup_edit_ui.py` + `core/reup_edit_web/` (Edit video).

## Quy trình

1. **Tìm video** (tab Tìm video)
   - Gõ từ khóa tiếng Việt, chọn số video, độ dài tối đa và **khung hình**: Tất cả, Dọc 9:16 hoặc Ngang 16:9.
   - Tool dịch từ khóa sang tiếng Trung, mở Douyin trong một cửa sổ Chrome đặt ngoài màn hình (chạy ẩn), gom
     video rồi chấm điểm.
   - Điểm 100 = tương tác 50 + hợp ngách nông nghiệp 30 + dễ làm lại 20.
   - Bấm nút **Chọn** dưới mỗi video (nút sáng lên "✓ Đã chọn"), rồi bấm **Làm N video đã chọn**. Video được đưa
     vào tab Tiến trình và máy bắt đầu làm luôn. Máy đang bận thì video xếp hàng, nên chọn thêm lúc nào cũng được.
   - Video đã đưa vào Tiến trình hoặc đã xong **không hiện trong kết quả nữa**, video mới lấp chỗ.
   - Video bác đã làm ở chỗ khác: bấm **Đánh dấu đã làm** dưới thẻ, video bị ẩn, các lần tìm sau cũng không hiện.
     Danh sách lưu ở `data/reup/da_lam.json`.
   - Nút **Hiện N video đã làm** (to, xanh khi bật) để xem lại các video bị ẩn. Video tự đánh dấu có nút
     **Bỏ dấu đã làm** để hiện lại. Thẻ xếp theo hàng 6 video, thẻ nào cũng cao bằng nhau.
   - Không có tài khoản Douyin: dán link `v.douyin.com/...` vào ô bên phải.
   - Đang làm video vẫn tìm / dán link khác được. Tìm và lấy link dùng chung một Chrome Douyin, nên nếu bấm cùng
     lúc thì việc sau chờ việc trước đóng Chrome (vài chục giây) rồi tự chạy, log ghi "Chrome Douyin đang bận".
2. **Tiến trình** (tên cũ: Hàng làm)
   - Mặc định: dịch xong, mỗi video dừng ở trạng thái "Chờ bác xem & duyệt".
     - Bấm **Duyệt sub** để mở bảng sửa, có video gốc bên cạnh để đối chiếu, rồi bấm **Lồng tiếng & xuất**.
     - Bấm **Xuất luôn** nếu không cần sửa. Nút cam **Lồng tiếng & xuất N video đã dịch** xuất tất cả video đang chờ duyệt một lần.
     - Nếu chia câu sai thì bấm **Làm lại từ đầu**.
   - Nút **Không cần duyệt sub: ĐANG TẮT / ĐANG BẬT** (khung nét đứt khi tắt, xanh khi bật) chỉ cần bật 1 lần. Từ đó video nào đưa vào tiến trình, app
     làm thẳng tới xong. Lúc bật, các video đang chờ duyệt cũng được làm luôn.
   - Tắt app giữa chừng: video đang làm trở về "Chờ làm".
3. **Lồng tiếng và xuất**
   - Giọng dùng chung với Xưởng Dựng Phim: Vbee, ElevenLabs, Giọng của tôi (OmniVoice), Miễn phí.
     Máy nào có giọng đã train (`<OmniVoice>\\<tên giọng>` có `lora` + `giong.pt`) thì tự hiện trong màn hình edit.
   - Giọng đang chọn lỗi thì video đó chuyển sang giọng miễn phí. Câu nào vẫn lỗi thì bỏ giọng câu đó nhưng giữ
     phụ đề.
4. **Video xong**
   - Mỗi hàng có 6 video. Mỗi video có nút **Tải xuống**; có nút **Tải hết về** để tải tất cả.
   - Video được chép vào `<thư mục gốc>\KHO VIDEO\REUP DOUYIN`; trên máy anh Sơn là `D:\SONIX_UP_VIDEO\KHO VIDEO\REUP DOUYIN`.
   - Video làm xong luôn tự chép vào thư mục xuất đã chọn (xem Bước xuất).

5. **Edit video** (nút ở Tiến trình và Video xong)
   - Timeline (dòng thời gian): kéo khối để dời, kéo mép để dài / ngắn, **S** cắt, **Delete** xóa, Ctrl+Z lùi.
     Lớp nằm trên trong timeline thì đè lên lớp dưới. Riêng hàng "Video gốc" luôn là nền dưới cùng.
   - Cắt bỏ một đoạn video: các phần sau tự dồn lên, câu phụ đề nằm trong đoạn đó bị xóa theo.
   - Kho ảnh / video nhân vật / nhạc ở `data/reup/kho`, dùng chung mọi video. Nhân vật nền xanh được tự xóa nền.
   - Cắt, tách: Ctrl + B (hoặc S). Video nhân vật / nhạc: kéo mép trái là bỏ hẳn đoạn đầu của file (`s`), hết file thì
     lặp lại từ `lap`, đoạn đã bỏ không hiện lại. Ô «Bỏ đầu (giây)» bỏ đoạn đầu mà vẫn hiện từ đầu video.
   - Ctrl + C / X / V: chép, cắt, dán phần đang chọn tại vạch trắng, dán được sang video khác. Vạch nằm trên khối cùng loại
     thì dán nối ngay sau khối đó.
   - Hình chạy theo giọng (`reup_khop`, mặc định bật; `reup_edit.khop_hinh`): mỗi câu là 1 đoạn hình, tua 0.4x - 2x cho vừa
     giọng đọc, nghỉ 0,12 giây giữa 2 câu. Tạo giọng xong là tự khớp; dời / xóa câu thì bấm «Khớp lại». Bật thì video không
     edit cũng xuất qua dự án edit (cùng kiểu mặc định).
   - Kéo vạch giữa các ô (trái / giữa / xem video / timeline) để chỉnh cỡ, bấm đúp vạch để về như cũ. App nhớ cỡ cho
     mọi video (`reup_edit_bo_cuc`). Dưới khung xem có thanh thời lượng, kéo để tua.
   - Video nhân vật: bấm vào video, chọn **Tách người khỏi nền** (`core/tach_nguoi.py`, AI RobustVideoMatting chạy CPU
     trong máy, mô hình 15 MB tự tải lần đầu, giấy phép GPL-3.0). Quay nền nào cũng được. Kết quả giữ trong kho
     (`<mã>_tach.webm`), đã cắt sát người. Xóa nền theo màu chỉ để cho phông xanh.
   - Giọng đọc: chọn giọng + tốc độ ngay đầu danh sách phụ đề, có Nghe thử (đọc rồi thì dùng lại file, không tốn
     ký tự). Giọng này riêng cho video đó và được lưu trong cài đặt sẵn; chưa chọn thì theo tab Giọng & phụ đề.
     Đổi giọng xong bấm **Tạo giọng**. Trong màn hình edit, câu lỗi thì báo lý do, không tự đổi sang giọng khác.
   - Mặc định khi mở là kiểu cũ: làm mờ chữ gốc + phụ đề theo tab Giọng & phụ đề. Muốn khác thì chỉnh sau.
   - **Cài đặt sẵn** (`data/reup/khuon`, trong code gọi là khuôn): chỉnh 1 video mẫu, bấm **Lưu cài đặt sẵn**, đặt tên.
     Giữ kiểu phụ đề, chữ, nhân vật, nhạc, âm lượng. Đổi tên / xóa trong Edit video hoặc ở đầu tab Tiến trình.
   - Tab Tiến trình có ô "Cài đặt sẵn dùng chung" (cho mọi video) và ô chọn riêng ở từng video (`viec.json` khóa
     `khuon`: không có = theo chung, `-` = mặc định). Video chưa edit và để mặc định thì xuất bằng đường cũ `reup.xuat`.
   - Phụ đề trong cài đặt sẵn vẫn nằm đúng chỗ phụ đề gốc của từng video, trừ khi video mẫu đã kéo phụ đề đi chỗ khác.
   - **Nhạc**: nghe thử, chọn 1 bài nền. Lấy từ kho, từ `TÀI NGUYÊN` của Xưởng Dựng Phim và thư mục nhạc đăng video.
   - Bấm vào tên video ở góc trên để đổi tên (cũng là tên file xuất). Chữ `{ten}` tự thay bằng tên video.
   - Bố cục kiểu CapCut, chiếm trọn cửa sổ app: trên trái là thư viện (Tệp, Âm thanh, Văn bản, Hình / mờ, Cài đặt sẵn),
     giữa là danh sách tất cả phụ đề sửa được tại chỗ (thêm tab Kiểu phụ đề và Chỉnh phần đang chọn), phải là khung xem,
     dưới là timeline. Ctrl + lăn chuột = giãn / thu timeline (app chặn phóng to cả trang). Không còn tiêu đề mẫu.
   - Nhập file ngay trong màn hình edit: gửi từng khúc 6 MB (việc `nhap`), app nhận xong mới gửi khúc sau.
   - Dự án lưu trong `viec.json` (khóa `edit`). Màn hình edit và lúc xuất dùng chung bộ vẽ `ve.js`.
   - "Làm lại từ đầu" trong Duyệt sub sẽ xóa cả bản edit.

**Bước xuất:** chọn thư mục đầu ra (`reup_thu_muc`) và độ nét 1080p / 2K / 4K (`reup_do_net`, tính theo cạnh ngắn) ở tab Tiến
trình hoặc trong hộp hiện ra khi bấm Xuất video ở màn hình edit; chọn 1 lần app nhớ. Thư mục: KHO VIDEO/REUP DOUYIN (mặc định), CHƯA UP
của kênh TikTok, YouTube, Shopee, Facebook, hoặc thư mục tự ghi. Video xong luôn được chép vào đó, bản gốc vẫn giữ ở
`data/reup/ket_qua`. Đã chép rồi (kể cả đã đăng, file sang ĐÃ UP) thì không chép lại (`reup.da_luu`).

## Lỗi đã gặp và cách sửa

| Lỗi | Nguyên nhân | Đã sửa |
|---|---|---|
| Tìm ở chế độ chạy ngầm hoàn toàn (headless) lần nào cũng bị Douyin bắt mã xác nhận | Douyin chặn Chrome không có cửa sổ | Mở Chrome thật nhưng đặt cửa sổ ngoài màn hình. Bị chặn thì chờ 20 giây thử lại, vẫn bị thì nhờ bác bấm Đăng nhập Douyin để kéo mảnh ghép |
| Một từ khóa không ra video làm mất hết kết quả (mất 32 video) | Lỗi một từ khóa làm hỏng cả lượt | Từ khóa lỗi thì bỏ qua, giữ kết quả các từ khóa khác |
| Nút Xem không mở được | Link Douyin không mở được trong cửa sổ app | Tải video về rồi phát ngay trong app |
| Video không có lời nói (chỉ có nhạc và chữ tiêu đề) bị dịch thành 1 câu dài 48 giây từ dòng tiêu đề đứng yên | Lấy nhầm dòng chữ đứng yên làm lời thoại | Chỉ lấy dòng chữ có nội dung thay đổi (ít nhất 3 câu khác nhau). Không có thì báo rõ "video không có lời nói", không làm bừa |
| Một video 37 giây bị chia vụn 27 câu, mỗi câu chưa tới 1 giây | Bộ nghe tiếng ngắt theo từng hơi | Gộp các câu ngắn liền nhau (tối đa 5,5 giây). Không gộp qua ý mới (第一, 第二, 然后...) hay sau dấu chấm câu |
| "对水30斤" dịch thành "Pha 15 **ký** nước" | AI đổi cân Trung Quốc ra ký nhưng quên nước tính bằng lít | Thêm luật: nước đổi ra lít ("pha 15 lít nước") |
| "牙虫红蜘猪" dịch thành "Sâu, nhện đỏ, **bọ trĩ**" (tự thêm bọ trĩ) | Bộ nghe tiếng viết sai chữ đồng âm (牙虫 = 蚜虫 rệp, 红蜘猪 = 红蜘蛛 nhện đỏ); AI đoán thêm | Thêm danh sách chữ đồng âm hay sai vào lệnh dịch; cấm thêm sâu bệnh không có trong câu gốc |
| Tạo giọng lâu, có câu đứng hơn 1 phút | Đọc lần lượt từng câu; giọng miễn phí treo không tự bỏ | `reup.doc_loat`: Vbee 6 câu, ElevenLabs / miễn phí 3 câu cùng lúc; quá 25 giây thì gửi lại; giọng miễn phí bị từ chối ngẫu nhiên thì thử tới 20 lần; chỉ câu lỗi mới đổi giọng |
| Chữ có dấu bị lệch phông | Arial Black, Impact của Windows thiếu ấ, ớ, ư, ế... | Bỏ 2 phông này; dự án cũ đổi sang Montserrat, Anton (`PHONG_THAY` trong ve.js) |
| Phụ đề bị lặp ý ("hái ăn liền" rồi lại một câu nữa y ý đó) | Bộ nghe chẻ ra mảnh vụn nghe sai ("星期又食用"), AI dịch lại ý câu trước | Dặn AI để trống mảnh vụn; `reup._bo_lap` xóa câu trùng câu liền trước |
| Xóa câu phụ đề thì thừa khoảng trống | Hình của câu đó vẫn còn, không có tiếng | Đang bật «Hình chạy theo giọng» thì xóa câu là tự khớp lại, hình dồn vào câu trước |
| Vbee hết lượt ký tự; giọng miễn phí thỉnh thoảng không trả tiếng | Lỗi phía dịch vụ | Tự chuyển giọng; câu lỗi thì giữ phụ đề, không hỏng cả video |
| Chữ "Gốc: ..." lọt ra phía trên các thẻ kết quả | Mô tả gốc có dấu xuống dòng làm vỡ khung HTML | Bỏ dấu xuống dòng trong phần mô tả hiện khi đưa chuột lên thẻ |
| Đánh dấu đã làm xong các thẻ lệch hàng, lộn xộn | Mỗi cột xếp thẻ riêng, thẻ có nút đánh dấu cao hơn thẻ không có | Mỗi hàng 6 thẻ dựng chung một lần; thẻ nào cũng có đủ 3 hàng nút |
| Đang làm video (dán link + "Lấy xong làm luôn") thì nút Tìm bị khóa | Việc lấy link làm luôn video trong cùng một việc, và nút Tìm bị khóa khi có bất kỳ việc Douyin nào chạy | Lấy link xong thì giao video cho việc Làm video riêng rồi kết thúc; nút Tìm chỉ khóa khi đang tìm; Chrome Douyin dùng chung theo lượt (khóa `data/reup/douyin.khoa`) |
| Video lấy từ link bị treo ở bước "Tải video" (file 0 byte suốt 6 phút, 22/12) | Một link tải của Douyin đứng im và lệnh tải không tự bỏ cuộc dù đã đặt giới hạn chờ | Canh giờ cứng: quá 20 giây không nhận thêm dữ liệu thì bỏ, thử link khác (tối đa 12 link); bỏ link "dash" (hình và tiếng tách riêng, tải về sẽ mất tiếng) |
| Đang làm 3 video thì không chọn thêm được | Nút bị khóa khi máy đang chạy | Video chọn thêm được xếp hàng, máy làm tiếp sau video đang chạy |
| Chép code mới, đóng mở lại cửa sổ vẫn không thấy nút Edit video | Đóng cửa sổ thì giao diện vẫn chạy nền bằng code cũ | Mở app là so giờ: code mới hơn giao diện đang chạy thì tự tắt giao diện cũ và bật lại (`desktop.ui_cu`, `tat_ui`); bộ đăng không bị đụng tới |
| Nút Edit video không có màu | Giao diện chung đặt màu nút bằng `!important` nên đè mất | Màu nút riêng cũng phải ghi `!important` (`CSS_EDIT`) |
| Chép file lên máy đè mất phần làm ở phiên khác | Máy đang chạy nhánh khác mới hơn | Trước khi chép: so MD5 file trên máy với bản cũ trong git, khác thì gộp nhánh trước |
| Nghe tiếng trên video tiếng Việt bị treo vài phút | Ép ngôn ngữ là tiếng Trung | Để bộ nghe tự nhận ngôn ngữ (khoảng 5 giây) |

**Lưu ý:** video dịch trước bản sửa này vẫn giữ bản dịch cũ. Bấm **Duyệt sub** rồi bấm **Làm lại từ đầu** để
nghe, chia câu và dịch lại theo cách mới.

## Tự tắt máy khi xong

Nút ở đầu Trang chủ (`core/tat_may.py`, bộ đăng gọi mỗi vòng). Tắt khi: đã có việc chạy, hết việc, không còn video chờ
tải lên / bài hẹn hôm nay, và 5 phút không ai đụng máy. Mở app mà code mới hơn thì bộ đăng cũng tự dừng rồi bật lại.

## Còn phải theo dõi

- Câu kêu gọi theo dõi kênh gốc ("关注我...") được AI để trống, nên không đọc. Đây là cố ý, vì không nên đọc lời
  mời theo dõi kênh Trung Quốc.
- Bộ nghe tiếng vẫn có thể viết sai chữ đồng âm mới, ví dụ "番茄节的秘密" thành "bí mật mấu cà chua". Nên đọc
  lướt bản dịch trước khi duyệt.
- Máy Sơn đi làm chạy bằng CPU: mỗi video 1 phút mất khoảng 3-5 phút.
