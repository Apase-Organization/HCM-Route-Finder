# Báo cáo tuần 1 — Mapping on RDS

**Đề tài:** Tìm kiếm trạm xe buýt tại TP.HCM dùng PostgreSQL và PostGIS trên AWS

## 1. Mục tiêu và phạm vi

Phase 1 tập trung vào **trạm xe buýt tại TP.HCM** từ OpenStreetMap. Người dùng chọn vị trí hoặc khoanh vùng trên bản đồ để thực hiện ba truy vấn:

- Tìm K trạm gần nhất, chẳng hạn 5 trạm, bằng truy vấn KNN và chỉ mục GiST.
- Tìm các trạm trong bán kính tính bằng mét, chẳng hạn 500 m, bằng `ST_DWithin` với kiểu `geography`.
- Tìm các trạm trong vùng đã khoanh, kể cả trạm nằm trên biên, bằng `ST_Covers`.


## 2. Kiến trúc mục tiêu
[Sơ đồ kiến trúc v1 và cấu hình dự kiến theo dịch vụ](./mapping-on-rds-architecture.html).

Mã tái lập hạ tầng và nạp mẫu OSM được lưu cùng báo cáo. [Hướng dẫn chạy script tuần 1](./scripts/README.md)

Một số lưu ý:
- Không yêu cầu đăng nhập ở bản demo
- Cấu hình CORS trên API Gateway cho đúng origin local của frontend, ví dụ `http://localhost:3000`. Cho phép `GET`, `POST` và header `Content-Type` để gửi polygon dưới dạng JSON.
- Tái sử dụng dữ liệu về bản đồ từ dự án cũ
- API Gateway chỉ gọi Lambda tra cứu. Lambda import được gọi thủ công để đọc dữ liệu đã lọc qua S3 Gateway Endpoint và ghi theo lô vào PostGIS.
- Tái sử dụng giao diện Next.js/Leaflet của dự án cũ


### Mạng và quyền truy cập
VPC và bốn subnet đã được xác minh trên Learner Lab tại `us-east-1`. Các mục về kết nối Lambda và PostgreSQL mô tả cấu hình mục tiêu.

- VPC: `10.20.0.0/16`
- `us-east-1a` (AZ A trong sơ đồ) có `app-a` (`10.20.10.0/24`) và `db-a` (`10.20.110.0/24`).
- `us-east-1b` (AZ B trong sơ đồ) có `app-b` (`10.20.20.0/24`) và `db-b` (`10.20.120.0/24`).
- RDS Multi-AZ có primary và standby ở hai AZ. Cả hai Lambda dùng cùng một DNS endpoint và kết nối TLS qua TCP `5432`.
- `sg-db` chỉ nhận TCP `5432` từ security group của Lambda
- Hai hàm dùng tài khoản PostgreSQL riêng
- Luồng import không cần NAT để truy cập S3

### Cấu hình dự kiến

