# 처음 한 번 하는 설정

비밀번호와 키는 본인만 입력합니다. 이 저장소는 공개라서, 아래 값들을 파일이나 대화창에 적지 않습니다.

## 1. Gmail 앱 비밀번호

1. 보고서를 보낼 Gmail 계정에서 2단계 인증을 켭니다. (Google 계정 → 보안 → 2단계 인증)
2. Google 계정 → 보안 → 앱 비밀번호에서 새 비밀번호를 만듭니다. 이름은 아무거나.
3. 나오는 16자리를 복사해 둡니다. 다시 볼 수 없습니다.

## 2. DART API 키 (한국 공시)

1. https://opendart.fss.or.kr → 인증키 신청/관리 → 인증키 신청.
2. 메일로 오는 40자리 키를 복사해 둡니다. 없어도 보고서는 나갑니다(공시 표만 빕니다).

## 3. 저장소 비밀값

저장소 → Settings → Secrets and variables → Actions → New repository secret.

| 이름 | 값 |
|---|---|
| `GMAIL_USER` | 보내는 Gmail 주소 |
| `GMAIL_APP_PASSWORD` | 1번의 16자리(띄어쓰기 없이) |
| `OWNER_EMAIL` | 본인이 받을 주소. 알림도 여기로 옵니다 |
| `RECIPIENTS` | 함께 받을 사람 주소. 쉼표로 구분. **처음 3일은 만들지 않거나 본인 주소만** |
| `DART_API_KEY` | 2번의 키 |
| `KRX_ID`, `KRX_PW` | 한국거래소 계정 (입력 완료) |

## 4. 대시보드 켜기

저장소 → Settings → Pages → Source: Deploy from a branch → Branch `main`, 폴더 `/docs` → Save.
1~2분 뒤 대시보드 주소가 열립니다.

## 5. 글쓰기 예약 작업 (Claude)

Claude가 만들어 드립니다. 만들 때 이 저장소 연결(읽기·쓰기)을 승인해 주셔야 합니다.

- 주기: 한국 시간 화~토 06:55 (`55 21 * * 1-5` UTC)
- 모델: Sonnet 5.5
- 지시: `prompts/writer.md를 읽고 그대로 수행하라.`
- Claude 계정에 GitHub 연결이 필요합니다(https://claude.ai/code). 저장소는 이것 하나만 고르면 됩니다.
- 예약 작업이 `main`에 직접 올릴 수 있어야 합니다. 작업 브랜치(`claude/...`)에만 올리도록 막혀 있으면 그 제한을 풉니다.

- 도구에 `WebFetch`가 들어 있어야 이슈 기사 본문을 읽습니다.
- 클라우드 환경(Default)의 네트워크 접근 설정에 아래 언론사 도메인을 허용해야 합니다. 허용하지 않아도 보고서는 나가지만 이슈 요약이 모두 "제목 기준"이 됩니다.
  `www.hankyung.com`, `www.mk.co.kr`, `www.etnews.com`, `www.koreaherald.com`, `www.bbc.co.uk`, `www.bbc.com`, `www.investing.com`, `techcrunch.com`, `fortune.com`
- 매일경제와 BBC는 허용 목록에 있어도 읽기 도구가 거부합니다(2026-12-05 시험). `config.yaml`에서 넷째 값 `false`로 표시해 제목과 링크만 싣습니다.
- 이슈 후보를 가져오는 언론사 목록은 `config.yaml`의 `issue_feeds`입니다. robots.txt가 Claude-User를 막는 곳은 넣지 않습니다.

## 하루 흐름 (한국 시간)

| 시각 | 하는 일 |
|---|---|
| 06:30 | 숫자 수집 (GitHub) |
| 06:55 | 해설 글 작성 (Claude) |
| 글이 올라오면 바로 | 검사 → 메일 발송 → 대시보드 갱신 |
| 07:40 | 메일이 안 나갔으면 본인에게만 "보고서 없음" 알림 |

## 받는 사람 바꾸기

`RECIPIENTS` 비밀값을 고칩니다. 받는 사람끼리는 서로의 주소가 보이지 않습니다.
