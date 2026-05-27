"""
morning_weather_kakao.py
매일 아침 용인시·원주시 날씨를 조회해 카카오톡 나에게 보내기로 전송합니다.

필요한 환경변수 (GitHub Secrets에 등록):
  KMA_API_KEY         - data.go.kr 기상청 API 서비스키 (Decoding 값)
  KAKAO_REST_API_KEY  - Kakao Developers REST API 키
  KAKAO_REFRESH_TOKEN - Kakao OAuth 리프레시 토큰
"""

import os
import json
import datetime
import requests

# ── 환경변수 ─────────────────────────────────────────────
KMA_API_KEY         = os.environ["KMA_API_KEY"]
KAKAO_REST_API_KEY  = os.environ["KAKAO_REST_API_KEY"]
KAKAO_REFRESH_TOKEN = os.environ["KAKAO_REFRESH_TOKEN"]

# ── 도시 설정 (기상청 격자 좌표) ──────────────────────────
CITIES = [
    {"name": "용인시", "nx": 67, "ny": 121},
    {"name": "원주시", "nx": 76, "ny": 122},
]


# ── KMA 날씨 코드 변환 ────────────────────────────────────
SKY_DESC = {"1": "맑음", "3": "구름 많음", "4": "흐림"}
PTY_DESC = {"0": "", "1": "비", "2": "비/눈", "3": "눈", "4": "소나기"}

def weather_emoji(sky: str, pty: str) -> str:
    if pty == "1": return "🌧️"
    if pty == "2": return "🌨️"
    if pty == "3": return "❄️"
    if pty == "4": return "🌦️"
    if sky == "1": return "☀️"
    if sky == "3": return "🌤️"
    return "☁️"

def weather_desc(sky: str, pty: str) -> str:
    if pty != "0":
        return PTY_DESC.get(pty, "알 수 없음")
    return SKY_DESC.get(sky, "알 수 없음")

def clothing_rec(temp: float, has_rain: bool, high_wind: bool) -> str:
    if   temp >= 28: label = "🥵 매우 더움"; items = "반팔, 반바지, 린넨 소재"
    elif temp >= 23: label = "☀️ 더움";      items = "반팔, 얇은 긴팔"
    elif temp >= 20: label = "🌤️ 따뜻함";   items = "블라우스, 얇은 긴팔, 면바지"
    elif temp >= 17: label = "🍃 선선함";    items = "얇은 가디건, 긴팔, 청바지"
    elif temp >= 12: label = "🍂 쌀쌀함";   items = "자켓, 가디건, 스웨터"
    elif temp >= 9:  label = "🧥 추움";      items = "트렌치코트, 두꺼운 니트, 스카프"
    elif temp >= 5:  label = "🌨️ 많이 추움"; items = "울 코트, 패딩 자켓, 목도리"
    else:            label = "🥶 매우 추움"; items = "두꺼운 패딩, 목도리, 장갑, 귀마개"

    extras = []
    if has_rain:  extras.append("☂️ 우산 필수")
    if high_wind: extras.append("🌬️ 바람막이 추천")

    line = f"{label}: {items}"
    if extras:
        line += "  " + " · ".join(extras)
    return line


# ── KMA 단기예보 조회 ─────────────────────────────────────
def kst_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))

def choose_base_time(hour: int) -> tuple[str, str]:
    """기상청 발표 시각(02·05·08·11·14·17·20·23시) 중 가장 최근 발표 반환"""
    now = kst_now()
    thresholds = [23, 20, 17, 14, 11, 8, 5, 2]
    for t in thresholds:
        if hour >= t:
            return now.strftime("%Y%m%d"), f"{t:02d}00"
    # 자정~02시 → 전날 23시 발표
    yesterday = now - datetime.timedelta(days=1)
    return yesterday.strftime("%Y%m%d"), "2300"

