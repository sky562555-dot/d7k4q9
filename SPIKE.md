# 접속 시험 기록

## 2026-12-05 GitHub 서버(ubuntu-latest)에서 실행

```
KRX 로그인 실패: KRX_ID 또는 KRX_PW 환경 변수가 설정되지 않았습니다.
[pykrx] FAIL: KeyError: "None of [Index(['종가', '시가총액', '거래량', '거래대금'], dtype='object')] are in the [columns]"
[yfinance] OK: tickers=503 with_close=503 ratio=100.00%
[naver_research] FAIL: ImportError: Missing optional dependency 'html5lib'.
```

## 판정

- **yfinance**: 통과. S&P500 503개 모두 종가를 받음. 미국 자료는 계획대로 간다.
- **pykrx**: 실패. 원인은 GitHub 서버 차단이 아니라 pykrx 1.2.10이 한국거래소 로그인(`KRX_ID`, `KRX_PW`)을 요구하는 것이다. 같은 날 한국의 PC에서도 같은 오류가 났다.
- **네이버 증권**: 쓰지 않는다. `https://finance.naver.com/robots.txt`가 `User-agent: * / Disallow: /`로 자동 수집을 전부 금지한다(2026-12-05 확인). 위 ImportError는 표 읽기 도구 문제로, 접속 여부와 무관하다.
  - `events.kr_research()`는 빈 목록만 돌려준다. 한국 목표가 변경 칸은 화면에서 숨긴다.
  - 시가총액 순위·수급도 네이버에서 가져오지 않는다.

## 남은 결정

한국 자료(시총 상위 50, 수급, 업종)를 어떻게 가져올지: 한국거래소 계정으로 pykrx 로그인, 또는 yfinance 가격 + 고정 종목 목록(수급·업종 없음).

## 2026-12-05 한국거래소 계정으로 다시 실행 (GitHub 서버)

```
KRX 로그인 완료.
[pykrx] OK: 2026-12-04 classifications rows=935 cols=['종목명', '업종명', '종가', '대비', '등락률', '시가총액'] index0='095570' | flows rows=888 cols=['종목명', '매도거래량', '매수거래량', '순매수거래량', '매도거래대금', '매수거래대금', '순매수거래대금']
```

- **pykrx + 한국거래소 계정**: 통과. GitHub 서버에서 로그인되고, 열 이름이 `mdr/kr.py`가 쓰는 것과 같다(`종목명`, `업종명`, `등락률`, `시가총액`, `순매수거래대금`).
- pykrx는 로그인할 때 아이디를 화면에 찍는다. GitHub 로그에서는 비밀값이 가려지지만 파일로 저장하면 그대로 남는다. 그래서 시험 결과를 저장소 파일로 남기지 않게 바꿨다.
- 위키의 Nasdaq-100 쪽에는 구성 종목 표가 없다(같은 날 확인). 미국 대상은 S&P500 + `config.yaml`의 `us_extra`다.

## 2026-12-05 GitHub에서 실제 수집 (collect 2회)

- 1회차: 미국 70종목, 한국 64종목(출처 krx), 업종 26개, 수급 4표 각 10종목, 뉴스 370건, raw.json 185KB, 2분 41초.
- 발견: 야후의 코스피·코스닥 지수(`^KS11`, `^KQ11`)가 종목보다 하루 늦었다(지수 12/3, 종목 12/4). 지수는 +3.17%인데 종목은 대부분 하락으로 서로 맞지 않았다.
- 고친 뒤 2회차: 코스피 5241.55(-5.01%), 코스닥 711.39(-5.92%), 모두 12/4 기준. 한국거래소 지수 값으로 대체된 것. 삼성전자 -6.07%, SK하이닉스 -6.28%와 방향이 맞는다.
- 설정의 한국 반도체 5종목(시총 50위 밖인 000990 포함)이 모두 들어왔다.
- 미국 투자의견 변경 0건: 12/4 날짜로 등록된 변경이 대상 종목에 없었다(같은 함수로 12/3은 1건 확인).
- 공시 0건: DART 키 미등록.
- 남은 확인: 사용자가 10개 종목의 종가·등락률을 다른 화면과 눈으로 대조(3일 시험 때).

## 2026-12-05 전체 한 바퀴 시험

- 알림: `check` 를 자료 없는 날짜(12/4)로 실행 → 37초, 본인에게 "보고서 없음" 메일 도착(사용자 확인).
- 예약 작업 `market-daily-writer`(Sonnet 5.5, 화~토 06:55 KST) 생성. 필요한 것 두 가지: Claude 계정의 GitHub 연결, 저장소에 Claude GitHub 앱 설치(없으면 push가 403).
- 1회차: 글은 80초 만에 검사 통과했으나 push 403으로 실패. 앱 설치 뒤 2회차 성공.
- 2회차: 글 push → `publish` 자동 실행 34초 → 메일 1명 발송 → 대시보드에 12/5 보고서 표시(Pages 배포 약 1분 뒤).
- 글: 종목 140개 중 95개에 이유와 출처, 45개는 "뚜렷한 이유 확인 안 됨". 요약의 숫자는 raw와 일치(눈으로 대조).
- 재발행 방지: `publish` 수동 재실행 → 로그 `2026-12-05: already_sent`, sent.json 그대로, 메일 없음.
- 예약 작업의 커밋 작성자는 `Claude <noreply@anthropic.com>`이어야 한다(실행 환경의 훅이 요구).
- 미확인: 구독 사용량이 한 번에 얼마나 줄었는지, 평일 예약 시각의 실제 도착 시각. 3일 시험에서 본다.

## 이슈 탭 사전 시험 (2026-12-05)

- 후보 RSS 27곳의 응답과 robots.txt 확인. Claude-User 허용 + https 링크: 한국경제, 매일경제, 전자신문, Korea Herald, BBC, Investing.com, TechCrunch, Fortune.
  연합뉴스·CNBC·NPR·Ars Technica·Semafor는 Claude-User 차단, MarketWatch는 전체 차단, AP·Guardian·SBS Biz 피드는 403, 야후 파이낸스·서울경제 피드는 404.
- 클라우드 예약 작업에서 WebFetch로 기사 11건 열기: 0건 성공(17초). 8곳은 환경의 네트워크 허용 목록 밖(`getaddrinfo ENOTFOUND`), 매일경제·BBC·조선비즈는 `Claude Code is unable to fetch from …`.
- 실제 피드로 `collect_issues` 실행: 80건(한국경제 24, 전자신문 11, BBC 10, TechCrunch 10, Investing.com 10, Fortune 9, 매일경제 6).
- 허용 목록 추가 뒤 재시험(같은 날): 한국경제·전자신문·Korea Herald·Investing.com·TechCrunch·Fortune 6곳은 본문이 읽힘(19초). 매일경제·BBC는 허용 목록에 있어도 `Claude Code is unable to fetch from …`로 실패 → 이 두 곳 기사는 "제목 기준"으로 나간다. 도메인은 `www`까지 정확히 넣어야 한다(`hankyung.com`만으로는 안 됨).
