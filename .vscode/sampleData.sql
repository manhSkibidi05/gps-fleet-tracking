-- 03_sample_data.sql
-- Dữ liệu mẫu cho CSDL fleet_tracking (nằm trong quận Bắc Từ Liêm).
--
-- Yêu cầu: đã chạy 01_schema.sql và 02_boundary.sql (cần ranh giới để sinh điểm).
-- Mật khẩu mẫu của mọi tài khoản: Test@123 (băm bcrypt bằng pgcrypto).
-- Có thể chạy lại: tài khoản, xe, hồ sơ tài xế dùng ON CONFLICT; đơn hàng,
-- GPS, cảnh báo mẫu chỉ được tạo một lần.
--
--   psql -U postgres -h localhost -d fleet_tracking -f sql/03_sample_data.sql

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 12 điểm ngẫu nhiên nằm trong ranh giới quận (seed cố định để tái lập kết quả)
DROP TABLE IF EXISTS tmp_pts;
CREATE TEMP TABLE tmp_pts AS
SELECT row_number() OVER () AS n, d.geom
FROM district_boundary b,
     LATERAL ST_Dump(ST_GeneratePoints(b.geom, 12, 2026)) AS d
WHERE b.name = 'Bắc Từ Liêm';

DO $$
DECLARE
  adm INT; c1 INT; c2 INT; c3 INT;          -- admin, 3 khách hàng
  d1 INT; d2 INT; d3 INT; d4 INT;           -- 4 tài xế
  v1 INT; v2 INT; v3 INT; v4 INT;           -- 4 xe
  o1 INT; o2 INT; o3 INT;                   -- 3 đơn hàng
  pt geometry[];
