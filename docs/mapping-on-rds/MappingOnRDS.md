# Ghi chú thiết kế Mapping on RDS

**Phạm vi Phase 1** — Tìm trạm xe buýt tại TP.HCM từ dữ liệu OpenStreetMap bằng ba truy vấn KNN, bán kính và polygon. Trường học và ATM là các ví dụ trong yêu cầu ban đầu. Phạm vi nộp cuối [cần đối chiếu với `De_tai_thuc_hanh_AWS.xlsx`].

---
## Prompt 1: Request

Tôi đang làm dự án như thế này:
- Use PostGIS to store and query spatial data (bus stops, schools, ATMs) for the nearest-neighbor search problem.
- Sản phẩm dự kiến: RDS PostgreSQL + PostGIS; regional OpenStreetMap data; KNN, radius, and polygon queries; Lambda API; web map (Leaflet).

Bạn giúp tôi tìm hiểu sơ qua về thông tin dự án

---
## Prompt 1: Response
Đây là một dự án tìm kiếm địa điểm theo vị trí. Ví dụ, người dùng bấm vào một điểm trên bản đồ và hỏi: “5 trạm xe buýt gần đây nhất ở đâu?” Phần cốt lõi là dùng PostGIS để trả lời câu hỏi đó ngay trong cơ sở dữ liệu, thay vì tải toàn bộ địa điểm về trình duyệt rồi tính khoảng cách.

Các thành phần làm gì?
- OpenStreetMap (OSM) cung cấp dữ liệu trạm xe buýt tại TP.HCM. Có thể tải dữ liệu vùng từ Geofabrik rồi lọc theo thẻ OSM.
- Amazon RDS for PostgreSQL + PostGIS lưu dữ liệu địa lý và chạy truy vấn không gian. Chỉ mục GiST hỗ trợ truy vấn không gian.
- API Gateway chuyển yêu cầu từ web đến Lambda tra cứu. Hàm này truy vấn PostGIS và trả kết quả dưới dạng GeoJSON.
- Leaflet : Hiển thị bản đồ, nhận điểm người dùng chọn và vẽ các địa điểm trả về. Leaflet là thư viện hiển thị, không phải nguồn bản đồ nền.

Ba loại truy vấn cần làm
 - KNN – tìm K điểm gần nhất: “Cho tôi 5 trạm xe buýt gần nhất.” PostGIS có thể dùng toán tử `<->` trong `ORDER BY` cùng `LIMIT` để tận dụng chỉ mục không gian.
 - Radius – tìm trong bán kính: “Có những trạm xe buýt nào trong vòng 500 m?” Dùng ST_DWithin. Với kiểu geography, tham số khoảng cách tính bằng mét.
 - Polygon – tìm trong một vùng: “Có những trạm xe buýt nào trong vùng tôi vừa khoanh?” Dùng `ST_Covers` để tính cả các trạm nằm trên biên.

---
## Prompt 2: Request
Bạn giúp tôi xem dự án `HCM-Route-Finder` liệu có thể áp dụng vào dự án này được không?

---
## Prompt 2: Response
Có thể dùng HCM-Route-Finder làm nền cho MappingOnRDS. Phase 1 cần bổ sung dữ liệu trạm xe buýt, API truy vấn và giao diện hiển thị kết quả. Thuật toán A* tiếp tục phục vụ chức năng tìm đường của dự án cũ.

Theo ghi chú khảo sát, repo HCM-Route-Finder có Next.js + React-Leaflet, Python FastAPI, PostGIS local và tệp `data/hcm.osm.pbf`.

- Dữ liệu: Dùng lại `data/hcm.osm.pbf`. Kiểm tra độ phủ trạm xe buýt rồi bổ sung bước lọc và import. Truy vấn hiện có trong `backend/db.py` đọc mạng đường từ `planet_osm_line`.
- PostGIS: Chuyển từ PostGIS trong Docker sang RDS PostgreSQL + PostGIS. Thêm bảng POI và chỉ mục GiST để chạy KNN, ST_DWithin và truy vấn polygon.
- API: Giữ Python, nhưng chạy API POI riêng trên API Gateway + Lambda. backend/main.py hiện tải toàn bộ mạng đường vào RAM lúc khởi động để chạy A*. Đừng để Lambda tìm POI phải tải graph mỗi khi có môi trường chạy mới.
- Web map   │ Giữ bản đồ nền, thao tác click và marker trong `frontend/components/MapView.tsx`. Thêm chế độ tìm POI và hiển thị marker kết quả; đổi URL API localhost sang cấu hình môi trường.

Phương án ít sửa nhất: giữ /api/v1/routes nguyên trạng và thêm luồng riêng Leaflet → API Gateway → Lambda → RDS/PostGIS cho POI. Cho Lambda kết nối tới RDS private qua VPC, và thay thông tin đăng nhập hard-code trong backend/db.py bằng cấu hình bảo mật nếu triển khai backend hiện tại lên cloud.


---
## Prompt 3: Request
Xem lại [sơ đồ kiến trúc Phase 1](./mapping-on-rds-architecture.html) và các cấu hình dự kiến theo dịch vụ.

---
## Prompt 3: Response
- VPC và hai AZ:
	- VPC `10.20.0.0/16`.
	- AZ A: `app-a 10.20.10.0/24`, `db-a 10.20.110.0/24`.
	- AZ B: `app-b 10.20.20.0/24`, `db-b 10.20.120.0/24`.
	- Cả bốn subnet đều riêng tư. Tên region và AZ thực lấy từ Learner Lab.
- API Gateway:
	- Regional HTTP API qua HTTPS, cấu hình CORS theo đúng origin local của frontend, ví dụ `http://localhost:3000`. Cho phép `GET`, `POST` và header `Content-Type` cho JSON.
	- API Gateway nằm ngoài VPC. Các route `GET /bus-stops/nearest`, `GET /bus-stops/radius` và `POST /bus-stops/polygon` gọi Lambda tra cứu.
- Lambda:
	- Python 3.12, 512 MB, timeout 10 giây làm mốc ban đầu cho hàm tra cứu.
	- Cả hai hàm gắn vào `app-a` và `app-b`, dùng security group của Lambda và LabRole theo quyền của lab.
	- Lambda import được gọi thủ công để đọc dữ liệu trạm xe buýt đã lọc và ghi theo lô vào PostGIS.
- RDS PostgreSQL + PostGIS:
	- Mục tiêu PostgreSQL 16, PostGIS 3.x, db.t4g.micro, 20 GiB gp3, mã hóa lưu trữ.
	- Cấu hình mục tiêu là Multi-AZ DB instance. Sơ đồ minh họa primary ở AZ A và standby đồng bộ ở AZ B. RDS dùng subnet riêng và cả `db-a` lẫn `db-b` thuộc cùng DB subnet group.
	- Hai hàm kết nối qua cùng một DNS endpoint bằng TLS. `sg-db` chỉ nhận `TCP 5432` từ security group của các hàm Lambda. Sau failover, DNS trỏ tới primary mới.
- S3 và CloudWatch:
	- S3 private, bật Block Public Access và SSE-S3. Lambda import đọc dữ liệu trạm xe buýt đã lọc qua S3 Gateway Endpoint gắn với route tables của hai subnet ứng dụng.
	- CloudWatch theo dõi lỗi và thời gian xử lý; log retention đề xuất 7 ngày.