| Thành phần | Lý do chọn | Cấu hình mục tiêu |
|---|---|---|
| Amazon VPC | Tách subnet ứng dụng và cơ sở dữ liệu. Security group giới hạn nguồn kết nối PostgreSQL. | Bốn subnet private trên hai AZ, route table riêng cho mỗi nhóm subnet. |
| API Gateway | Cung cấp điểm truy cập HTTPS và xử lý định tuyến, CORS cho ứng dụng bản đồ. | Regional HTTP API, bật CORS cho origin local. Các route `GET /bus-stops/nearest`, `GET /bus-stops/radius` và `POST /bus-stops/polygon`. |
| Lambda tra cứu | Chạy truy vấn theo yêu cầu và trả kết quả cho bản đồ dưới dạng GeoJSON. | Python 3.12, 512 MB, timeout 10 giây. |
| Lambda import | Chạy tác vụ ghi theo lô riêng với luồng phục vụ truy vấn của người dùng. | Python 3.12, gọi thủ công, đọc S3 và ghi PostGIS theo lô. |
| Amazon RDS | PostGIS xử lý các truy vấn không gian trong cơ sở dữ liệu. Multi-AZ cung cấp standby ở AZ thứ hai để hỗ trợ chuyển đổi dự phòng. | PostgreSQL 16 + PostGIS 3.x, mục tiêu `db.t4g.micro`, 20 GiB gp3, mã hóa lưu trữ, truy cập riêng tư. |
| Amazon S3 và Gateway Endpoint | Lưu riêng bản OSM gốc và bản chuẩn bị cho import. Subnet ứng dụng kết nối S3 qua endpoint mà không cần NAT. | Bucket private với hai prefix `raw/` và `prepared/`. Gateway Endpoint gắn với route table ứng dụng. |
| IAM LabRole | Dùng vai trò có sẵn theo giới hạn IAM của Learner Lab. | Xác minh quyền gắn Lambda vào VPC, đọc dữ liệu đã chuẩn bị trên S3 và ghi log. |
| CloudWatch | Thu log và số liệu để kiểm tra lỗi và thời gian xử lý khi tích hợp. | Lưu log dự kiến 7 ngày. Theo dõi lỗi và thời lượng Lambda, lỗi HTTP API và chỉ số RDS. |

**Giới hạn áp dụng** — Rubric cho phép hai Region `us-east-1` và `us-west-2`, yêu cầu dùng LabRole có sẵn, giới hạn Lambda ở 10 thực thi đồng thời và RDS ở cỡ medium trở xuống, với Enhanced Monitoring tắt. Rubric và giới hạn Learner Lab, mục 2.3 (tài liệu môn học)

**Điểm cần xác minh trước khi triển khai phần còn lại** — Quyền LabRole, phiên bản PostgreSQL/PostGIS, hỗ trợ Multi-AZ với `db.t4g.micro` và 20 GiB gp3, cùng ngân sách còn lại. Nếu cấu hình Multi-AZ dự kiến không khả dụng, cần xác nhận phương án demo trước khi đổi kiến trúc.

## 3. Công việc tuần 1 và bằng chứng

| Thời lượng kế hoạch / sinh viên | Công việc | Bằng chứng cần có | Trạng thái |
|---|---|---|---|
| 1,5 giờ | Tìm hiểu dịch vụ và kiểm tra giới hạn Learner Lab | Region, AZ, quyền LabRole, instance class và ngân sách | Đã xác minh `us-east-1`, `us-east-1a` và `us-east-1b`. **[Cần bổ sung xác minh LabRole, cấu hình RDS và ngân sách]** |
| 2 giờ | Chốt hai luồng, kiến trúc Multi-AZ và cách tái sử dụng repo | Sơ đồ v1 và lý do chọn dịch vụ | Đã có sơ đồ và bảng lý do chọn dịch vụ ở mục 2. |
| 2,5 giờ | Tạo và xác nhận VPC, subnet, route tables, SG, S3 và gắn tag | Ảnh AWS CloudShell | Đã xác minh tài nguyên nền tảng và route qua S3 Gateway Endpoint. Ảnh 04 (endpoint) |
| 1 giờ | Kiểm tra thẻ OSM, chuẩn bị và tải tệp mẫu lên S3 | Tên object, nguồn dữ liệu và ảnh console hoặc đầu ra CLI | Đã tải JSON nguồn và GeoJSON gồm 30 điểm lên S3. Ảnh 05 (kiểm tra dữ liệu) |
| 1 giờ | Tổng hợp báo cáo và chuẩn bị tuần 2 | Báo cáo tuần 1, nhật ký giờ thực tế, danh sách kiểm thử | Đã tổng hợp báo cáo và minh chứng. **[Cần bổ sung ngày bắt đầu, ngày kết thúc tuần và giờ thực tế]** |

