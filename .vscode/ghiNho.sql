-- 5) Vị trí các tài xế mẫu có nằm trong quận không (ST_Within)
SELECT u.full_name, d.work_status,
       ST_Within(d.last_location, b.geom) AS trong_quan   -- kỳ vọng: true cho cả 4
FROM drivers d
JOIN users u ON u.id = d.user_id
CROSS JOIN district_boundary b
ORDER BY u.full_name;

-- 7) Tài xế ONLINE gần điểm lấy hàng của đơn chờ gán nhất (khoảng cách tính bằng mét)
SELECT d.user_id, u.full_name,
       ROUND(ST_Distance(d.last_location::geography, o.pickup_point::geography)) AS khoang_cach_m
FROM orders o
JOIN drivers d ON d.work_status = 'ONLINE'
JOIN users u ON u.id = d.user_id
WHERE o.pickup_address = 'Điểm lấy 1'
ORDER BY khoang_cach_m
LIMIT 5; 

-- 11) Xem trước số điểm GPS sẽ bị xóa bởi 05_cleanup_gps_logs.sql
SELECT COUNT(*) AS se_xoa
FROM gps_logs
WHERE recorded_at < NOW() - INTERVAL '30 days';  

-- 05_cleanup_gps_logs.sql
-- Xóa các điểm GPS cũ hơn 30 ngày (dự án nhỏ, chạy mỗi ngày một lần).
-- Muốn đổi thời hạn thì sửa số 30 ở lệnh DELETE.
--   psql -U postgres -h localhost -d fleet_tracking -f sql/05_cleanup_gps_logs.sql

-- Chỉ mục giúp lệnh xóa không phải duyệt toàn bảng (chạy một lần là đủ)
CREATE INDEX IF NOT EXISTS idx_gps_logs_recorded_at
    ON gps_logs (recorded_at);

-- (Tùy chọn) Xem trước số dòng sẽ bị xóa: bỏ dấu -- ở dòng dưới
-- SELECT COUNT(*) FROM gps_logs WHERE recorded_at < NOW() - INTERVAL '30 days';

-- Xóa các điểm GPS cũ hơn 30 ngày
DELETE FROM gps_logs
WHERE recorded_at < NOW() - INTERVAL '30 days';