BEGIN
  SELECT ARRAY_AGG(geom ORDER BY n) INTO pt FROM tmp_pts;
  IF pt IS NULL OR array_length(pt, 1) < 12 THEN
    RAISE EXCEPTION 'Chưa có ranh giới quận trong district_boundary: hãy chạy 02_boundary.sql trước';
  END IF;

  -- ---------- Người dùng (mật khẩu mẫu: Test@123)
  INSERT INTO users (full_name, phone, email, password_hash, role)
  VALUES ('Quản trị viên', '0900000001', 'admin@example.com', crypt('Test@123', gen_salt('bf', 12)), 'ADMIN')
  ON CONFLICT (phone) DO UPDATE SET role = EXCLUDED.role RETURNING id INTO adm;

  INSERT INTO users (full_name, phone, email, password_hash, role)
  VALUES ('Nguyễn Văn An', '0900000002', 'an@example.com', crypt('Test@123', gen_salt('bf', 12)), 'CUSTOMER')
  ON CONFLICT (phone) DO UPDATE SET role = EXCLUDED.role RETURNING id INTO c1;

  INSERT INTO users (full_name, phone, email, password_hash, role)
  VALUES ('Trần Thị Bình', '0900000003', 'binh@example.com', crypt('Test@123', gen_salt('bf', 12)), 'CUSTOMER')
  ON CONFLICT (phone) DO UPDATE SET role = EXCLUDED.role RETURNING id INTO c2;

  INSERT INTO users (full_name, phone, email, password_hash, role)
  VALUES ('Lê Văn Cường', '0900000004', 'cuong@example.com', crypt('Test@123', gen_salt('bf', 12)), 'CUSTOMER')
  ON CONFLICT (phone) DO UPDATE SET role = EXCLUDED.role RETURNING id INTO c3;

  INSERT INTO users (full_name, phone, email, password_hash, role)
  VALUES ('Phạm Văn Dũng', '0900000005', 'dung@example.com', crypt('Test@123', gen_salt('bf', 12)), 'DRIVER')
  ON CONFLICT (phone) DO UPDATE SET role = EXCLUDED.role RETURNING id INTO d1;

  INSERT INTO users (full_name, phone, email, password_hash, role)
  VALUES ('Hoàng Văn Em', '0900000006', 'em@example.com', crypt('Test@123', gen_salt('bf', 12)), 'DRIVER')
  ON CONFLICT (phone) DO UPDATE SET role = EXCLUDED.role RETURNING id INTO d2;

  INSERT INTO users (full_name, phone, email, password_hash, role)
  VALUES ('Vũ Văn Phúc', '0900000007', 'phuc@example.com', crypt('Test@123', gen_salt('bf', 12)), 'DRIVER')
  ON CONFLICT (phone) DO UPDATE SET role = EXCLUDED.role RETURNING id INTO d3;

  INSERT INTO users (full_name, phone, email, password_hash, role)
  VALUES ('Đỗ Văn Giang', '0900000008', 'giang@example.com', crypt('Test@123', gen_salt('bf', 12)), 'DRIVER')
  ON CONFLICT (phone) DO UPDATE SET role = EXCLUDED.role RETURNING id INTO d4;

  -- ---------- Phương tiện
  INSERT INTO vehicles (plate_number, vehicle_type, capacity_kg)
  VALUES ('29B1-111.11', 'MOTORBIKE', 30)
  ON CONFLICT (plate_number) DO UPDATE SET capacity_kg = EXCLUDED.capacity_kg RETURNING id INTO v1;
  INSERT INTO vehicles (plate_number, vehicle_type, capacity_kg)
  VALUES ('29B1-222.22', 'MOTORBIKE', 30)
  ON CONFLICT (plate_number) DO UPDATE SET capacity_kg = EXCLUDED.capacity_kg RETURNING id INTO v2;
  INSERT INTO vehicles (plate_number, vehicle_type, capacity_kg)
  VALUES ('29B1-333.33', 'MOTORBIKE', 40)
  ON CONFLICT (plate_number) DO UPDATE SET capacity_kg = EXCLUDED.capacity_kg RETURNING id INTO v3;
  INSERT INTO vehicles (plate_number, vehicle_type, capacity_kg)
  VALUES ('29B1-444.44', 'MOTORBIKE', 40)
  ON CONFLICT (plate_number) DO UPDATE SET capacity_kg = EXCLUDED.capacity_kg RETURNING id INTO v4;

  -- ---------- Hồ sơ tài xế: 2 ONLINE, 1 BUSY, 1 OFFLINE
  INSERT INTO drivers (user_id, license_no, vehicle_id, work_status, last_location, last_seen) VALUES
    (d1, 'GPLX-0001', v1, 'ONLINE',  pt[1], NOW()),
    (d2, 'GPLX-0002', v2, 'ONLINE',  pt[2], NOW()),
    (d3, 'GPLX-0003', v3, 'BUSY',    pt[3], NOW()),
    (d4, 'GPLX-0004', v4, 'OFFLINE', pt[4], NOW() - INTERVAL '1 day')
  ON CONFLICT DO NOTHING;

  -- ---------- Cấu hình cước (giá trị ví dụ): 15.000 đ + 5.000 đ/km sau 2 km
  INSERT INTO fare_configs (base_fee, base_km, per_km_fee)
  SELECT 15000, 2, 5000 WHERE NOT EXISTS (SELECT 1 FROM fare_configs);

  -- Đã có đơn mẫu thì dừng, tránh tạo trùng
  IF EXISTS (SELECT 1 FROM orders WHERE pickup_address = 'Điểm lấy 1') THEN
    RAISE NOTICE 'Đơn mẫu đã tồn tại: bỏ qua phần đơn hàng, GPS và cảnh báo';
    RETURN;
  END IF;

  -- ---------- Đơn hàng: 1 chờ gán, 1 đang giao, 1 hoàn thành
  INSERT INTO orders (customer_id, driver_id, pickup_address, dropoff_address,
                      pickup_point, dropoff_point, distance_km, fee, status)
  VALUES (c1, NULL, 'Điểm lấy 1', 'Điểm giao 1', pt[5], pt[6], 3.2, 21000, 'PENDING')
  RETURNING id INTO o1;

  INSERT INTO orders (customer_id, driver_id, pickup_address, dropoff_address,
                      pickup_point, dropoff_point, distance_km, fee, status)
  VALUES (c2, d3, 'Điểm lấy 2', 'Điểm giao 2', pt[7], pt[8], 5.0, 30000, 'DELIVERING')
  RETURNING id INTO o2;

  INSERT INTO orders (customer_id, driver_id, pickup_address, dropoff_address,
                      pickup_point, dropoff_point, distance_km, fee, status)
  VALUES (c3, d2, 'Điểm lấy 3', 'Điểm giao 3', pt[9], pt[10], 2.0, 15000, 'COMPLETED')
  RETURNING id INTO o3;

  -- ---------- Lịch sử đổi trạng thái
  INSERT INTO order_status_history (order_id, status, changed_by) VALUES
    (o1, 'PENDING',    c1),
    (o2, 'PENDING',    c2), (o2, 'ASSIGNED', adm), (o2, 'ACCEPTED', d3),
    (o2, 'PICKED_UP',  d3), (o2, 'DELIVERING', d3),
    (o3, 'PENDING',    c3), (o3, 'ASSIGNED', adm), (o3, 'ACCEPTED', d2),
    (o3, 'PICKED_UP',  d2), (o3, 'DELIVERING', d2), (o3, 'COMPLETED', d2);

  -- ---------- GPS: tài xế d3 đi từ điểm lấy đến điểm giao của đơn 2 (5 điểm nội suy)
  INSERT INTO gps_logs (driver_id, order_id, location, speed_kmh, heading, recorded_at)
  SELECT d3, o2,
         ST_LineInterpolatePoint(ST_MakeLine(pt[7], pt[8]), i / 4.0),
         ROUND((25 + random() * 10)::numeric, 1),
         ROUND(degrees(ST_Azimuth(pt[7], pt[8]))::numeric, 1),
         NOW() - (5 - i) * INTERVAL '10 seconds'
  FROM generate_series(0, 4) AS i;

  -- ---------- Cảnh báo mẫu: vượt tốc độ (trong quận) và ra khỏi ranh giới (khu Hoàn Kiếm)
  INSERT INTO alerts (driver_id, alert_type, location, speed_kmh) VALUES
    (d3, 'OVERSPEED',       pt[7], 62.5),
    (d2, 'OUT_OF_BOUNDARY', ST_SetSRID(ST_MakePoint(105.852, 21.028), 4326), 30.0);

  RAISE NOTICE 'Đã tạo dữ liệu mẫu';
END $$;

DROP TABLE IF EXISTS tmp_pts;

-- Số bản ghi sau khi nạp
SELECT 'users' AS bang, COUNT(*) AS so_dong FROM users
UNION ALL SELECT 'vehicles', COUNT(*) FROM vehicles
UNION ALL SELECT 'drivers', COUNT(*) FROM drivers
UNION ALL SELECT 'orders', COUNT(*) FROM orders
UNION ALL SELECT 'order_status_history', COUNT(*) FROM order_status_history
UNION ALL SELECT 'gps_logs', COUNT(*) FROM gps_logs
UNION ALL SELECT 'alerts', COUNT(*) FROM alerts
UNION ALL SELECT 'fare_configs', COUNT(*) FROM fare_configs
UNION ALL SELECT 'district_boundary', COUNT(*) FROM district_boundary;