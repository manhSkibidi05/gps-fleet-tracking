from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    secret_key: str
    algorithm: str = "HS256"
    access_token_minutes: int = 60

    # ---- Tuần 7: tính khoảng cách đường đi
    osrm_enabled: bool = True                              # false = luôn dùng phương án dự phòng
    osrm_url: str = "https://router.project-osrm.org"      # máy chủ OSRM công cộng (chỉ nên dùng cho demo)
    osrm_timeout: float = 3.0                              # giây
    detour_factor: float = 1.3                             # dự phòng: đường đi ~ đường chim bay x hệ số (giả định)
    fallback_speed_kmh: float = 25.0                       # dự phòng: tốc độ trung bình để ước tính thời gian (giả định)

    # ---- Tìm tài xế: bỏ qua tài xế lâu không gửi tín hiệu (0 = tắt, bật ở Tuần 8 khi đã có GPS)
    driver_stale_minutes: int = 0

    # ---- Tuần 8: GPS và cảnh báo
    speed_limit_kmh: float = 50.0                          # vượt ngưỡng này thì sinh cảnh báo OVERSPEED
    alert_cooldown_seconds: int = 60                       # không lặp cảnh báo cùng loại cho cùng tài xế trong khoảng này
    stop_speed_kmh: float = 1.0                            # dưới tốc độ này coi là đang dừng
    stop_min_seconds: int = 120                            # dừng từ ngần này giây trở lên mới tính là điểm dừng đỗ

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()