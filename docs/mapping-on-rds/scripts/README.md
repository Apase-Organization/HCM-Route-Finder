# Script Mapping on RDS tuần 1

Chạy các lệnh từ thư mục gốc của repo. Môi trường cần Bash, Python 3.9 trở lên và AWS CLI v2 đã đăng nhập vào Learner Lab. Template tạo một VPC riêng với bốn subnet ở hai AZ, hai route table, hai security group, một bucket S3 riêng tư và S3 Gateway Endpoint chỉ gắn với route table ứng dụng.

## Tái lập hạ tầng

~~~bash
bash docs/mapping-on-rds/scripts/deploy-week-01.sh us-east-1
~~~

Lệnh dùng stack `mapping-on-rds-week-01` theo mặc định và in các ID cùng `SampleBucketName`. Có thể truyền tên stack ở đối số thứ hai. Chạy lại với cùng tên stack để cập nhật. AWS kiểm tra quyền CloudFormation, EC2 và S3 của phiên Learner Lab khi triển khai.

Stack quản lý tài nguyên mới. Với VPC và bucket đã tạo trực tiếp trong Learner Lab, có thể chạy phần nạp dữ liệu bên dưới bằng tên bucket hiện có. Khi xóa stack, CloudFormation giữ bucket cùng dữ liệu để nhóm có thể sao lưu trước khi dọn dẹp.

## Chuẩn bị và nạp mẫu OSM

~~~bash
python3 docs/mapping-on-rds/scripts/osm_sample.py fetch /tmp/mapping-on-rds-sample
python3 docs/mapping-on-rds/scripts/osm_sample.py upload /tmp/mapping-on-rds-sample TEN_BUCKET --region us-east-1
~~~

Thay `TEN_BUCKET` bằng bucket riêng tư trong cùng tài khoản Learner Lab. Script lấy tối đa 30 trạm có tên trong khu vực trung tâm TP.HCM, giữ JSON nguồn và tạo GeoJSON theo thứ tự kinh độ, vĩ độ. GeoJSON ghi nguồn, truy vấn, thời điểm snapshot và giấy phép. [Ghi công OpenStreetMap](https://www.openstreetmap.org/copyright)

Script lưu bản nguồn trong `raw/osm/` và GeoJSON trong `prepared/`, rồi tải lại để so sánh từng byte. Nếu key đã có dữ liệu khác, dùng `--label snapshot-moi` để lưu vào thư mục riêng bên trong hai prefix. Có thể chạy upload từ AWS CloudShell. Việc đọc từ Lambda qua endpoint là kiểm thử tích hợp riêng.
