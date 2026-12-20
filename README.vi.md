# Nông Thịnh

[English](README.md) | **Tiếng Việt**

Nông Thịnh là nền tảng nông nghiệp kết nối nông dân và các thương hiệu nông nghiệp, tích hợp chẩn đoán bệnh lúa qua hình ảnh, cộng đồng chia sẻ kinh nghiệm, danh mục kiến thức và sản phẩm, cùng các công cụ quản trị.

Repository được tổ chức theo mô hình monorepo, gồm ứng dụng web Angular và 11 dịch vụ backend Java được build độc lập.

## Tính năng

- **Chẩn đoán bệnh lúa:** gửi ảnh để phân tích bằng mô hình ONNX, xem lịch sử chẩn đoán và quản lý phiên bản mô hình qua giao diện quản trị.
- **Cộng đồng nông nghiệp:** đăng bài, bình luận, bày tỏ cảm xúc, lưu bài, chia sẻ và báo cáo nội dung.
- **Danh mục nông nghiệp:** quản lý loại cây trồng, bệnh, phương pháp xử lý, danh mục sản phẩm và sản phẩm.
- **Hoạt động thương hiệu:** đăng ký thương hiệu, xét duyệt hồ sơ và quản lý sản phẩm của thương hiệu.
- **Tài khoản và phân quyền:** đăng nhập qua Keycloak, hoàn tất đăng ký, quản lý hồ sơ nông dân và thương hiệu, vai trò và quyền truy cập.
- **Quản trị:** kiểm duyệt nội dung, người dùng, tham số hệ thống, chính sách tải tệp, mẫu email, thông báo và bảng giám sát tùy chọn.

## Công nghệ

| Thành phần | Công nghệ |
| --- | --- |
| Web | Angular 21, TypeScript, NG-ZORRO, Tailwind CSS 4, RxJS |
| Backend | Java 21, Spring Boot, Spring Cloud Gateway, OpenFeign |
| Dữ liệu | PostgreSQL, Spring Data JPA, Flyway, Redis |
| Định danh | Keycloak, OAuth 2.0 / OpenID Connect, Spring Security |
| Sự kiện và thông báo | Kafka, email, Server-Sent Events (SSE) |
| Chẩn đoán | ONNX Runtime |
| Quy trình duyệt thương hiệu | Camunda 7 |
| Triển khai | Docker, Docker Compose, Nginx, Jenkins |

Phiên bản thư viện được khai báo trong `pom.xml` của từng dịch vụ và [`package.json`](apps/web/nongthinh/package.json) của frontend. Container frontend dùng Nginx để phục vụ bản build trình duyệt của Angular.

## Kiến trúc

Trình duyệt gọi API Gateway qua tiền tố `/api/v1/`. Gateway chuyển tiếp yêu cầu đến từng dịch vụ nghiệp vụ. Các dịch vụ lưu dữ liệu trong PostgreSQL và tích hợp Keycloak, Redis, Kafka cùng kho tệp theo nhu cầu.

| Dịch vụ | Trách nhiệm |
| --- | --- |
| `api-gateway` | Định tuyến API công khai |
| `auth-service` | Xác thực, đăng ký, phiên đăng nhập và tích hợp định danh |
| `profile-service` | Hồ sơ người dùng và nông dân |
| `location-service` | Dữ liệu đơn vị hành chính |
| `bo-portal-service` | Cấu hình hệ thống, chính sách tải tệp và giám sát quản trị |
| `notification-service` | Mẫu email, lịch sử gửi thư và thông báo thời gian thực |
| `brand-service` | Đăng ký thương hiệu và quy trình xét duyệt |
| `file-service` | Tải lên, lưu trữ và truy xuất tệp |
| `agri-catalog-service` | Cây trồng, bệnh, phương pháp xử lý, sản phẩm và metadata mô hình |
| `post-service` | Bài viết cộng đồng, tương tác, báo cáo và kiểm duyệt |
| `rice-disease-diagnosis-service` | Suy luận ONNX và lịch sử chẩn đoán |

```text
apps/web/nongthinh/   Ứng dụng Angular
services/            Các dịch vụ Maven được build độc lập
ci/                  Pipeline Jenkins và công cụ phát hành
deploy/dev/          Công cụ chạy dev và triển khai CV riêng biệt
deploy/batch/        Triển khai backend theo đợt
deploy/frontend/     Triển khai frontend và cấu hình Nginx
docs/                Hướng dẫn API, vận hành và dữ liệu demo
```

## Phát triển

### Yêu cầu

- Node.js 24 và npm để phát triển frontend, đồng nhất với Docker build của frontend.
- JDK 21 để phát triển backend; mỗi dịch vụ đã có Maven wrapper.
- Linux, Python 3.10+, Docker Engine có BuildKit và Docker Compose để dùng bộ công cụ chạy dev.
- PostgreSQL, Redis và một hệ thống Keycloak có thể kết nối để chạy đầy đủ ứng dụng.

