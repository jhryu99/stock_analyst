# Personal Market Intelligence — GitHub Pages + Gemini Agents

개인 투자자를 위한 일일 주식·시황 분석 웹사이트의 MVP입니다. 별도 회원가입/SNS 연동 없이 정적 웹사이트로 운영하며, GitHub Actions가 평일 오전 07:10(Asia/Seoul)에 데이터 수집과 AI 리포트 생성을 실행합니다.

## 1. 전체 흐름

```text
GitHub Actions schedule / manual run
             |
             v
Agent 0: Orchestrator / monitoring
             |
   +---------+---------+----------------+
   |                   |                |
Agent 1               Agent 2        Market data
News + OpenDART       broker reports Yahoo Finance (indicative)
   |                   |                |
   +-------------------+----------------+
                       v
              Agent 3: curate / deduplicate
                       v
              Agent 4: evidence verification
                       v
              Agent 5: daily report generation
                       v
              Agent 6: publish JSON to site/data
                       v
              GitHub Pages deployment
```

## 2. 준비물

- GitHub 계정
- Google AI Studio Gemini API key: https://aistudio.google.com/app/apikey
- (선택) OpenDART 인증키: https://opendart.fss.or.kr/
- (선택) NAVER Search API Client ID / Client Secret: https://developers.naver.com/

Gemini API 무료 사용량·사용 가능 모델·요금은 모델과 계정별로 달라질 수 있습니다. AI Studio에서 현재 사용 가능한 모델 ID를 확인하고 `GEMINI_MODEL`에 넣으십시오.

## 3. GitHub에 올리고 Pages 배포하기

1. GitHub에서 새 저장소를 만듭니다. 공개 저장소로 만드는 경우 사이트와 게시 데이터가 누구에게나 공개된다는 점을 이해하고 진행하십시오.
2. 이 프로젝트 파일 전체를 저장소 루트에 업로드합니다.
3. 저장소 `Settings → Pages → Build and deployment → Source`에서 `GitHub Actions`를 선택합니다.
4. `Settings → Secrets and variables → Actions → New repository secret`에서 아래 값을 등록합니다.
   - `GEMINI_API_KEY` (필수)
   - `DART_API_KEY` (권장)
   - `NAVER_CLIENT_ID` (선택)
   - `NAVER_CLIENT_SECRET` (선택)
5. `Settings → Secrets and variables → Actions → Variables`에 `GEMINI_MODEL` 변수를 만들고 AI Studio에서 사용 가능한 모델 ID를 입력합니다. 비워 두면 코드 기본값 `gemini-4-hydrogen`을 사용합니다. 선택적으로 `GEMINI_VERIFY_MODEL` 변수에 검증용 별도 모델 ID를 지정할 수 있습니다.
6. 저장소 `Actions` 탭에서 `Daily market intelligence`를 선택하고 `Run workflow`를 실행합니다.
7. 완료되면 `Settings → Pages`에 표시된 URL에서 대시보드를 확인합니다.

`.env` 파일이나 API 키를 코드/프론트엔드에 직접 넣지 마십시오. 브라우저에 전달되는 `site/data/latest.json`에는 비밀키가 포함되지 않도록 되어 있습니다.

## 4. 로컬 테스트

Python 3.11 이상을 권장합니다.

```bash
python -m venv .venv
# Windows PowerShell
.venv\\Scripts\\Activate.ps1
# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
# .env.example을 .env로 복사하고 API 키를 입력합니다. .env는 Git에 올라가지 않습니다.
python -m src.pipeline
```

## 5. 데이터 소스와 설정

- 뉴스: NAVER Search API 인증정보가 있으면 네이버 뉴스 검색 API를 사용합니다. 키가 없으면 Google News RSS 검색으로 대체합니다.
- 공시: OpenDART `list.json`으로 최근 3일 공시 목록을 수집합니다.
- 증권사 리포트: `config.yaml`의 `broker_reports.rss_feeds`에 공개 RSS 주소를 직접 추가합니다. RSS에 PDF 링크가 있으면 직접 접근 가능한 PDF의 텍스트를 분석 입력에 한해 추출합니다. 사이트에 PDF 원문을 재게시하지 않습니다.
- 시장 지표/관심 종목: `config.yaml`의 `market.symbols`와 `watchlist`를 수정합니다. 현재 구현은 Yahoo Finance 차트 엔드포인트를 이용한 참고용 시세이며 거래소 공식·실시간 시세로 간주하면 안 됩니다.

증권사 리포트의 공개 열람과 재배포 권한은 별개입니다. 로그인이나 유료 구독으로만 접근 가능한 자료를 우회하지 말고, 각 제공자의 이용약관 및 저작권 조건을 확인하십시오.

## 6. 7개 Agent의 역할

| Agent | 역할 | 결과 |
|---|---|---|
| 0 | 실행 순서, 오류, 수집 건수 모니터링 | `agent_status` |
| 1 | 뉴스·공시 수집 | news / filings |
| 2 | 공개 증권사 리포트 RSS/PDF 메타데이터 수집 | broker_reports |
| 3 | 중복 제거, 주장 분리, 자료 간 상충점 정리 | claims |
| 4 | 원천 evidence ID 대조, 사실 검증 및 보류 판정 | verifications |
| 5 | 검증 완료 주장 중심으로 일일 리포트 작성 | report |
| 6 | JSON 생성 및 GitHub Pages 게시 | `site/data/latest.json` |

중요: Agent 3와 Agent 4가 모두 같은 LLM을 쓰는 것만으로 독립 검증이 되지는 않습니다. 그래서 코드에서 Agent 4 결과를 다시 검증합니다. 검증 완료는 OpenDART 1차 출처 또는 서로 다른 2개 발행처의 근거가 있을 때만 허용하고, 그렇지 않으면 `review_required`로 낮춥니다. 실제 투자 전 원문을 다시 확인해야 합니다.

