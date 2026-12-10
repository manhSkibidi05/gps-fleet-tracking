"""Tính toán thuần Python cho hành trình (không phụ thuộc CSDL nên dễ kiểm thử)."""
from math import asin, cos, radians, sin, sqrt


def _haversine_km(lng1, lat1, lng2, lat2) -> float:
    r = 6371.0088
    dlat, dlng = radians(lat2 - lat1), radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return 2 * r * asin(sqrt(a))


def compute_trip(rows, stop_speed_kmh: float, stop_min_seconds: int, max_points: int = 2000) -> dict:
    """rows: danh sách (thời điểm, vận tốc km/h hoặc None, kinh độ, vĩ độ) đã sắp xếp theo thời gian."""
    n = len(rows)
    distance = 0.0
    for i in range(1, n):
        distance += _haversine_km(rows[i - 1][2], rows[i - 1][3], rows[i][2], rows[i][3])

    speeds = [r[1] for r in rows if r[1] is not None]

    # điểm dừng đỗ: chuỗi điểm liên tiếp có vận tốc dưới ngưỡng, kéo dài đủ lâu
    stops, start = [], None
    for i, (_, speed, _, _) in enumerate(rows):
        slow = (speed or 0) < stop_speed_kmh
        if slow and start is None:
            start = i
        last = i == n - 1
        if start is not None and (not slow or last):
            end = i if slow else i - 1
            dur = int((rows[end][0] - rows[start][0]).total_seconds())
            if dur >= stop_min_seconds:
                stops.append({"start": rows[start][0], "end": rows[end][0], "duration_s": dur,
                              "lng": rows[start][2], "lat": rows[start][3]})
            start = None

    # hình học: lấy thưa nếu quá nhiều điểm (luôn giữ điểm đầu và cuối)
    geometry = None
    if n >= 2:
        step = max(1, n // max_points)
        coords = [[r[2], r[3]] for r in rows[::step]]
        if coords[-1] != [rows[-1][2], rows[-1][3]]:
            coords.append([rows[-1][2], rows[-1][3]])
        geometry = {"type": "LineString", "coordinates": coords}

    return {
        "num_points": n,
        "distance_km": round(distance, 3),
        "max_speed_kmh": round(max(speeds), 1) if speeds else None,
        "avg_speed_kmh": round(sum(speeds) / len(speeds), 1) if speeds else None,
        "stops": stops,
        "geometry": geometry,
    }