**Repo Git** — [HCM-Route-Finder](https://github.com/Apase-Organization/HCM-Route-Finder). Tài liệu tuần 1 thuộc nhánh `chore/mapping-on-rds-week-01`, tách từ `dev`.

### Tài nguyên đã tạo trên Learner Lab

Năm ảnh đầu trong bộ minh chứng nộp riêng ghi lại kết quả kiểm tra ngày 11/12/2026, từ 10:32:01 đến 10:44:46 giờ Việt Nam. Mỗi ảnh hiển thị Account ID, Region `us-east-1` và thời điểm kiểm tra. Ảnh 02 ghi lại route table trước khi tạo Gateway Endpoint. Ảnh 04 xác nhận route S3 sau khi gắn endpoint vào route table ứng dụng.

- VPC `mappingonrds-vpc` dùng CIDR `10.20.0.0/16`, bật DNS resolution và DNS hostnames. Bốn subnet `app-a`, `app-b`, `db-a`, `db-b` nằm ở hai AZ và tắt tự cấp IPv4 public. Ảnh 01 (VPC và subnet)
- Route table `mappingonrds-app-rt` dùng chung cho `app-a` và `app-b`. Route đến prefix list S3 do AWS quản lý trỏ tới Gateway Endpoint `mappingonrds-s3-gateway`, trạng thái `available`. Bảng `mappingonrds-db-rt` chỉ có route nội bộ VPC. Policy của endpoint cho phép liệt kê và đọc các object trong `prepared/` của bucket dự án, theo quyền IAM của bên gọi. Ảnh 04 (endpoint và liên kết route table)
- Security group `mappingonrds-lambda` (nhãn `sg-lambda`) có 0 luật inbound. Security group `mappingonrds-db` (nhãn `sg-db`) chỉ nhận TCP `5432` từ `mappingonrds-lambda`. Ảnh 02 (route table và security group)
- Bucket dữ liệu Phase 1 ở `us-east-1`, bật cả bốn tùy chọn Block Public Access, Bucket owner enforced và mã hóa mặc định SSE-S3 (`AES256`). Ảnh 03 (cấu hình bucket S3)

**Kế hoạch gắn tag** — `Project=MappingOnRDS`, `Owner=MappingOnRDS-Team`, `Environment=lab`, `Phase=1`. Các tag này hiển thị trên bucket S3 trong ảnh 03. Ảnh 03 (cấu hình và tag của bucket)

### Mẫu trạm xe buýt OpenStreetMap

Mẫu gồm 30 điểm có tên và có thẻ `highway=bus_stop` trong vùng trung tâm TP.HCM. Vùng truy vấn theo thứ tự nam, tây, bắc, đông là `10.755, 106.657, 10.805, 106.720`. Overpass ghi thời điểm bản dữ liệu là `2026-12-11T03:41:58Z`. Thời điểm truy xuất là `2026-12-11T03:43:07Z`. Dữ liệu thuộc © OpenStreetMap contributors, theo giấy phép ODbL 1.0. [Overpass API](https://dev.overpass-api.de/overpass-doc/en/targets/formats.html) · [Ghi công OpenStreetMap](https://www.openstreetmap.org/copyright) · [Giấy phép ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)

- Bản phản hồi Overpass gốc dùng khóa object `raw/osm/hcm-bus-stops-sample.overpass.json`.
- Bản chuẩn bị cho import dùng khóa object `prepared/bus-stops-hcm-sample.geojson`. Mỗi điểm giữ ID node OSM, tên trạm và tọa độ theo thứ tự kinh độ, vĩ độ.
- Đã tải lại cả hai object từ CloudShell và đối chiếu trùng khớp từng byte với tệp trước khi tải lên. Bản GeoJSON tải lại có đủ 30 điểm. Kiểm thử Lambda import đọc S3 qua endpoint thuộc tuần 2. Ảnh 05 (đối chiếu hai object S3)

### Kiểm thử script ngày 12/12/2026

| Hạng mục | Kết quả |
|---|---|
| Template CloudFormation | `cfn-lint` 1.63.0 đạt cho `us-east-1` và `us-west-2`. |
| Triển khai bằng CloudFormation | Chạy script tại commit `5975e85` trên Learner Lab `us-east-1`. Stack thử nghiệm `mapping-on-rds-week-01-pr25` đạt `CREATE_COMPLETE`. Lần triển khai lại báo không có thay đổi và trả mã `0`. |
| Kiểm tra tài nguyên AWS | AWS API xác nhận VPC bật DNS, 4 subnet private trên 2 AZ và 2 route table. Gateway Endpoint S3 hoạt động trên route table ứng dụng. Security group DB chỉ nhận TCP `5432` từ nhóm Lambda. Bucket bật Block Public Access, BucketOwnerEnforced và SSE-S3 (`AES256`). |
| Tải mẫu OSM và upload S3 | Chạy `fetch` trong CloudShell. JSON nguồn và GeoJSON đều có 30 điểm, snapshot `2026-12-12T04:56:19Z`. Hai lượt chạy `upload` đều tải lại được hai object và xác nhận từng byte khớp với tệp cục bộ. |

Minh chứng ghi nhận lúc 11:58:35 giờ Việt Nam. Upload chạy từ CloudShell. Kiểm thử Lambda đọc S3 qua endpoint thuộc bước tích hợp tuần 2. Ảnh 06 trong bộ minh chứng nộp riêng.

### Khai báo hỗ trợ AI theo Phụ lục B

| Phần công việc | Công cụ | Nội dung yêu cầu hỗ trợ | Kiểm tra đã thực hiện |
|---|---|---|---|
| Sơ đồ v1, báo cáo và nhật ký | Codex | Rà soát phạm vi, sửa sơ đồ và báo cáo, bổ sung minh chứng, ước tính và cộng thời lượng. | Codex mở sơ đồ trong Chromium, đối chiếu liên kết minh chứng và kiểm tra tổng ước tính với bảng kế hoạch. |
| Hạ tầng Learner Lab | Codex | Tạo VPC, subnet, route table, security group, bucket S3 và Gateway Endpoint. | Codex đối chiếu tài nguyên và cấu hình bằng AWS CLI trong phiên Learner Lab. Ảnh 01–04 ghi lại kết quả. |
| Mẫu trạm xe buýt | Codex | Truy xuất dữ liệu OSM, tạo GeoJSON, tải hai tệp lên S3 và chụp ảnh. | Codex tải lại cả hai object, đối chiếu từng byte và kiểm tra 30 điểm trong GeoJSON. Ảnh 05 ghi lại kết quả. |

**Sinh viên tự kiểm chứng** — [Cần ghi phần đã trực tiếp thực hiện hoặc kiểm tra, kèm kết quả]. Mẫu khai báo AI, Phụ lục B (tài liệu môn học)

### Nhật ký giờ làm thực tế

Nhật ký dùng mẫu Phụ lục A của rubric (tài liệu môn học). Mỗi sinh viên cần làm tối thiểu 8 giờ mỗi tuần và ghi lại thời gian thực tế. Bảng ghi các công việc Codex đã hỗ trợ và ngày ghi nhận minh chứng. Ước tính dựa trên kế hoạch tuần 1, trong đó 2,5 giờ hạ tầng được chia thành 2 giờ cho mạng và bucket, 0,5 giờ cho Gateway Endpoint. Cột giờ thực tế dành cho phần sinh viên trực tiếp thực hiện hoặc kiểm chứng.

**Tuần 1** — Minh chứng ghi nhận ngày 11/12/2026. Khoảng thời gian của tuần [cần xác nhận ngày bắt đầu và kết thúc].

**Sinh viên** — Thông tin cá nhân được ghi trong bản nộp của lớp.

| Ngày | Công việc đã thực hiện | Giờ ước tính | Giờ thực tế | Dịch vụ hoặc tài nguyên AWS | Minh chứng | Vấn đề và cách xử lý |
|---|---|---:|---|---|---|---|
| 11/12/2026 | Khảo sát dịch vụ và đối chiếu giới hạn Learner Lab | 1,5 | [Cần điền] | IAM LabRole, Amazon RDS, Region và Availability Zone | [Ghi chú thiết kế](./MappingOnRDS.md) và Ảnh 01 (xác minh Region, AZ) | Đã xác nhận Region và hai AZ. Quyền LabRole, cấu hình RDS và ngân sách còn chờ kiểm tra. |
| 11/12/2026 | Chốt phạm vi trạm xe buýt Phase 1 và rà soát hai luồng tra cứu, nạp dữ liệu | 2 | [Cần điền] | API Gateway, Lambda, RDS Multi-AZ, S3 | [Sơ đồ kiến trúc](./mapping-on-rds-architecture.html) | Đã thống nhất CORS cho frontend chạy local và tách luồng tra cứu khỏi luồng import. |
| 11/12/2026 | Thiết lập và kiểm tra nền tảng mạng cùng bucket riêng tư | 2 | [Cần điền] | VPC, 4 subnet private, 2 route table, 2 security group, S3 | Ảnh 01 (VPC và subnet), Ảnh 02 (route table và security group), Ảnh 03 (bucket S3) | AWS từ chối tên security group bắt đầu bằng `sg-`. Đã dùng tên `mappingonrds-lambda` và `mappingonrds-db`. |
| 11/12/2026 | Gắn S3 Gateway Endpoint vào route table dùng chung cho `app-a` và `app-b` | 0,5 | [Cần điền] | VPC, route table ứng dụng, S3 Gateway Endpoint | Ảnh 04 (Endpoint và route S3) | Đã xác minh route tới S3 và policy đọc `prepared/`. Kiểm thử truy cập từ Lambda nằm trong kế hoạch tuần 2. |
| 11/12/2026 | Lấy mẫu 30 trạm xe buýt từ OpenStreetMap, chuyển sang GeoJSON và kiểm tra hai object đã tải lên S3 | 1 | [Cần điền] | OpenStreetMap, Overpass API, Amazon S3 | Ảnh 05 (Hai object S3 và kết quả kiểm tra) | Yêu cầu Overpass đầu tiên chưa trả JSON hợp lệ. Dùng GET để lấy mẫu và đối chiếu các tệp sau khi tải lại từ S3. |
| 11/12/2026 | Tổng hợp báo cáo, liên kết minh chứng và chuẩn bị kiểm thử tuần 2 | 1 | [Cần điền] | AWS CloudShell, RDS, Lambda, API Gateway | Mục 3 và mục 4 của báo cáo này | [Ghi nếu có] |

**Tổng thời lượng ước tính** — 8 giờ.

**Tổng giờ thực tế của sinh viên** — [Cộng các mục công việc đã xác nhận].

## 4. Kế hoạch các tuần tiếp theo
- Tuần 2:
  - Bật PostGIS, kiểm tra dữ liệu đã lọc, chạy import và tạo chỉ mục GiST
  - Kiểm thử riêng RDS, Lambda và API Gateway. Kiểm tra từ origin local và xác nhận trình duyệt gửi được `POST /bus-stops/polygon` với JSON sau khi cấu hình CORS.
  - Mốc đầu tiên: Bấm trên bản đồ thấy 5 trạm xe buýt gần nhất
- Tuần 3:
  - Tích hợp ba chế độ tìm trạm xe buýt trên bản đồ
  - Kiểm tra quyền, giới hạn truy vấn, log và metric CloudWatch
  - Dùng IaC để thực hiện lab
- Tuần 4:
  - Kiểm thử đầu-cuối, thu số liệu hiệu năng, xem chi phí, lưu bằng chứng và demo
  - Dọn tài nguyên sau khi thu đủ bằng chứng
