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
