# Bộ bài khởi tạo Nông Thịnh (chỉ chuẩn bị, chưa gửi)

## Đầu ra
- `posts.seed.json`: manifest 4 bài; chỉ trường `request` là body gửi API. Tuyệt đối không gửi cả manifest.
- `POSTS_PREVIEW.md`: bản đọc để duyệt, không phải payload HTML/Markdown.
- `validate_seed.py`: 8 kiểm thử tĩnh, không có client HTTP hoặc khả năng ghi dữ liệu mạng.
- Chưa đăng nhập, tạo tác giả, tạo chủ đề, tạo bài hay xuất bản bất cứ nội dung nào.
- Dựa trên checkout original `b878e67bc6ba14f3f9e438cd47ed190b976a3145`, cần đối chiếu với checkout thực tế dev-env `deb3d96ee7cb` trước khi nhập.

## Contract được đọc
- `presentation/dto/request/CreatePostRequest.java`: 7 trường. `content` plain text, không có title; tối đa 2.000 UTF-16 code units theo Java String. Bốn bài có độ dài 1.376 / 1.366 / 1.434 / 1.432.
- `presentation/controller/PostController.java`: tạo POST tại service root, qua gateway `/api/v1/posts`; yêu cầu ROLE_FARMER hoặc ROLE_BRAND, ROLE_ADMIN một mình không đủ. Không có trường author trong body.
- `application/port/in/post/impl/CreatePostUseCaseImpl.java`: tác giả lấy từ CurrentUserProvider; tạo được DRAFT hoặc PUBLISHED; history được ghi trong transaction.
- `application/service/PostUseCaseSupport.java`: nullable topicId, postTypeId; `cropTypeIds: []` hợp lệ; phải xác nhận visibility PUBLIC được bật trên môi trường thật và contentLength cấu hình >= 1434.
- PostStatus: DRAFT/PUBLISHED/HIDDEN. PostVisibility: PUBLIC/PRIVATE/FOLLOWERS.
- UI `post-card.html` nội suy `{{ post.content }}`, CSS `white-space: pre-line`. Không có rich text render ở vị trí này; vì vậy dùng dòng tiêu đề, xuống dòng và bullet Unicode, không Markdown/HTML.
- Topic hiện không bắt buộc. Root kiểm tra read-only live ghi nhận 0 topic/0 bài: để `topicId:null`, không tạo topic chỉ để seed chạy. Admin topic riêng cần authority `content:moderate`, không suy diễn quyền này từ ROLE_ADMIN.

Hashes cần đối chiếu (SHA256):
```
2d77b0545f96d9b1d6034608eb1dd8e8a45f082b864a2b56709649d1661e4b0e  CreatePostRequest.java
75da80c4cec78d49b7f06ce7a083a4a5acd75e91c4021f0e5036e7ef84c37cdc  CreatePostUseCaseImpl.java
628d11bdb942b9114e488aa15b3e7706cf85f3b9b43de9e094ea2fc2b9de7dff  PostUseCaseSupport.java
```

- V1 ban đầu để post_type_id NOT NULL; migration V4__make_post_type_optional.sql mới bỏ ràng buộc. Trước khi dùng postTypeId:null, xác minh V4 đã áp dụng trên DB thực tế; không tự sửa DB để seed chạy.
- Route gateway post-service dùng Path=${app.api-prefix}/posts/** + StripPrefix=2; app.api-prefix mặc định /api/v1, servlet context của service mặc định /posts. Theo contract nguồn, đường qua gateway là /api/v1/posts.

## Tiền điều kiện không được tự bịa
1. Đúng site/origin, schema và route deployment hiện tại.
2. Phiên đăng nhập hợp lệ của tác giả được người dùng cho phép, hồ sơ thật hoàn chỉnh, đúng ROLE_FARMER hoặc ROLE_BRAND. Không giả mạo UUID tác giả, không tạo thông tin cá nhân mẫu để vượt bước hồ sơ, không thêm role chỉ nhằm đi vòng chặn.
3. Không dùng API nội bộ hoặc ghi DB trực tiếp thay cho luồng tạo bài hiện có. Không cần ảnh hoặc ID crop giả; bốn bài text-only đã tự đầy đủ.
4. Tạo DRAFT trước. Sau khi root xác nhận bản lưu, quyền tác giả và chính sách xuất bản, mới dùng API publish hiện có; đổi sang PUBLISHED không thuộc lệnh kiểm thử/validator này.
5. Không quảng cáo sản phẩm có thật, không bịa nhà cung cấp, giá, tồn kho, tác giả hay địa chỉ. Các bài ghi rõ là nội dung mẫu, không phải tin giao dịch thật.

## Chống trùng, giới hạn được nói đúng
API được đọc không có idempotency key hay unique seedKey. UUID do server sinh. Vì thế không thể bảo đảm exactly-once ở server bằng cách thêm một header tùy ý. `seedKey` và checksum chỉ là sổ đối soát bên client.

Quy trình root có thể thực hiện sau khi đủ quyền:
- Một tiến trình duy nhất, giữ lock riêng; journal riêng scope origin + subject đã xác minh + seedKey. Không lưu access token/cookie trong journal.
- Trước mọi POST, đọc `/api/v1/posts/me` với phiên đúng tác giả, đủ pagination (mọi status có liên quan, không chỉ feed PUBLIC). Chỉ giữ ID, content hash, status trong báo cáo, không phát tán nội dung bài khác. Nếu không đọc đủ trang hay schema không khớp, dừng, không đoán là rỗng.
- So khớp nội dung trim với `contentSha256`: một bản khớp thì xác minh ID+owner+trạng thái và bỏ qua tạo; hơn một bản thì dừng và báo trùng, không xóa tự động. Nếu journal đã có ID nhưng GET bị 404/khác nội dung, dừng, không tự tái tạo.
- Ghi trạng thái pending trước lần POST đầu, ghi ngay ID từ response thành acknowledged, sau đó GET xác nhận content/status. Khi timeout/mất ACK: không tự retry POST. Đọc lại đủ các bài của cùng tác giả; chỉ một match thì ghi nhận ID; không rõ thì giữ pending và dừng để đối soát. Cách này ưu tiên không tạo trùng hơn là tiếp tục mù.
- Hai tiến trình/nguồn ghi độc lập vẫn có race; đây không phải bảo đảm idempotency ở backend. Muốn backend exactly-once cần tính năng idempotency riêng, ngoài phạm vi bộ nội dung.
- Tuyệt đối không upsert/ghi đè bài có sẵn dựa trên tiêu đề giống nhau.

## Kiểm tra sau lưu
- Lấy bài bằng ID trả về, kiểm content đúng UTF-8, dấu tiếng Việt và ngắt dòng; không thấy HTML/Markdown thô.
- DRAFT không xuất hiện trên feed public. Nếu được xuất bản, xác minh từng bài đúng một lần trên giao diện người dùng và tên tác giả chính xác; không tính validator tĩnh là kiểm chứng live.
- Nội dung mẫu có nhãn rõ, không lẫn với tin mua bán thật. Không có ảnh ngoài/ảnh riêng tư phải xin phép.
- Không viết script rollback; không xóa bài đang tồn tại.