### Chạy môi trường dev đầy đủ

Bộ công cụ dev được thiết kế cho hạ tầng dùng chung đã có sẵn. Mặc định, công cụ yêu cầu hai container Docker tên `bear-dev-postgres`, `bear-dev-redis` và địa chỉ Keycloak được cấu hình trong script. PostgreSQL và Redis phải cho phép container ứng dụng kết nối qua Docker host gateway. Khi dùng máy khác, cần chuẩn bị các thành phần này và đọc [hướng dẫn dev](deploy/dev/README.md) trước khi chạy.

Từ thư mục gốc repository:

```bash
python3 deploy/dev/dev.py up
python3 deploy/dev/dev.py status
python3 deploy/dev/dev.py check
```

Lần thiết lập đầu tiên, công cụ yêu cầu thông tin quản trị Keycloak, tạo realm và database dev, sinh secret, build rồi khởi động các container ứng dụng. Cấu hình ghi đè đặt trong `.local-dev/settings.json`; thông tin đăng nhập được sinh và các tệp runtime nằm trong `.local-dev/`, đã được Git bỏ qua.

| Tài nguyên | Địa chỉ hoặc vị trí mặc định |
| --- | --- |
| Ứng dụng web | <http://localhost:4200> |
| Hộp thư Mailpit | <http://localhost:8026> |
| Tài khoản dev | `.local-dev/test-users.json` |

Sau khi sửa mã nguồn, chạy lại `up` để build các dịch vụ bị ảnh hưởng. Dùng `python3 deploy/dev/dev.py logs auth-service` để xem log và `python3 deploy/dev/dev.py stop` để dừng ứng dụng, giữ lại dữ liệu.

### Chạy frontend để phát triển

Khi môi trường backend đã sẵn sàng:

```bash
cd apps/web/nongthinh
npm ci
npm start
```

Angular dev server dùng cổng `4200`, chuyển tiếp `/api` đến `http://localhost:8888` qua [`proxy.conf.json`](apps/web/nongthinh/proxy.conf.json). Dừng container frontend trước nếu container đang chiếm cổng `4200`. Luồng đăng nhập yêu cầu origin frontend và OAuth callback khớp cấu hình backend và Keycloak.

### Build và kiểm thử

Frontend, từ `apps/web/nongthinh`:

```bash
npm run build
npm test -- --watch=false
```

Ví dụ backend, bắt đầu từ thư mục gốc repository:

```bash
cd services/agri-catalog-service
bash mvnw test
bash mvnw package
```

Mỗi backend là một dự án Maven riêng; thực hiện các lệnh tương ứng trong những dịch vụ có thay đổi. Một số bài kiểm thử tích hợp cần thêm hạ tầng hoặc cấu hình.

Kiểm thử công cụ triển khai, từ thư mục gốc repository:

```bash
python3 -B -m unittest discover -s deploy/dev -p 'test_*.py'
python3 -B -m unittest discover -s ci -p 'test_*.py'
```

Quá trình build Docker mặc định bỏ qua kiểm thử ứng dụng. Chạy kiểm thử phù hợp riêng hoặc bật `RUN_TESTS` trong pipeline triển khai backend.

## Triển khai và chuẩn bị dữ liệu

- [Môi trường dev](deploy/dev/README.md): yêu cầu hạ tầng, cấu hình và các lệnh vận hành.
- [Triển khai CV riêng biệt](deploy/dev/CV.md): profile `cv`, sao lưu, thiết lập Keycloak và quy trình bảo trì/kích hoạt HTTPS.
- [Triển khai backend](deploy/batch/README.md): build theo đợt bằng Jenkins, secret, lựa chọn bản phát hành và kiểm tra khởi động.
- [Triển khai frontend](deploy/frontend/README.md): image Nginx, pipeline Jenkins, reverse proxy và TLS.
- [Giám sát quản trị](docs/operations/admin-observability.md): cấu hình tích hợp Prometheus/Tempo tùy chọn.

Chẩn đoán bệnh lúa cần artifact ONNX và ánh xạ nhãn được đăng ký, kích hoạt qua luồng quản trị. Khởi động container không tự nạp hoặc kích hoạt mô hình. Dữ liệu demo được mô tả trong [`docs/demo-seed/`](docs/demo-seed/); dữ liệu danh mục mẫu được tách khỏi dữ liệu sản phẩm thực tế.

## Đóng góp

Đặt thay đổi trong frontend hoặc dịch vụ liên quan, chạy các bước kiểm tra phù hợp và tuân theo [quy ước commit](docs/commit-message-convention) của repository. Giữ secret và tệp runtime cục bộ ngoài commit. Xem [hướng dẫn phát triển endpoint](docs/endpoint/agri-catalog-service/endpoint-development-guide.md) khi bổ sung API.
