# Kế hoạch triển khai lại Nông Thịnh cho CV

**Mục tiêu** là để người xem CV mở [nongthinh.click](https://nongthinh.click) trên điện thoại hoặc máy tính, xem nội dung mẫu ngay và trải nghiệm tài khoản nông dân mà không cần email thật. Triển khai repo `nongthinh` trên `dev-env`, gồm Angular và 11 backend. Dữ liệu demo tạo mới hoàn toàn. Giữ nguyên hệ thống cũ, kể cả tài khoản, file và dữ liệu của repo `nongthinh-prod`.

> Cập nhật theo chỉ đạo chủ dự án ngày 20/12/2026: dùng realm **Nông thịnh** đã tồn tại, không tạo realm CV. Khi kiểm tra, realm có 0 user và chỉ có client mặc định. Giữ project/DB/volume demo tách riêng như kế hoạch. Realm được sao lưu trước khi đổi `frontendUrl` từ hostname cũ sang `https://auth.vexb.click`. Hướng dẫn thực thi nằm tại [deploy/dev/CV.md](../deploy/dev/CV.md).

## 1. Hiện trạng và quyết định triển khai

| Kiểm tra tại thời điểm lập kế hoạch | Hành động trước khi mở demo |
|---|---|
| DNS gốc do Tenten quản lý, chưa trả A/AAAA. Script dự kiến IP `56.10.57.92`. | Xác nhận IP công khai của dev-env còn đúng trước khi tạo A cho `@`. Giữ nguyên các subdomain. |
| Discovery của `https://auth.vexb.click/realms/Bearai` trả đúng issuer. Discovery của `nongthinh-dev` trả 404. | Dùng chung máy chủ Keycloak, tạo realm riêng sau khi kiểm tra danh sách realm bằng quyền quản trị. Không sửa realm Bearai, không restart Keycloak. |
| Máy có 4 vCPU, 15 GiB RAM, khoảng 11 GiB khả dụng, swap 4 GiB gần đầy, còn 13 GiB đĩa. | Đo lại bằng `free -h`, `vmstat 1 10`, `df -h /`, `docker system df`. Nếu swap liên tục hoặc không đủ chỗ cho build và bản quay lui, hoãn build tại máy, chuyển build sang máy khác hoặc tăng dung lượng. |
| Các cổng 8081, 8888, 9090 đang bận. Project Compose `nongthinh` thuộc repo khác. Cổng 4200 và 8026 đang trống. | Dùng project riêng `nongthinh-cv`. Chỉ publish web và Mailpit trên loopback. Kiểm tra lại cổng trước khi chạy. |
| Có 12 image `nongthinh-dev/*:local`, không thấy stack dev đang chạy. `.local-dev` thiếu state và Compose, origin cũ là HTTP theo IP. | Không suy ra dữ liệu cũ đã mất. Dùng thư mục trạng thái, image tag và volume mới, không ghi đè image cũ. |
| Bộ [deploy/dev](../deploy/dev/README.md) chưa được Git theo dõi. [Compose production](../deploy/compose.prod.yml) trống, pipeline cũ trỏ VPS khác. | Phát triển cấu hình demo từ bộ dev, đưa script và test đã rà soát vào Git trước khi phát hành. Không chạy Jenkins cũ hoặc chạy nguyên trạng `dev.py up` và `publish.py`. |

## 2. Kiến trúc đích

Các tên có hậu tố CV dưới đây là đề xuất cho lần triển khai mới. Kiểm tra trùng tên trước khi cấp phát. Nếu trùng, chọn tên mới đồng bộ thay vì nhận quyền sở hữu tài nguyên cũ.

| Thành phần | Cấu hình dự kiến |
|---|---|
| Nginx trên dev-env | Virtual host riêng cho `nongthinh.click`, HTTPS tới `127.0.0.1:4200` qua proxy HTTP nội bộ. Chuyển tiếp đúng Host và scheme, tắt buffering cho SSE. |
| Nginx trong frontend | Phục vụ Angular và deep link. Giữ nguyên `/api/v1/…` tới `api-gateway:8888`. Chỉ chuyển callback `/auth/login/oauth2/code/keycloak` tới `auth-service:9090` ngoài Gateway. Kiểm tra callback không trả index.html. |
| Backend | Gateway, Auth, Profile, Location, BO Portal, Notification, Brand, File, Agri Catalog, Post và Rice Disease Diagnosis ở mạng nội bộ. |
| Dữ liệu | Dùng PostgreSQL `bear-dev-postgres` hiện có với 10 database và 10 role mới có tiền tố `ntdev_cv_`. Kiểm tra số kết nối còn trống cho runtime và Flyway. Redis riêng trong mạng Compose để tránh trùng key. |
| Tệp, sự kiện và email | Volume riêng cho file, Kafka một broker và Mailpit. Mailpit UI chỉ ở `127.0.0.1:8026`. Dùng thư giả lập, không gửi SMTP thật. |
| Đăng nhập | Realm `nongthinh-dev-cv`, client confidential `nongthinh-cv-web`, issuer `https://auth.vexb.click/realms/nongthinh-dev-cv`. Tài khoản độc lập với BearAI. |

## 3. Trình tự thực hiện

### Bước 1 — Chốt bản phát hành và cách ly tài nguyên

- [ ] Ghi lại commit ứng dụng, phiên bản script, danh sách container, cổng, volume, DNS, cấu hình Nginx và tình trạng BearAI trước thay đổi. Sao lưu cấu hình sẽ sửa và xác minh có bản sao lưu PostgreSQL dùng được. Kiểm tra quyền Docker, Nginx, Certbot, DNS và quyền tạo realm. Không ghi bí mật vào Git hoặc nhật ký.
- [ ] Tách cấu hình CV trong [dev.py](../deploy/dev/dev.py) và [publish.py](../deploy/dev/publish.py). Tham số hóa tên project, image tag theo commit, thư mục state riêng ngoài Git, tên client, Redis, volume và virtual host. Dùng quyền 700 cho thư mục và 600 cho file bí mật. Giữ nguyên cấu hình dev hiện có.
- [ ] Kiểm tra không tồn tại DB, role, realm, client và volume cùng tên cho lần đầu. Từ lần sau chỉ dùng lại tài nguyên có dấu quản lý và state khớp. Không reset mật khẩu cũ, flush Redis, xóa volume hoặc dọn Docker toàn máy.
- [ ] Bổ sung test sinh cấu hình CV, kiểm tra không dùng nhầm hostname cũ, không mở cổng nội bộ, không ghi đè cấu hình dev và chạy lại không tạo trùng. Chạy `python3 -B -m unittest discover -s deploy/dev`, test frontend và backend liên quan. Build Docker hiện bỏ qua Maven test.

### Bước 2 — Chuẩn bị Keycloak và đăng nhập

- [ ] Xác nhận realm mới chưa có qua Admin Console. Tạo realm và client với Authorization Code, origin chính xác, redirect URI duy nhất như bảng dưới. Không dùng wildcard. Tách quyền khởi tạo realm khỏi tài khoản dịch vụ chạy thường xuyên.
- [ ] Đối chiếu `RoleConstant.java`, `AdminGroupConstant.java`, `PermissionConstant.java` trong Auth. Tạo role và mapper `nongthinh_id` tương ứng. Chỉ quản trị được phép sửa thuộc tính định danh. Kiểm tra Auth đọc được user, gán đúng role và tạo hồ sơ bằng các API thực sự cần.
- [ ] Script dev đang cấp `realm-admin`, bật password grant và tự tạo cả admin. Tách phần tạo tài khoản mẫu khỏi mỗi lần khởi động, dùng luồng đăng nhập trình duyệt để hoàn tất hồ sơ hoặc client khởi tạo tạm thời. Thu hồi quyền khởi tạo sau khi seed. Tắt password grant trên client web, kiểm tra đăng nhập lại sau restart.

| Biến | Giá trị |
|---|---|
| `KEYCLOAK_URL` | `https://auth.vexb.click` |
| `KEYCLOAK_REALM` | `nongthinh-dev-cv` |
| `KEYCLOAK_ISSUER_URI` | `https://auth.vexb.click/realms/nongthinh-dev-cv` trên các service xác thực JWT |
| `KEYCLOAK_CLIENT_ID` | `nongthinh-cv-web` |
| `KEYCLOAK_CLIENT_SECRET` | Sinh riêng, chỉ cấp cho Auth qua cấu hình bí mật |
| `OAUTH2_REDIRECT_URI` | `https://nongthinh.click/auth/login/oauth2/code/keycloak` |
| `APP_FRONTEND_BASE_URL`, `CORS_ALLOWED_ORIGINS` | `https://nongthinh.click` |
| `COOKIE_SECURE` | `true`, kiểm tra thêm HttpOnly và SameSite=Lax |
| `FILE_PUBLIC_BASE_URL` | `https://nongthinh.click/api/v1/files/public` |

### Bước 3 — Dựng bản demo nội bộ

- [ ] Tạo DB và role mới, kiểm tra quyền kết nối. Chạy Redis, Kafka và Mailpit trước, sau đó khởi động tuần tự backend theo [script dev](../deploy/dev/dev.py), Gateway và frontend. Kiểm tra migration, log, bộ nhớ, kết nối và restart sau từng nhóm. Giữ giới hạn log và tính thêm RAM cho Redis.
- [ ] Tạo dữ liệu giả lập có thể nạp lại mà không trùng. Đề xuất hai nông dân, một thương hiệu, 5–10 bài có ảnh, bình luận và chủ đề cây trồng. Kiểm tra dữ liệu tỉnh/xã. Chỉ dùng hình ảnh có quyền sử dụng.
- [ ] Chuẩn bị hành trình khoảng một phút từ liên kết CV đến xem bài, mở hồ sơ và thử tương tác. Nếu chia sẻ tài khoản, chỉ cấp quyền nông dân giới hạn, ngăn đổi thông tin đăng nhập dùng chung, giới hạn ghi và upload, giữ kín tài khoản quản trị. Nếu chưa bảo đảm được các giới hạn này, mở chế độ xem công khai và dùng tài khoản riêng để trình diễn khi phỏng vấn.
- [ ] Kiểm tra model ONNX, mapping bệnh và kết quả dự đoán bằng ảnh mẫu. Nếu thiếu model, ẩn lối vào tính năng chưa sẵn sàng và không giới thiệu tính năng này trong CV. Không yêu cầu khách truy cập Mailpit để dùng thử.

### Bước 4 — DNS, HTTPS và mở truy cập

- [ ] Kiểm tra nội bộ theo bảng nghiệm thu. Chuẩn bị virtual host chỉ phục vụ ACME challenge và trang bảo trì trước khi trỏ DNS. Sửa luồng publish hiện tại vì nó proxy HTTP trước khi cấp chứng chỉ và gọi lại `dev.py up`.
- [ ] Tại Tenten, tạo A cho `@` về `56.10.57.92` nếu đã xác nhận đúng IP, TTL đề xuất 300 giây. Kiểm tra `dig +short A nongthinh.click` và `dig +short AAAA nongthinh.click`. Chỉ dùng AAAA khi IPv6 hoạt động. Không thay NS hoặc bản ghi storage, upload, auth.
- [ ] Cấp chứng chỉ Certbot cho riêng tên miền gốc. Kiểm tra `nginx -t` trước khi reload, chuyển HTTP sang HTTPS, thử gia hạn đúng chứng chỉ và kiểm tra hook reload. Chỉ mở proxy ứng dụng sau khi có TLS. Không bật truy cập tạm qua IP.
- [ ] Kiểm thử từ mạng bên ngoài, trình duyệt ẩn danh và điện thoại. Chỉ đưa liên kết vào CV sau khi các kiểm tra bắt buộc đạt.

## 4. Điều kiện nghiệm thu

| Phép thử | Kết quả cần đạt |
|---|---|
| Trang chủ, tải lại đường dẫn sâu, `/healthz` | HTTP 200, giao diện và ảnh mẫu hiển thị, không lỗi HTTPS |
| `/api/v1/posts/post-topics` | 200 và có chủ đề mẫu |
| `/api/v1/auth/oauth2/authorization/keycloak` | 302 tới đúng realm CV, redirect URI đúng tuyệt đối |
| Đăng nhập, refresh trang, làm mới phiên, đăng xuất | Callback trở về trang chủ, hồ sơ đúng người, không lặp redirect. Sau logout không còn quyền truy cập hồ sơ |
| `/api/v1/profile/farmer-profiles/me` | 401 khi chưa đăng nhập, 200 với nông dân đã có hồ sơ. Token BearAI bị từ chối |
| Nghiệp vụ | Xem bài, ảnh và bình luận, thử upload với tài khoản kiểm thử, xác minh sự kiện Kafka, thông báo SSE và email thử trong Mailpit |
| Phân quyền | Khách và tài khoản demo không truy cập được quản trị. Không lộ Mailpit, Redis, Kafka, DB hay cổng backend qua cấu hình mới |
| Ổn định | Theo dõi tối thiểu 30 phút sau mở, không OOM hoặc restart bất thường, không phát sinh lỗi 5xx kéo dài. BearAI đăng nhập bình thường, các virtual host cũ giữ nguyên |

## 5. Quay lui và duy trì

Nếu đăng nhập lặp, có nguy cơ lộ dữ liệu, lỗi liên tục hoặc ảnh hưởng BearAI, chuyển riêng virtual host Nông Thịnh về trang bảo trì ngay. Kiểm tra cấu hình và reload Nginx. Dừng đúng project `nongthinh-cv` nếu cần giải phóng tài nguyên. Giữ toàn bộ volume và log phục vụ kiểm tra.

Lần đầu chưa có bản demo tốt để quay lại, nên khôi phục virtual host và DNS theo bản ghi trước thay đổi nếu hủy phát hành. Chỉ vô hiệu hóa client CV khi cần. Không khôi phục toàn bộ máy chủ Keycloak hay PostgreSQL dùng chung. Với lần nâng cấp sau, lưu image tag, cấu hình và bản sao dữ liệu CV trước migration. Chỉ đổi về image cũ nếu schema tương thích, nếu không thì phục hồi riêng DB và file CV vào vùng tách biệt rồi kiểm tra lại.

Sau khi nghiệm thu, theo dõi HTTPS, dung lượng đĩa, lỗi đăng nhập và sức khỏe container. Kiểm tra liên kết trước khi gửi CV. Làm mới nội dung mẫu theo nhu cầu trong đúng phạm vi dữ liệu demo.