## 7. 개인 전용 접근에 관한 주의

일반 GitHub Pages는 웹사이트가 인터넷에 공개됩니다. 소스 저장소를 Private으로 바꿔도 Pages 사이트는 기본적으로 공개이며, GitHub Pages 자체 비공개 게시 접근제어는 GitHub Enterprise Cloud 기능입니다. 따라서 이 무료 MVP에는 개인 자산/보유수량/매매내역/API 키 등 민감정보를 넣지 마십시오.

사이트 접근을 정말 본인으로 제한해야 한다면 GitHub를 코드 저장소·자동화에 사용하고, Cloudflare Pages + Cloudflare Access 등 인증 게이트가 가능한 호스팅 구조로 바꾸는 것을 권장합니다. 단순히 프런트엔드에 비밀번호 입력창을 넣는 방식은 보안 통제가 아닙니다.

## 8. 운영상 한계 및 다음 개선 단계

- GitHub Actions의 예약 실행은 서버 부하 등에 따라 지연될 수 있습니다. 정확히 오전 7시 정각에 실행되는 보장은 없습니다.
- 주말·한국 공휴일 처리, 거래소 휴장일 캘린더, 실적발표 캘린더는 아직 구현하지 않았습니다.
- Yahoo Finance 데이터는 공식 KRX/KIS 데이터로 대체하고, 원천·수집 시각·지연 여부를 저장하는 것이 운영 버전의 다음 단계입니다.
- 증권사 리포트는 증권사별 공식 자료실 구조가 달라 수집 어댑터를 공급자별로 추가해야 합니다. 모든 증권사의 리포트가 공통 RSS/API로 제공되는 것은 아닙니다.
- 다음 확장: 기업별 실적 추정치 비교, 목표주가 변경 이력, 포트폴리오/손익(비공개 데이터 저장소 필요), 종목별 이벤트 캘린더, 과거 리포트 아카이브, 이메일 알림.

## 9. 면책

이 프로젝트는 교육·개인 리서치용 소프트웨어 예시입니다. AI 생성 내용은 투자자문이 아니며, 수집 데이터 오류·누락·시차·모델 환각이 발생할 수 있습니다. 투자 결정을 내리기 전 거래소·금융감독원·기업 공시·원문 리포트를 확인하십시오.


## 10. 안드로이드 앱 설치 (PWA)

이 버전은 APK를 별도로 설치하는 방식이 아니라 **PWA(Progressive Web App)** 방식입니다. HTTPS로 배포한 뒤 갤럭시의 Chrome에서 설치하면 홈 화면 아이콘과 독립 실행 화면을 갖춘 앱처럼 사용할 수 있습니다. 웹사이트 업데이트도 새로 배포하면 반영됩니다.

1. 위의 GitHub Pages 배포를 완료합니다.
2. 갤럭시에서 Chrome으로 배포된 `https://<계정>.github.io/<저장소>/` 주소를 엽니다.
3. 메뉴(⋮) → **앱 설치** 또는 **홈 화면에 추가**를 누릅니다. 브라우저 버전에 따라 메뉴 이름은 다를 수 있습니다.
4. 홈 화면의 **주식 인텔리전스** 아이콘을 눌러 실행합니다.

### 관심 종목 기능

- 종목 추가 입력창에 한국 종목은 6자리 코드(예: `005930`), 미국 종목은 티커(예: `NVDA`, `SMH`)를 입력합니다.
- 종목 카드를 누르면 해당 종목의 상세 분석 화면으로 이동합니다.
- 관심목록은 해당 브라우저의 로컬 저장소에 저장됩니다. 브라우저 데이터 삭제 또는 기기 변경 시 목록이 사라질 수 있습니다.
- 상세 화면에는 시세 요약, TradingView 가격 차트, 관련 뉴스·공시·리서치, 손익 계산 영역을 제공합니다. 자료가 수집되지 않은 항목은 임의의 숫자 대신 미제공 상태로 표시합니다.

### 현재 버전의 범위와 제한

- 종목별 가격·뉴스·공시 데이터는 기존 GitHub Actions 분석 파이프라인이 `site/data/latest.json`에 게시한 데이터 범위에서 표시됩니다.
- 새로 추가한 종목의 차트는 TradingView 위젯으로 볼 수 있지만, 해당 종목의 자동 뉴스·공시·AI 분석 수집까지 자동 확장되는 것은 아닙니다. 완전한 종목별 데이터 수집을 위해서는 티커 입력값을 백엔드 파이프라인에 전달하는 서버 측 저장/API 기능을 추가해야 합니다.
- GitHub Pages는 기본적으로 공개 웹사이트입니다. 소스 저장소가 Private이어도 게시된 페이지는 공개될 수 있습니다. 민감한 보유내역·계좌정보를 게시하지 마십시오. 개인 전용 접근제어가 필요하면 Cloudflare Access 등 인증 게이트를 추가해야 합니다.
- 이 프로젝트에서 제공하는 데이터는 참고용이며 거래소 공식 실시간 시세가 아닙니다. 실제 체결가격과 투자 판단은 증권사 및 공식 자료로 확인하십시오.

### APK가 꼭 필요한 경우

현재 산출물은 Android Chrome에서 설치하는 PWA입니다. Play 스토어 또는 APK 파일로 배포하려면 도메인 소유 확인과 Android 패키징(TWA/Android Studio) 단계가 추가로 필요합니다. 이 저장소만으로 서명된 APK가 자동 생성되는 것은 아닙니다.
