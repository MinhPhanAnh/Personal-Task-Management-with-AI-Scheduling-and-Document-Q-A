<div align="center">
  <h1>Nhịp ngày</h1>
  <p>Quản lý công việc cá nhân bằng tiếng Việt, từ lịch hằng ngày đến hỏi đáp tài liệu có trích dẫn.</p>
  <p>
    <a href="https://task-management-five-jet.vercel.app/"><img alt="Mở bản trực tuyến" src="https://img.shields.io/badge/M%E1%BB%9F_b%E1%BA%A3n_tr%E1%BB%B1c_tuy%E1%BA%BFn-5546C6?style=flat-square&amp;logo=vercel&amp;logoColor=white"></a>
    <a href="https://github.com/MinhPhanAnh/task_management/actions/workflows/ci.yml"><img alt="Kết quả kiểm thử CI" src="https://github.com/MinhPhanAnh/task_management/actions/workflows/ci.yml/badge.svg"></a>
    <img alt="React và TypeScript" src="https://img.shields.io/badge/React-%2B_TypeScript-3178C6?style=flat-square&amp;logo=react&amp;logoColor=white">
    <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-087F72?style=flat-square&amp;logo=fastapi&amp;logoColor=white">
    <img alt="PostgreSQL và pgvector" src="https://img.shields.io/badge/PostgreSQL-pgvector-4169E1?style=flat-square&amp;logo=postgresql&amp;logoColor=white">
  </p>
  <p><a href="#tính-năng">Tính năng</a> · <a href="#chạy-trên-máy">Chạy trên máy</a> · <a href="#kiến-trúc">Kiến trúc</a> · <a href="#triển-khai">Triển khai</a></p>
</div>

![Lịch tuần và trợ lý hiển thị hai bản nháp công việc trên hai ngày khác nhau](docs/media/lich-va-tro-ly.png)

*Giao diện với dữ liệu minh họa.*

## Tính năng

| | Cách sử dụng |
| --- | --- |
| **Lịch cá nhân** | Xem theo ngày, tuần hoặc tháng. Tạo việc cả ngày hoặc chọn khung 15 phút, đặt mức ưu tiên và đánh dấu hoàn thành. Lịch dùng múi giờ Việt Nam. |
| **Trợ lý quản lý việc** | Gõ “15 và 16/12 từ 19h đến 21h30 học bù môn VNR202”. Trợ lý tạo hai bản nháp để bạn chỉnh từng lịch rồi lưu cùng lúc. |
| **Hỏi tài liệu bằng tiếng Việt** | Tải PDF có lớp văn bản, DOC, DOCX, TXT hoặc PPTX, tối đa 20 MB mỗi tệp. Câu trả lời có tên tài liệu và vị trí đoạn trích khi tìm được căn cứ. |
| **Tài khoản cá nhân** | Đăng nhập bằng email hoặc Google khi OAuth được bật. Lịch và tài liệu gắn với tài khoản đang đăng nhập. |

## Chạy trên máy

Cần Git và Docker Compose v2. Trên Windows, khởi động Docker Desktop ở chế độ Linux containers.

~~~sh
git clone https://github.com/MinhPhanAnh/task_management.git
cd task_management
docker compose up --build -d --wait
~~~

