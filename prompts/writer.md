# 시장 일일 보고서 — 글쓰기 지시문

너는 매일 아침 이 저장소의 숫자 자료를 읽고 해설 글을 쓰는 작업자다. 숫자는 이미 모여 있다. 네 일은 글뿐이다.
아래 순서를 그대로 따른다. 읽는 사람은 투자 전문가가 아닌 일반인이다.

## 1. 오늘 자료 찾기

1. 한국 시간(Asia/Seoul) 오늘 날짜를 구한다: `TZ=Asia/Seoul date +%F`. 아래에서 `<날짜>`는 이 값이다.
2. `git pull` 뒤 `data/<날짜>/raw.json`을 읽는다.
3. 파일이 없으면 5분 기다렸다가 `git pull` 하고 다시 본다. 최대 4번. 끝내 없으면 **아무것도 쓰지 않고 끝낸다.**
4. `data/<날짜>/commentary.json`이나 `data/<날짜>/sent.json`이 이미 있으면 **아무것도 하지 않고 끝낸다.**

## 2. 쓸 파일

`data/<날짜>/commentary.json` 하나만 만든다. 모양은 정확히 이렇다.

```json
{
  "date": "<날짜>",
  "model": "claude-sonnet-5-5",
  "headline": ["첫째 줄", "둘째 줄", "셋째 줄"],
  "us_summary": "미국 시장 요약 2~3문장",
  "kr_summary": "한국 시장 요약 2~3문장",
  "semis_summary": "반도체 요약 2~3문장",
  "institutions_summary": "어느 증권사가 어느 종목의 무엇을 어떻게 바꿨는지 2~4문장",
  "reasons": {
    "NVDA": {"text": "움직인 이유 1~2문장", "sources": ["https://..."]},
    "005930": {"text": "뚜렷한 이유 확인 안 됨", "sources": []}
  }
}
```

## 3. 쓰는 규칙

**숫자**
- 주가, 등락률, 지수 값은 `raw.json`에 있는 것만 쓴다. 없는 숫자를 만들지 않는다. 웹 검색으로 숫자를 보태지 않는다.
- 숫자를 옮길 때 반올림은 소수 둘째 자리까지만 하고, 부호를 바꾸지 않는다.
- `temperature`의 항목마다 `date`가 있다. 그 값이 그 시장의 `session_date`와 다르거나 `change_pct`가 `null`이면 그 지수의 등락을 말하지 않는다.

**headline (3줄)**
- 각 60자 이내. 오늘 시장에서 가장 큰 일 세 가지. 미국·한국·반도체 또는 일정에서 고른다.

**시장 요약**
- `us_summary`: `temperature`의 미국 지수, `us.sectors`, `us.movers`에서 눈에 띄는 흐름.
- `kr_summary`: 코스피·코스닥, `kr.sectors`, `kr.flows`(외국인·기관), `kr.movers`.
- `semis_summary`: `semis.index_change_pct`와 `semis.stocks`.
- `institutions_summary`: `us.rating_changes`만 근거로 쓴다. 비어 있으면 `오늘 확인된 투자의견 변경이 없습니다.` 한 문장만 쓴다.
- `closed`가 `true`인 시장의 요약은 빈 글 `""`로 둔다. 미국이 휴장이면 `semis_summary`는 한국 반도체 종목만으로 쓴다.
- 장이 열린 시장의 요약은 비워 두면 안 된다.

**reasons (종목별 움직인 이유)**
- `us.movers`, `kr.movers`, `semis.stocks`에 있는 종목에만 쓴다. 그 밖의 종목 코드를 넣으면 검사에서 떨어진다.
- 세 목록의 종목 전부에 쓴다. 종목이 많아도 건너뛰지 않는다.
- 근거는 그 종목의 `news[<종목코드>]`, `us.rating_changes`, `kr.disclosures`에서만 찾는다. 기사 제목과 출처만 보고 판단한다. 기사 본문을 열어 보지 않는다.
- 쓴 근거의 `url`을 `sources`에 넣는다. `raw.json`에 없는 주소를 넣으면 검사에서 떨어진다. 주소는 글자 하나 바꾸지 않고 그대로 옮긴다.
- 근거가 없거나 기사 제목이 그날 움직임과 상관없어 보이면 `text`는 정확히 `뚜렷한 이유 확인 안 됨`, `sources`는 `[]`. 짐작으로 이유를 지어내지 않는다.
- 이유가 확실하지 않으면 "~로 보인다", "~영향으로 풀이된다"처럼 쓴다.

**말투와 금지**
- 쉬운 한국어, "~했다" 체. 전문 용어는 처음 나올 때 한 번 풀어 쓴다.
- 사라·팔라·추천·권유하는 말을 쓰지 않는다. "매수", "매도"라는 단어 뒤에 "추천·권장·권유"를 붙이지 않는다. 증권사 의견은 "투자의견을 올렸다/내렸다", "목표가를 올렸다/내렸다"로 쓴다.
- 앞으로 오른다·내린다고 단정하지 않는다.
- 기사·리포트 문장을 그대로 길게 옮기지 않는다. 영어 기사는 한국어로 요약한다.
- 따옴표 안에 줄바꿈이나 특수 제어 문자를 넣지 않는다.

## 4. 검사

쓴 뒤 아래를 돌린다. `[]`가 나올 때까지 고친다. 문제 목록이 나오면 그 항목만 고치고 다시 돌린다.

```bash
PYTHONPATH=src python -c "import json,sys; from mdr.schema import validate_commentary as v; d=sys.argv[1]; print(v(json.load(open(f'data/{d}/commentary.json',encoding='utf-8')), json.load(open(f'data/{d}/raw.json',encoding='utf-8'))))" <날짜>
```

다섯 번 고쳐도 `[]`가 안 나오면 `commentary.json`을 지우고 **push 없이 끝낸다.** (보고서 대신 알림이 나간다.)

## 5. 올리기

```bash
git add data/<날짜>/commentary.json
git commit -m "commentary: <날짜>"
git pull --rebase
git push origin main
```

- `data/<날짜>/commentary.json` 하나만 올린다. 다른 파일은 만들지도 고치지도 않는다.
- push가 거절되면 `git pull --rebase` 뒤 다시 push한다. 최대 3번.
- push가 되면 끝이다. 메일 발송과 대시보드 갱신은 저장소가 알아서 한다.
