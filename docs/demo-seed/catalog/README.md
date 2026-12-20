# Nông Thịnh: bộ dữ liệu danh mục mẫu (chưa nhập lên hệ thống)

## Kết quả
- 2 ý tưởng thương hiệu hư cấu: **Mầm Lúa — thương hiệu mẫu**, **Nhịp Đồng — thương hiệu mẫu**.
- 2 danh mục mẫu: dụng cụ nông nghiệp; ghi chép và phân loại.
- 6 sản phẩm nháp ban đầu: khay phân loại hạt, bay trồng cây, hộp đựng mẫu, sổ nhật ký đồng ruộng, thẻ đánh dấu luống, bảng kê mẫu ngoài đồng.
- Mỗi sản phẩm ghi rõ “DỮ LIỆU MẪU”, không phải hàng đang bán. Không giá, tồn kho, link mua, hãng sản xuất, xuất xứ, đăng ký hoặc công dụng phòng/trị bệnh được bịa ra. Không gán ảnh/ảnh người khác.
- Chỉ là dữ liệu offline. **0 bản ghi đã tạo, 0 sản phẩm đã phát hành.** File JSON bao gói không phải body gửi thẳng vào API.

## Căn cứ source
Đã đọc bản gốc Nông Thịnh, revision `b878e67bc6ba14f3f9e438cd47ed190b976a3145` tại checkout Cloud. Phải so sánh các hợp đồng dưới đây với bản `deb3d96ee7cb` đang deploy trước khi dùng.

1. `services/agri-catalog-service/.../presentation/dto/request/ProductCreationRequest.java`: bắt buộc UUID `brandId`, `categoryId`, name và slug. Body không nhận publicationStatus.
2. `.../presentation/controller/ProductController.java`: tạo product chỉ `ROLE_BRAND`; list/get có `ROLE_ADMIN` hoặc `ROLE_BRAND`. Đường dẫn service `products`.
3. `.../application/port/in/product/impl/CreateProductUseCaseImpl.java`: category phải có; kiểm trùng `(brandId, slug)`; luôn tạo `DRAFT`, ghi history.
4. `.../application/port/in/product/impl/ProductUseCaseSupport.java`: với brand, `brandId` bằng userId hiện tại, **không phải UUID của hàng brand profile**.
5. `.../presentation/controller/ProductCategoryController.java`: tạo/list category dùng `ROLE_ADMIN`; `ProductCategoryCreationRequest` hỗ trợ name, slug, parentId, description, displayOrder. Slug unique, parent phải có nếu được cấp.
6. `services/profile-service/.../presentation/controller/BrandProfileController.java` và `.../dto/request/me/MyBrandProfileCreationRequest.java`: POST `brand-profiles/me` dùng `ROLE_BRAND`/`ROLE_BRAND_PENDING`; bắt buộc phone 10 số, đại diện, phone đại diện, email. Không dùng placeholder/định danh người khác để đi qua.
7. `.../application/port/in/brand/impl/BrandProfileCreationUseCaseImpl.java`: chỉ một profile/userId, phát event brand-created; tiến trình phê duyệt không được lược bỏ. Ý tưởng brand trong JSON **không phải request brand hợp lệ**.

Tình trạng do root đọc ở dev-env: **0 category, 0 product**. Đây là counts theo báo cáo root, không phải tự đọc DB tại nhánh này. Đọc public category API từ Cloud trả HTTP 200 và `[]`; public product page timeout, không coi timeout là “dữ liệu trống”.

## Quy trình nhập được hỗ trợ, không dùng SQL seed/bypass
1. Đối chiếu source/hợp đồng deploy và authenticated session hợp lệ. Không tự thêm ROLE_BRAND vào tài khoản admin để vượt rào; không tạo liên hệ/giấy tờ hư cấu.
2. Lấy danh sách category đầy đủ bằng đường admin; với từng slug mẫu, nếu chưa có mới tạo bằng request category. Nếu có và mọi trường khớp: bỏ qua. Nếu khác, dừng mục đó để xem xét; không sửa đè.
3. Chỉ tạo brand khi có danh tính/đầu mối hợp lệ do người dùng xác nhận hoặc sandbox riêng được thiết kế cho dữ liệu mẫu. Không đưa 2 brand concept lên hồ sơ xác minh thật.
4. Ánh xạ `brandRef` sang UUID user của brand hợp lệ, `categoryRef` sang UUID thật được API trả về. `product_payload()` chỉ kiểm hình dạng UUID, **không chứng minh quyền**.
5. Với chính session brand, GET danh sách đầy đủ có cả draft; so khớp `(brandId, slug)`. Không dùng public list vì public loại draft. Chỉ POST request chưa tồn tại. Body tạo sản phẩm không chứa status; kiểm kết quả trả DRAFT.
6. Nếu POST timeout/ACK bị mất hoặc 409, GET lại khóa; không retry mù. UUID/CSRF/cookie vẫn theo ứng dụng chính, không lưu trong bundle. Race cùng slug được backend chặn, không có claim transaction xuyên service.
7. Reopen GET theo ID, kiểm toàn bộ trường + DRAFT; public storefront không nên thấy draft. Ghi ID/slug/checksum trong nhật ký riêng, không ghi cookie/token. Không gọi `/publish`, phê duyệt, xóa, upsert hoặc phát hành giả.

`decide_create()` chỉ quyết định trên dữ liệu GET đã chuẩn hoá, phải là danh sách đầy đủ. Hàm không gọi API, không thể bảo đảm việc lấy snapshot hay quyền của caller. Mọi trạng thái khác DRAFT hoặc record khác nội dung đều báo conflict, không thay thế. Hành vi idempotency là quy trình read/compare/create dựa trên unique slug, không phải lời hứa API có Idempotency-Key.

## Kiểm thử
Chạy `PYTHONDONTWRITEBYTECODE=1 python3 validate_plan.py` và `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_plan` từ thư mục này: **8/8 PASS**. Bao gồm format, nội dung demo, cấm link giao dịch/điện thoại giả, bindings thiếu, draft, idempotent skip, conflict/duplicate, không đè published, scope brand. UUID test chỉ nằm trong unittest offline.

Không có script rollback, không có script ghi DB, không tự đăng nhập hoặc ghi live. Phần chưa hoàn tất để nhập thật là quyền brand và thông tin đại diện hợp lệ, đối chiếu contract deploy và phiên admin hợp lệ để tạo category.

## Bổ sung đợt 2
Thêm 6 dụng cụ hỗ trợ ghi nhận và chụp ảnh, tổng cộng 12 sản phẩm mẫu. Không gắn dụng cụ này với bảng điều trị: chức năng liên kết hiện biểu thị công dụng điều trị, không phải công cụ quan sát. Không nhập live khi chưa có thương hiệu hợp lệ và hồ sơ công dụng có nguồn xác minh.

## Khu demo công khai riêng
Chạy `python3 -B docs/demo-seed/catalog/render_public_demo.py` từ thư mục dự án trước khi build frontend nếu JSON thay đổi. Khu demo chỉ lấy tên, mô tả và danh mục cho thẻ mẫu. Không dùng API sản phẩm, không đăng ký thương hiệu, không có giao dịch và không gắn với bệnh. Đường dẫn là `/demo-catalog/index.html`; trang có `noindex`.