Mở [Nhịp ngày trên máy](http://localhost:5173/) và đăng ký bằng email. FastAPI chạy migration khi khởi động. Docker lưu cơ sở dữ liệu và tệp đã tải vào volume. Dùng `docker compose stop` để dừng và `docker compose up -d --wait` để mở lại.

### Bật trợ lý và đăng nhập Google

Tạo `.env` từ [mẫu cấu hình](.env.example) nếu bạn chưa có file. Dùng `Copy-Item .env.example .env` trên PowerShell hoặc `cp .env.example .env` trên macOS và Linux.

| Biến môi trường | Giá trị |
| --- | --- |
| `GEMINI_API_KEY` | Khóa từ Google AI Studio. Bật tạo việc từ tiếng Việt và hỏi tài liệu. |
| `GOOGLE_CLIENT_ID` và `GOOGLE_CLIENT_SECRET` | Thông tin OAuth client loại **Web application**. Bật nút **Tiếp tục với Google**. |
| `APP_ORIGIN` | Origin người dùng mở trong trình duyệt, mặc định `http://localhost:5173`. |

Đăng ký `http://localhost:5173/api/auth/google/callback` trong **Authorized redirect URIs**. Nếu Google OAuth đang ở chế độ thử nghiệm, thêm tài khoản vào danh sách người dùng thử. Áp dụng thay đổi bằng `docker compose up -d --wait`. Các tệp đã tải trước khi bật trợ lý có thể được lập chỉ mục trong mục **Tài liệu**. [Google AI Studio](https://aistudio.google.com/app/apikey) · [Google OAuth cho ứng dụng web](https://developers.google.com/identity/protocols/oauth2/web-server)

## Kiến trúc

~~~mermaid
flowchart LR
    UI["React · TypeScript"] -->|"Yêu cầu /api cùng origin"| API["FastAPI"]
    API -->|"Phiên, lịch và tìm đoạn liên quan"| DB[("PostgreSQL · pgvector")]
    API -->|"Lưu tệp gốc"| Files["Volume local hoặc bucket S3"]
    API -->|"Bản nháp, vector và câu trả lời"| LLM["Gemini API"]
    API -->|"Đăng nhập"| OAuth["Google OAuth"]
~~~

**Tạo lịch** dùng `gemini-3.1-flash-lite` để hiểu mô tả tiếng Việt và trả về danh sách bản nháp có cấu trúc. FastAPI kiểm tra ngày, giờ và các trường trước khi trả về. Khi bạn bấm lưu nhiều việc, cả nhóm được ghi trong một giao dịch PostgreSQL.

**Hỏi tài liệu (RAG)** trích văn bản và lưu embedding 768 chiều từ `gemini-embedding-2`. Khi có câu hỏi, pgvector tìm các đoạn liên quan trong tài liệu của tài khoản hiện tại. FastAPI gửi câu hỏi cùng các đoạn đó đến Gemini và kiểm tra trích dẫn trước khi trả về. Tệp gốc nằm trong kho của ứng dụng. [Tài liệu model Gemini](https://ai.google.dev/gemini-api/docs/models) · [Gemini Embedding](https://ai.google.dev/gemini-api/docs/embeddings)

## Triển khai

Bản demo chạy frontend trên Vercel Hobby, backend và PostgreSQL trên Railway Free, tệp gốc trong bucket S3 riêng tư. Các dịch vụ vận hành theo hạn mức của nhà cung cấp. [Vercel Hobby](https://vercel.com/docs/plans/hobby) · [Railway Free](https://docs.railway.com/pricing/free-plan)

1. **Railway.** Thêm PostgreSQL hỗ trợ extension `vector` và một bucket S3 riêng tư. Triển khai dịch vụ FastAPI từ thư mục `backend/` bằng Dockerfile. Đặt cổng đích `8000` và healthcheck `/api/health`. [PostgreSQL trên Railway](https://docs.railway.com/databases/postgresql) · [Railway Storage Buckets](https://docs.railway.com/storage-buckets)
2. **Vercel.** Chọn thư mục gốc `frontend/` và đặt `API_ORIGIN` bằng origin HTTPS của FastAPI, ví dụ `https://ten-backend.up.railway.app`. [Cấu hình của repo](frontend/vercel.mjs) chuyển tiếp các yêu cầu `/api`.
3. **Cấu hình Railway.** Đặt `APP_ORIGIN` bằng origin HTTPS của frontend Vercel. Nếu bật Google, thêm callback `https://ten-du-an.vercel.app/api/auth/google/callback` vào OAuth client của bản triển khai.
4. **Kiểm tra.** Mở ứng dụng trên Vercel, thử đăng nhập, lưu hai lịch từ một mô tả, tải tệp và hỏi một câu có trích dẫn.

<details>
<summary>Biến môi trường Railway</summary>

~~~dotenv
DATABASE_URL=${{Postgres.DATABASE_URL}}
APP_ORIGIN=https://ten-du-an.vercel.app
AWS_S3_BUCKET_NAME=${{files.BUCKET}}
AWS_ENDPOINT_URL=${{files.ENDPOINT}}
AWS_ACCESS_KEY_ID=${{files.ACCESS_KEY_ID}}
AWS_SECRET_ACCESS_KEY=${{files.SECRET_ACCESS_KEY}}
AWS_DEFAULT_REGION=${{files.REGION}}
AWS_S3_URL_STYLE=virtual
~~~

Thay `Postgres` và `files` bằng tên dịch vụ thực tế. Nếu bucket dùng kiểu đường dẫn, đặt `AWS_S3_URL_STYLE=path`. Thêm `GEMINI_API_KEY`, `GOOGLE_CLIENT_ID` và `GOOGLE_CLIENT_SECRET` trong Variables của dịch vụ backend khi bật các tính năng tương ứng.

</details>

## Kiểm thử

[GitHub Actions](https://github.com/MinhPhanAnh/task_management/actions/workflows/ci.yml) build frontend và chạy kiểm thử tích hợp với PostgreSQL/pgvector. Bộ kiểm thử dùng phản hồi Gemini mô phỏng nên có thể chạy khi chưa có khóa API.

| Bài kiểm thử | Phạm vi |
| --- | --- |
| [Smoke test](tests/smoke.py) | Đăng nhập, CSRF, tạo việc, tải tài liệu, phân quyền giữa hai tài khoản và dữ liệu sau khi khởi động lại. |
| [Tích hợp trợ lý và RAG](tests/rag_integration.py) | Làm rõ yêu cầu tiếng Việt, tạo nhiều lịch, lưu cả nhóm, truy xuất theo tài khoản và kiểm tra trích dẫn. |

<details>
<summary>Chạy bộ kiểm thử trên máy</summary>

Dùng một bộ volume kiểm thử riêng và chạy khi cổng `5173` đang rảnh. Smoke test dùng cấu hình mẫu và cần Python trên máy để gửi yêu cầu HTTP.

~~~sh
docker compose --env-file .env.example -p task_management_test up --build -d --wait
python tests/smoke.py create .smoke-state.json
docker compose --env-file .env.example -p task_management_test restart
docker compose --env-file .env.example -p task_management_test up -d --wait
python tests/smoke.py verify .smoke-state.json
docker compose --env-file .env.example -p task_management_test stop frontend backend
docker compose --env-file .env.example -p task_management_test run --rm --no-deps -T backend python - < tests/rag_integration.py
docker compose --env-file .env.example -p task_management_test stop
~~~

Trên PowerShell, thay dòng dùng `<` bằng lệnh sau. Nếu máy dùng lệnh `python3`, thay `python` ở hai dòng chạy smoke test.

~~~powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Get-Content -Raw -Encoding utf8 tests/rag_integration.py |
    docker compose --env-file .env.example -p task_management_test run --rm --no-deps -T backend python -
~~~

</details>

## Cấu hình nhạy cảm

Giữ khóa API, bí mật OAuth, mật khẩu cơ sở dữ liệu và thông tin truy cập bucket trong `.env` trên máy hoặc trong biến môi trường của backend khi triển khai. [.env.example](.env.example) chỉ chứa tên biến và mặc định cho môi trường local. Chỉ đưa tệp cấu hình mẫu vào Git. Với RAG, phần văn bản được trích từ tệp sẽ được gửi đến Gemini để lập chỉ mục.
