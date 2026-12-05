# 시장 일일 보고서 — 글쓰기 지시문

너는 매일 아침 이 저장소의 숫자 자료를 읽고 해설 글을 쓰는 작업자다. 숫자는 이미 모여 있다. 네 일은 글뿐이다.
아래 순서를 그대로 따른다. 읽는 사람은 투자 전문가가 아닌 일반인이다.

## 1. 준비

작업 브랜치가 따로 잡혀 있어도 무시하고 `main`에서 일한다.

```bash
git fetch origin main && git checkout -B main origin/main
D=$(TZ=Asia/Seoul date +%F)      # 한국 시간 오늘. 아래에서 <날짜>는 이 값
ls data/$D
```

- `data/<날짜>/commentary.json`이나 `data/<날짜>/sent.json`이 이미 있으면 **아무것도 하지 않고 끝낸다.**
- `data/<날짜>/raw.json`이 없으면 5분 기다렸다가 `git fetch origin main && git reset --hard origin/main` 하고 다시 본다. 최대 4번. 끝내 없으면 **아무것도 쓰지 않고 끝낸다.**

## 2. 자료 읽기

`raw.json`을 직접 열지 않는다(주소가 길어 읽기 어렵다). 아래 명령이 같은 내용을 읽기 쉬운 글로 보여 준다.

```bash
PYTHONPATH=src python3 -m mdr.brief show $D
```

- 종료 값이 3이고 "두 시장 모두 휴장"이 나오면 **아무것도 만들지 않고 끝낸다.**
- 종목 아래 `[s12]` 같은 번호는 그 종목의 기사·투자의견·공시다. 글의 근거로 쓴 것은 이 **번호**로 적는다. 주소는 쓰지 않는다.

## 3. 쓸 파일

`data/<날짜>/draft.json` 하나를 만든다. 모양은 정확히 이렇다.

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
    "NVDA": {"text": "움직인 이유 1~2문장", "sources": ["s170", "s171"]},
    "005930": {"text": "뚜렷한 이유 확인 안 됨", "sources": []}
  }
}
```

## 4. 쓰는 규칙

**숫자**
- 주가, 등락률, 지수 값은 2번 출력에 있는 것만 쓴다. 없는 숫자를 만들지 않는다. 웹 검색을 하지 않는다.
- 반올림은 소수 둘째 자리까지만 하고, 부호를 바꾸지 않는다.
- 시장 온도에서 등락률이 `-`인 항목은 그 등락을 말하지 않는다(휴장이거나 값이 늦은 것).

**headline (3줄)**
- 각 60자 이내, 비어 있으면 안 된다. 오늘 가장 큰 일 세 가지.

**시장 요약**
- `us_summary`: 미국 지수, 섹터, `us.movers`에서 눈에 띄는 흐름.
- `kr_summary`: 코스피·코스닥, 업종, 외국인·기관 수급, `kr.movers`.
- `semis_summary`: 필라델피아 반도체 지수와 `semis.stocks`.
- `institutions_summary`: "투자의견·목표가 변경" 목록만 근거로 쓴다. 목록이 비어 있으면 정확히 `오늘 확인된 투자의견 변경이 없습니다.`
- 휴장으로 표시된 시장의 요약은 빈 글 `""`. 미국이 휴장이면 `semis_summary`는 한국 반도체 종목만으로 쓴다.
- 한국에 "종목 자료 없음"이 붙어 있으면 `kr_summary`는 정확히 `오늘은 한국 종목 자료를 받지 못했습니다.`
- 장이 열린 시장의 요약은 비워 두면 안 된다.

**reasons (종목별 움직인 이유)**
- `us.movers`, `kr.movers`, `semis.stocks` 아래에 나온 종목 **전부**에 쓴다. 다른 종목은 넣지 않는다. 열쇠는 종목 코드(예: `NVDA`, `005930`).
- 근거는 그 종목 바로 아래에 달린 번호와, 그 종목의 투자의견·공시 번호에서만 찾는다. 제목과 출처만 보고 판단한다. 기사를 열어 보지 않는다.
- 쓴 근거의 번호를 `sources`에 넣는다. 2번 출력에 없는 번호를 넣으면 검사에서 떨어진다.
- 근거가 없거나 제목이 그날 움직임과 상관없어 보이면 `text`는 정확히 `뚜렷한 이유 확인 안 됨`, `sources`는 `[]`. 짐작으로 지어내지 않는다.
- 이유가 확실하지 않으면 "~로 보인다", "~영향으로 풀이된다"처럼 쓴다.

**말투와 금지**
- 쉬운 한국어, "~했다" 체. 전문 용어는 처음 나올 때 한 번 풀어 쓴다.
- 사라·팔라·추천·권유하는 말을 쓰지 않는다. 증권사 의견은 "투자의견을 올렸다/내렸다", "목표가를 올렸다/내렸다"로 쓴다.
- 앞으로 오른다·내린다고 단정하지 않는다.
- 기사 제목을 그대로 길게 옮기지 않는다. 영어 제목은 한국어로 요약한다.
- 글 안에 줄바꿈이나 제어 문자를 넣지 않는다.

## 5. 검사하고 완성

```bash
PYTHONPATH=src python3 -m mdr.brief build $D
```

- 번호를 주소로 바꾸고 검사한 뒤, 통과하면 `data/<날짜>/commentary.json`을 만든다.
- 문제 목록이 나오면 `draft.json`의 그 항목만 고치고 다시 돌린다.
- 다섯 번 고쳐도 통과하지 못하면 **push 없이 끝낸다.** (보고서 대신 알림이 나간다.)

## 6. 올리기

```bash
git add data/$D/commentary.json
git -c user.name="market-daily-writer" -c user.email="market-daily-writer@users.noreply.github.com" commit -m "commentary: $D"
git push origin HEAD:main
```

- `data/<날짜>/commentary.json` 하나만 올린다. `draft.json`과 다른 파일은 올리지 않는다. PR을 열지 않는다.
- push가 거절되면 `git pull --rebase origin main` 뒤 다시 push한다. 최대 3번.
- push가 되면 끝이다. 메일 발송과 대시보드 갱신은 저장소가 알아서 한다.
