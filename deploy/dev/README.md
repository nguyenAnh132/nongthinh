# Nông Thịnh dev tự động

Dùng PostgreSQL `bear-dev-postgres`, Redis `bear-dev-redis` đang chạy trên máy,
và Keycloak hiện tại tại `https://auth.vexa.ap.vn`. Tạo riêng realm `nongthinh-dev`,
10 database/user `ntdev_*`, Kafka KRaft một broker, hộp thư Mailpit và toàn bộ ứng dụng.
Không tạo lại hoặc khởi động lại instance dùng chung.

Yêu cầu: Linux, Python 3.10+, Docker Engine/BuildKit, Docker Compose hỗ trợ JSON,
quyền Docker và quyền quản trị realm master Keycloak cho lần đầu.
PostgreSQL/Redis cần publish cổng 5432/6379 cho Docker host gateway như máy hiện tại.

Từ thư mục repository:

```bash
python3 deploy/dev/dev.py up
```

Lần đầu nhập mật khẩu admin Keycloak; cũng có thể truyền qua biến môi trường
`KC_ADMIN_USERNAME` và `KC_ADMIN_PASSWORD`. Mật khẩu admin không được lưu.
Lệnh tự xác thực hạ tầng, chuẩn bị database/realm, sinh secret, build từng image thiếu hoặc có source thay đổi,
khởi động lần lượt các service và kiểm tra log khởi động/restart/OOM.
Build Dockerfile hiện tại bỏ qua Maven test; không coi build thành công là đã chạy test ứng dụng.

- Web: `http://localhost:4200`.
- Hộp thư test: `http://localhost:8026` (email chỉ vào Mailpit).
- Bốn tài khoản: xem `.local-dev/test-users.json`, gồm admin, hai nông dân, một thương hiệu.
  Bộ lệnh tự hoàn tất hồ sơ qua API ứng dụng và xác nhận `/me` cho từng tài khoản.
  Client của realm dev bật password grant để thực hiện bước này; web vẫn đăng nhập bằng OAuth.
- Mọi secret, Compose runtime và build log nằm trong `.local-dev/`, Git bỏ qua,
  file quyền `600`. Giữ thư mục này để dùng lại mật khẩu và key đã tạo.
- Database được tạo mới với owner riêng; tên trùng nhưng không có dấu quản lý của bộ dev
  sẽ bị từ chối. Không reset mật khẩu role hiện có, không xóa dữ liệu.
- Redis dùng logical database `15`; không flush Redis hoặc thay ACL/config BearAI.
  Bộ lệnh thử đọc cấu hình Redis và dev profile API Gateway BearAI để lấy mật khẩu hiện có.
  Nếu đường dẫn khác, dùng `NTDEV_REDIS_PASSWORD` hoặc cấu hình `redis_dev_profile`.

Trên máy dev hiện tại, mở tạm `http://56.10.57.92` qua Nginx trên cổng HTTP 80 đã có.
Cổng ứng dụng 4200 chỉ bind loopback; không cần mở thêm firewall AWS.
Lệnh thiết lập truy cập tạm: `python3 deploy/dev/publish.py --ip`.
Sau khi DNS sẵn sàng, lệnh `publish.py` bên dưới sẽ chuyển về HTTPS và bỏ truy cập ứng dụng bằng IP.

Các lệnh thường dùng:

```bash
python3 deploy/dev/dev.py status
python3 deploy/dev/dev.py check
python3 deploy/dev/dev.py logs auth-service
python3 deploy/dev/dev.py build auth-service
python3 deploy/dev/dev.py up
python3 deploy/dev/dev.py stop
python3 -m unittest discover -s deploy/dev -p 'test_*.py'
```

Sau khi sửa source, chạy lại `up`; chỉ service có đầu vào build thay đổi được build lại.
`build <service>` dùng khi muốn chủ động ép build riêng service đó.
`stop` chỉ dừng container Nông Thịnh, giữ database và volume. Bộ lệnh không có lệnh xóa dữ liệu.

Cấu hình riêng trong `.local-dev/settings.json`, ví dụ khi cần cho bốn người truy cập
bằng hostname đã trỏ về máy dev (hoặc đặt reverse proxy riêng phía trước cổng 4200):

```json
{
  "origin": "http://dev-hostname:4200",
  "bind": "0.0.0.0",
  "memory": {"rice-disease-diagnosis-service": 1024}
}
```

Đổi origin cần chạy lại `prepare` để đồng bộ OAuth redirect URI;
client dev đã được cấp quyền quản trị trong realm dev nên không cần nhập lại admin master.
Nếu dùng HTTPS qua reverse proxy, giữ forwarded scheme/host đúng cho OAuth và cookie.
Mặc định cổng web và hộp thư chỉ bind loopback; có thể dùng SSH forwarding.

Domain đã chọn: `nongthinh.click`. Trỏ bản ghi DNS `A`, Host `@`, về `56.10.57.92`, rồi chạy:

```bash
python3 deploy/dev/publish.py
```

Lệnh cài virtual host Nginx riêng (cần `sudo -n`), kiểm tra DNS, dùng Certbot cấp/gia hạn
chứng chỉ, bật HTTPS và đồng bộ origin/OAuth của dev. Khi DNS chưa trỏ đúng, lệnh chỉ
chuẩn bị virtual host HTTP và báo `DNS_PENDING`; local dev vẫn dùng địa chỉ cũ.
Khi HTTPS hoạt động, lệnh giữ cổng ứng dụng bind `127.0.0.1` và bỏ virtual host
truy cập bằng IP. Cổng HTTP 80 dùng chung vẫn phục vụ domain/challenge và các ứng dụng khác.
Không sửa virtual host hoặc chứng chỉ của BearAI/storage/upload.

RAM khởi điểm: khoảng 4,25 GiB tổng giới hạn container, chưa tính PostgreSQL,
Redis, Keycloak đang có và hệ điều hành. Mỗi backend tối đa một kết nối DB,
minimum idle 0, để chia sẻ PostgreSQL có trần 64 kết nối với BearAI.
Flyway dùng kết nối migration riêng, đóng sau khi khởi động, để tránh chờ khóa
PostgreSQL khi pool ứng dụng chỉ có một kết nối.
Các mức RAM thấp cần kiểm chứng với luồng test thật, đặc biệt Brand và ONNX.
Model ONNX và dữ liệu nghiệp vụ chưa được seed tự động; cần đăng ký/kích hoạt model
qua API quản trị trước khi kiểm thử chẩn đoán. Startup không thay thế readiness của model.

Tham khảo cấu hình hạ tầng:
[Kafka single-node](https://github.com/apache/kafka/blob/3.9.1/docker/examples/docker-compose-files/single-node/plaintext/docker-compose.yml),
[Keycloak Admin REST API](https://www.keycloak.org/docs-api/latest/rest-api/index.html).