def fetch_kma_forecast(nx: int, ny: int) -> dict:
    now = kst_now()
    base_date, base_time = choose_base_time(now.hour)

    url = "http://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst"
    params = {
        "serviceKey": KMA_API_KEY,
        "pageNo":     1,
        "numOfRows":  1000,
        "dataType":   "JSON",
        "base_date":  base_date,
        "base_time":  base_time,
        "nx":         nx,
        "ny":         ny,
    }
    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    items = data["response"]["body"]["items"]["item"]
    by_time: dict = {}
    tmx, tmn = None, None
    for item in items:
        t   = item["fcstTime"]
        cat = item["category"]
        val = item["fcstValue"]
        by_time.setdefault(t, {})[cat] = val
        if cat == "TMX": tmx = float(val)
        if cat == "TMN": tmn = float(val)

    return {"by_time": by_time, "tmx": tmx, "tmn": tmn}


# ── 도시별 날씨 섹션 생성 ─────────────────────────────────
def city_section(city_name: str, weather: dict) -> str:
    now     = kst_now()
    by_time = weather["by_time"]

    # 현재 시각에 가장 가까운 슬롯
    cur_hhmm = now.strftime("%H") + "00"
    available = sorted(by_time.keys())
    slot = available[0]
    for t in available:
        if t <= cur_hhmm:
            slot = t

    d    = by_time[slot]
    temp = float(d.get("TMP", 20))
    sky  = d.get("SKY", "1")
    pty  = d.get("PTY", "0")
    reh  = d.get("REH", "-")
    wsd  = float(d.get("WSD", 0))

    has_rain  = any(v.get("PTY", "0") != "0" for v in by_time.values())
    high_wind = wsd > 30

    tmx = f"{weather['tmx']:.0f}" if weather["tmx"] else "-"
    tmn = f"{weather['tmn']:.0f}" if weather["tmn"] else "-"

    emoji = weather_emoji(sky, pty)
    desc  = weather_desc(sky, pty)
    cloth = clothing_rec(temp, has_rain, high_wind)

    return (
        f"📍 {city_name}  {emoji} {desc}\n"
        f"🌡️ {temp:.0f}°C  최고 {tmx} / 최저 {tmn}°C\n"
        f"💧 습도 {reh}%  💨 풍속 {wsd}km/h\n"
        f"👗 {cloth}"
    )


# ── 전체 메시지 조립 ──────────────────────────────────────
def build_message(city_weathers: list[tuple[str, dict]]) -> str:
    now      = kst_now()
    date_str = f"{now.month}월 {now.day}일"

    sections = []
    for city_name, weather in city_weathers:
        sections.append(city_section(city_name, weather))

    body = "\n\n".join(sections)
    return f"🌅 오늘의 날씨 알림 ({date_str})\n\n{body}\n\n좋은 하루 되세요! ☀️"


# ── Kakao 토큰 갱신 ──────────────────────────────────────
def refresh_access_token() -> str:
    resp = requests.post(
        "https://kauth.kakao.com/oauth/token",
        data={
            "grant_type":    "refresh_token",
            "client_id":     KAKAO_REST_API_KEY,
            "refresh_token": KAKAO_REFRESH_TOKEN,
        },
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


# ── 카카오톡 나에게 보내기 ────────────────────────────────
def send_kakao_memo(access_token: str, message: str) -> None:
    template = {
        "object_type": "text",
        "text":        message,
        "link":        {"web_url": "", "mobile_web_url": ""},
    }
    resp = requests.post(
        "https://kapi.kakao.com/v2/api/talk/memo/default/send",
        headers={"Authorization": f"Bearer {access_token}"},
        data={"template_object": json.dumps(template, ensure_ascii=False)},
        timeout=10,
    )
    resp.raise_for_status()
    result = resp.json()
    if result.get("result_code") != 0:
        raise RuntimeError(f"KakaoTalk 전송 실패: {result}")


# ── 메인 ─────────────────────────────────────────────────
def main():
    city_weathers = []
    for city in CITIES:
        print(f"🌤️  {city['name']} 날씨 조회 중...")
        weather = fetch_kma_forecast(city["nx"], city["ny"])
        city_weathers.append((city["name"], weather))

    print("📝 메시지 작성 중...")
    message = build_message(city_weathers)
    print("─" * 45)
    print(message)
    print("─" * 45)

    print("🔑 카카오 토큰 갱신 중...")
    access_token = refresh_access_token()

    print("📨 카카오톡 전송 중...")
    send_kakao_memo(access_token, message)
    print("✅ 날씨 알림 발송 완료!")


if __name__ == "__main__":
    main()
