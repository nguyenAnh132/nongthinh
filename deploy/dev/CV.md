# Nông Thịnh trên nongthinh.click

Profile `cv` dùng realm **Nông thịnh** đã có theo yêu cầu chủ dự án,
không tạo realm CV. Realm này được kiểm tra có 0 user, chỉ có client mặc định
trước triển khai. Tài nguyên ứng dụng vẫn tách khỏi repo `nongthinh-prod`.

State và bí mật: `~/.local/state/nongthinh-cv` (700), file JSON 600;
có thể chỉ định đường dẫn tuyệt đối ngoài repo bằng `NT_CV_STATE_DIR`.
Project `nongthinh-cv`, DB/role `ntdev_cv_*`, Redis/volume riêng,
image `nongthinh-cv/<service>:<commit>-<source digest>`.
Không sửa hoặc sử dụng state `.local-dev`.

```bash
python3 -B -m unittest discover -s deploy/dev
python3 deploy/dev/dev.py --profile cv preflight
python3 deploy/dev/dev.py --profile cv backup
python3 deploy/dev/dev.py --profile cv verify-backup
python3 deploy/dev/dev.py --profile cv render
python3 deploy/dev/dev.py --profile cv databases
python3 deploy/dev/dev.py --profile cv keycloak
python3 deploy/dev/dev.py --profile cv infra
python3 deploy/dev/dev.py --profile cv build
python3 deploy/dev/dev.py --profile cv up
python3 deploy/dev/dev.py --profile cv check
```

Lệnh `keycloak` nhận access token quản trị khởi tạo qua file 600
`NT_CV_ADMIN_TOKEN_FILE`, mặc định `<state>/bootstrap-token`.
Không lưu mật khẩu admin. Xóa token khởi tạo sau khi cấu hình.
Client `nongthinh-cv-web` chỉ bật Authorization Code và service account,
không bật password grant. Service account có `manage-users`, `view-realm`
trong riêng realm Nông Thịnh vì Auth đọc/ghi định danh, tạo user và gán role.
Không cấp `realm-admin` hoặc quyền sửa client/realm cho ứng dụng.
Thuộc tính `nongthinh_id` chỉ admin được sửa. Không tự tạo admin hay tài khoản
mẫu mỗi lần `up`; onboarding dùng đăng nhập trình duyệt.

Realm hiện có quảng bá hostname cũ `auth.vexa.ap.vn`. Lệnh khởi tạo sao lưu
realm/profile và chỉ cập nhật `frontendUrl` sang `https://auth.vexb.click`
nếu realm vẫn chưa có user. Issuer phải khớp discovery sau cập nhật.

```bash
python3 deploy/dev/publish.py --profile cv maintenance
python3 deploy/dev/publish.py --profile cv certificate
# Chỉ sau kiểm thử nội bộ và chuẩn bị dữ liệu demo:
python3 deploy/dev/publish.py --profile cv activate
```

HTTP chỉ có ACME và bảo trì. HTTPS ban đầu cũng là bảo trì;
`activate` kiểm thử nội bộ rồi mới chuyển proxy. Publish không gọi `up`.
Virtual host và renewal hook có tên riêng `nongthinh-cv`.
Quay lui bằng lệnh `maintenance`, sau đó `dev.py --profile cv stop` nếu cần;
giữ DB, file, volume và log.

Nếu máy có nhiều tài khoản ACME, truyền `certificate --account <account-id>`
để dùng tài khoản Certbot hiện hữu, không tạo tài khoản mới.

Backup PostgreSQL dạng custom archive, kiểm tra TOC bằng `pg_restore --list`;
`verify-backup` phục hồi lần lượt từng archive vào database ngẫu nhiên mới
rồi xóa đúng database tạm đó. Chưa seed bài viết, ảnh,
profile demo hoặc model ONNX bằng profile này. Không chia sẻ tài khoản trước
khi kiểm thử giới hạn quyền theo kế hoạch.
