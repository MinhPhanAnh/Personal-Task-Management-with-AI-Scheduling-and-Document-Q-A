# task_management

Nhịp ngày là ứng dụng quản lý công việc cá nhân chạy local. Trợ lý Gemini hiểu mô tả công việc bằng tiếng Việt và trả lời câu hỏi dựa trên tài liệu trong tài khoản, kèm tên file và vị trí trích dẫn.

## Chạy bản cơ bản

### Windows với PowerShell

Khởi động Docker Desktop với Linux containers. Trong thư mục `task_management` sau khi clone, chạy lệnh sau.

```powershell
docker compose up --build
```

### macOS hoặc Linux

Khởi động Docker Desktop trên macOS hoặc Docker Engine với Docker Compose v2 trên Linux. Trong thư mục `task_management` sau khi clone, chạy lệnh sau.

```sh
docker compose up --build
```

Mở [Nhịp ngày](http://localhost:5173), đăng ký bằng email và mật khẩu, rồi tạo công việc hoặc tải tài liệu. Lần chạy đầu tải các ảnh và thư viện vào container. FastAPI tự chạy migration sau khi PostgreSQL sẵn sàng. Chỉ cổng web được công bố trên địa chỉ loopback. Vite chuyển các yêu cầu `/api` đến FastAPI cùng nguồn. PostgreSQL kết nối qua mạng Docker nội bộ.

Để chạy nền, thêm `-d`. Dùng `docker compose stop` để dừng và `docker compose up -d` để mở lại. Volume `database` giữ tài khoản, phiên, công việc, metadata và vector. Volume `uploads` giữ file gốc. Lệnh `docker compose down -v` xóa cả hai volume.

Lịch dùng múi giờ `Asia/Ho_Chi_Minh`. Ngày và Tuần có khung 15 phút. Bấm một ô để chọn 15 phút, kéo qua nhiều ô để chọn khoảng dài hơn, hoặc bấm dấu cộng ở hàng Cả ngày. `24:00` biểu thị cuối ngày khi chọn giờ kết thúc. Mục **Quan trọng sắp tới** lấy bảy ngày tính từ hôm nay và hiển thị những việc chưa xong ở mức Quan trọng hoặc Rất quan trọng.

## Bật Gemini và RAG

Tạo `.env` từ mẫu trong thư mục dự án. Nếu đã có `.env`, mở file hiện có để cập nhật.

```powershell
# Windows PowerShell
Copy-Item .env.example .env
```

```sh
# macOS hoặc Linux
cp .env.example .env
```

Điền `GEMINI_API_KEY` bằng key từ Google AI Studio, sau đó chạy `docker compose up -d` để nạp cấu hình mới. Key nằm ở backend. Cần kết nối Internet và quyền gọi hai model; các file gốc vẫn nằm trong volume local. Nội dung được trích từ file sẽ được gửi đến Gemini để tạo embedding. Khi hỏi, ứng dụng gửi câu hỏi và các đoạn liên quan thuộc tài khoản đang đăng nhập. [Tạo Gemini API key](https://aistudio.google.com/app/apikey)

- **Tạo việc từ mô tả.** Thử “Ngày mai 9h đến 9h30 ôn chương 3, rất quan trọng”. `gemini-3.1-flash-lite` trả dữ liệu có cấu trúc để FastAPI kiểm tra. Bấm **Mở bản nháp**, chỉnh thông tin nếu cần rồi lưu. Thử “Mai học” để kiểm tra trợ lý hỏi thêm ngày giờ còn mơ hồ.
- **Hỏi tài liệu.** Tải một file có nội dung tiếng Việt. Khi trạng thái là **Đã lập chỉ mục**, đặt câu hỏi cụ thể hoặc hỏi các đầu việc tài liệu nêu. Ứng dụng dùng `gemini-embedding-2` để tạo vector 768 chiều và dùng pgvector để tìm các đoạn gần nhất. Gemini trả lời dựa trên các đoạn đó. FastAPI kiểm tra trích dẫn nguyên văn trước khi hiển thị tên file và trang, đoạn hoặc slide. Các đề xuất thiếu thời gian mở biểu mẫu với trường thời gian trống. [Gemini Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite) · [Gemini Embedding](https://ai.google.dev/gemini-api/docs/embeddings)
- **File đã tải trước khi bật Gemini.** Các file hợp lệ ở trạng thái **Chờ lập chỉ mục**. Sau khi nạp key, vào **Tài liệu**, bấm nút **Lập chỉ mục** cạnh file cần dùng. PDF cần có lớp văn bản. DOC dùng LibreOffice headless trong container. TXT hỗ trợ UTF-8 hoặc UTF-16 có BOM. Giới hạn file gốc là 20 MB.

## Bật Google OAuth

Trong Google Cloud Console, cấu hình màn hình đồng ý và tạo OAuth client loại **Web application**. Nếu ứng dụng Google ở chế độ thử nghiệm, thêm email muốn dùng vào danh sách người dùng thử. Thêm callback sau vào **Authorized redirect URIs**.

```text
http://localhost:5173/api/auth/google/callback
```

Điền `GOOGLE_CLIENT_ID` và `GOOGLE_CLIENT_SECRET` vào `.env`, sau đó chạy `docker compose up -d`. Nút **Tiếp tục với Google** xuất hiện khi cả hai giá trị được cấu hình. Mở trình duyệt bằng đúng địa chỉ `http://localhost:5173` đã đăng ký. Tài khoản email và Google đều nhận cookie phiên của ứng dụng. Nếu email đã được đăng ký, dùng phương thức đăng nhập ban đầu cho tài khoản đó. [Google OAuth cho ứng dụng web](https://developers.google.com/identity/protocols/oauth2/web-server)

## Kiểm thử

`tests/smoke.py` kiểm tra đăng nhập, phiên, CSRF, việc theo giờ và cả ngày, tải file, quyền truy cập giữa hai tài khoản và độ bền của dữ liệu. Chạy với cấu hình cơ bản và một bộ volume thử riêng. `statePath` là đường dẫn file JSON tạm dùng để kiểm tra lại sau khi dừng và mở Compose.

```powershell
$statePath = Join-Path $env:TEMP 'task-management-smoke.json'
python tests/smoke.py create $statePath
docker compose stop
docker compose up -d --wait
python tests/smoke.py verify $statePath
docker compose stop frontend backend
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Get-Content -Raw -Encoding utf8 tests/rag_integration.py | docker compose run --rm --no-deps -T backend python -
docker compose up -d --wait
```

```sh
state_path="${TMPDIR:-/tmp}/task-management-smoke.json"
python3 tests/smoke.py create "$state_path"
docker compose stop
docker compose up -d --wait
python3 tests/smoke.py verify "$state_path"
docker compose stop frontend backend
docker compose run --rm --no-deps -T backend python - < tests/rag_integration.py
docker compose up -d --wait
```

`tests/rag_integration.py` tạo tài khoản và tài liệu thử, dùng PostgreSQL/pgvector thật với phản hồi HTTP Gemini mô phỏng. Bài kiểm thử bao gồm bản nháp tiếng Việt, câu hỏi làm rõ, xếp hạng đoạn văn, giới hạn dữ liệu theo tài khoản, trích dẫn và gợi ý công việc.

### Kết quả kiểm thử trên Windows ngày 14/12/2026

- Bản clone sạch chạy thành công bằng `docker compose up --build -d --wait`. Trên Chrome đã kiểm tra bố cục máy tính và điện thoại, kéo chọn và chạm chọn khung giờ, việc cả ngày, sửa và hoàn thành việc, tải file và tải lại trang.
- PostgreSQL và volume file gốc giữ dữ liệu sau khi dừng và mở lại Compose. Hai tài khoản thử chỉ truy cập được dữ liệu của mình. Đã kiểm tra trích văn bản và vị trí nguồn với PDF, DOC, DOCX, TXT và PPTX, cùng thông báo lỗi cho PDF thiếu lớp văn bản.
- Với phản hồi Gemini mô phỏng, đã kiểm tra luồng làm rõ mô tả tiếng Việt, lưu bản nháp đã chỉnh, truy xuất bằng pgvector, kiểm tra trích dẫn và mở biểu mẫu gợi ý. Với phản hồi Google mô phỏng, đã kiểm tra OAuth state, PKCE, nonce và tạo phiên đăng nhập ứng dụng.
- Kiểm thử trực tiếp với máy chủ Gemini và trang đăng nhập Google còn chờ thông tin xác thực thật.
