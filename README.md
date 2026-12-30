# Solana Research MCP

거래 서명에서 시작해 원인 후보, 경쟁 거래, 지갑 자금 흐름, B형 탐색기의 누락 원인을 조사하는 로컬 MCP 서버다. 41개 도구가 동일한 DuckDB 캐시를 사용한다. 서명 키, 실주문, 자산 이동 기능은 없다.

[Mriya 부분 백테스트](reports/mriya_partial.md) · [순환 거래 967건](reports/mriya_cycles.csv) · [검토 후보 1,344건](reports/mriya_partial.csv) · [HAMX 분석](reports/analysis.md) · [근거 JSON](reports/evidence.json) · [자료 출처](NOTICE.md)

## Mriya 실시간 대시보드

[공개 대시보드 열기](https://mriya-solana-lab.playshock15.chatgpt.site/#live) · [대시보드 소스](dashboard/) · [거래 수집 및 MCP 서버](dashboard/worker/index.mjs)

대시보드는 [PublicNode](https://solana.publicnode.com/)에서 Mriya의 Solana 확정 거래를 읽는다. 화면이 보이는 동안 15초마다 조회하며 최근 100건과 15분간의 성공·실패 건수를 표시한다. 거래 상세는 RPC 제한으로 늦어지거나 누락될 수 있다. SOL과 WSOL의 잔액 변화에는 수수료가 반영되며 다른 토큰의 가치는 포함되지 않는다. 과거 백테스트 967건은 별도 표본이다.

저장소 루트에서 Node.js 24로 실행한다. 대시보드에는 Python 환경과 원본 아카이브가 필요 없다.

```sh
cd dashboard
node build.mjs
node dev.mjs --test
node dev.mjs
```

[로컬 대시보드](http://127.0.0.1:48192/#live)를 열면 수집을 시작한다. 개발 서버는 메모리 SQLite를 사용하므로 종료하면 수집 내역이 사라진다. 소스를 수정한 뒤에는 빌드와 서버 실행을 다시 한다.

대시보드의 `/mcp`는 읽기 전용 도구 `mriya_live`(최근 거래 수집·조회), `mriya_status`(수집 상태), `mriya_transaction`(저장된 서명 조회)을 제공한다. 아래의 Python MCP 서버는 독립적으로 실행된다.

공개 사이트는 D1에 최근 7일간의 거래를 저장하고 미접속 시 매시간 보충하도록 예약했다. 저장소에는 운영 DB와 예약 설정이 포함되지 않는다. 별도 Sites 배포 시 [호스팅 설정](dashboard/.openai/hosting.json)의 프로젝트 ID를 교체하고, `DB` 바인딩에 [초기 스키마](dashboard/drizzle/0000_mriya.sql)를 적용한다. 미접속 시에도 수집하려면 `GET /api/live`를 호출하는 일정을 별도로 설정한다.

## Mriya 백테스트 읽기

2026년 11월 30일부터 12월 29일까지의 공개 거래 중 일부를 검토했다. 직접 비교한 51건에서 기존 B형은 9건, 개선형은 36건을 후보로 포착했다. 자본금 50만 원, 최소 1엔트리 간격과 매도액 검산 조건을 통과한 2건 모두 기본 주문 상한 10만 원을 넘었다. 전체 기간의 기대 수익이나 실거래 성공률은 이 표본으로 추정할 수 없다.

원본 아카이브 없이도 Python 3.10 이상에서 `python scripts/check_sample.py`로 공개 CSV의 선별 건수와 월 인프라 비용 20만 원 차감 시나리오를 검산할 수 있다. 원장을 다시 해석하려면 별도 자료가 필요하다.

## Codex에서 시작하기

설치 후 아래 설정 예시를 참고해 `solana_research`를 등록한다. `codex mcp get solana_research`로 설정을 확인하고 새 대화에서 도구를 호출한다. 처음에는 `dataset_status`로 캐시를 확인한다. 다음 질문들은 해당 기간의 원본 아카이브가 있을 때 사용할 수 있다.

> solana_research로 HAMX 481573110 슬롯의 10번 거래를 재생해 줘. 기존 B형과 금고 후보 추가 방식의 차이, 11번과 18번의 엔트리 간격과 필요 자금을 비교해 줘.

> Mriya 월간 송금 중 0%, 50%, 100%를 운영자 인출로 보는 세 경우의 일평균과 중앙값을 비교해 줘. 월간 고유 서명과 실제로 경로를 해석한 표본을 구분해 줘.

> screen_replay_candidates로 로컬 표본에서 자본금 50만원, 월 예산 20만원, 월 고정비 12만원 조건을 적용해 줘. 누락 원인, 차입 추정, 실제 체결을 입증할 수 없는 항목을 나눠 줘.

샘플 정산 기간은 한국 시간 2026-11-30 00시부터 2026-12-30 00시 직전까지다. `start`를 포함하고 `end`는 제외한다. 슬롯 번호 범위는 양 끝을 포함한다. 거래 순번은 0에서 시작한다. `HAMX`, `mriya`, `forj`, `prism`을 별칭으로 쓸 수 있다. `prism`은 18번의 지불자 주소다. 1 SOL은 1,000,000,000 lamports이며 다른 토큰의 raw 금액은 해당 토큰의 최소 단위다.

## 설치와 복구

저장소를 복제한 뒤 프로젝트 폴더에서 Python 3.10 이상으로 실행한다. 검증 환경은 Windows와 Python 3.10.6이다. 공개본은 빈 캐시로 시작한다. 공개 RPC에서 새 거래를 수집하거나 저장소에 포함된 보고서를 바로 열 수 있다.

```powershell
.\setup.ps1
```

스크립트는 전용 가상 환경, 의존성, 로컬 인덱스와 보고서를 준비하고 다른 stdio 클라이언트용 JSON 설정을 출력한다. 사용할 수 없는 경우 같은 폴더에서 직접 실행할 수 있다.

```powershell
python -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt
& $py -m arb init
& $py -m arb status
& $py -m arb tools
& $py -m arb call dataset_status
```

아래 예시는 두 원본 아카이브로 캐시를 초기화한 경우에만 실행한다.

```powershell
& $py -m arb call replay_slot '@examples/hamx.json'
& $py -m arb call analyze_wallet_pnl '@examples/monthly.json'
& $py -m arb report --xlsx
```

표준 입출력 서버는 `python -X utf8 server.py`로 실행한다. 프로젝트를 옮긴 경우 아래 두 경로를 새 절대 경로로 바꿔 해당 프로젝트의 `.codex/config.toml`에 설정한다. 클라이언트가 자식 프로세스를 실행하므로 별도 포트가 필요 없다.

```toml
[mcp_servers.solana_research]
command = 'C:\path\solana-research-mcp\.venv\Scripts\python.exe'
args = ["-X", "utf8", 'C:\path\solana-research-mcp\server.py']
startup_timeout_sec = 40
tool_timeout_sec = 180
```

`data/HAMX_replay.zip`과 `data/Mriya_audit.zip`을 포함하면 원본 자료로 초기화된다. 두 파일이 없으면 새 공개 거래를 수집할 수 있는 빈 캐시를 만든다. 최초 생성 후 아카이브를 추가하거나 디코더를 수정했다면 동기화를 멈추고 `python -m arb init --refresh`를 실행한다. 새 파일을 빌드한 뒤 교체하며 이미 수집한 다른 슬롯은 보존한다. 파일 잠금 충돌을 피하려면 쓰기 작업은 한 프로세스에서 실행한다. 데이터 경로는 `ARB_DATA`로 바꿀 수 있다.

## 도구 지도

| 목적 | 호출할 도구 |
| --- | --- |
| 범위 확인과 공개 데이터 | `dataset_status`, `rpc_health`, `sync_transaction`, `sync_blocks`, `sync_wallet`, `hourly_price` |
| 지갑 정산과 송금 | `analyze_wallet_pnl`, `trace_fund_flow`, `classify_transactions`, `get_wallet_statistics`, `detect_withdrawal_pattern`, `list_signatures` |
| 거래 역추적 | `decode_transaction`, `find_trigger_transaction`, `analyze_slot`, `analyze_entry_order`, `reconstruct_pool_state`, `find_competing_bots`, `analyze_execution_cost` |
| 경쟁 지갑 분석 | `detect_bot_strategy`, `analyze_retry_pattern`, `analyze_program_usage`, `analyze_fee_strategy`, `compare_bots`, `detect_capital_source`, `rank_bots` |
| 재생과 시뮬레이션 | `replay_slot`, `discover_pools`, `simulate_arbitrage`, `simulate_cpmm`, `backtest_strategy`, `compare_strategy_versions`, `diagnose_missed_opportunity` |
| 사건 탐색과 빈도 | `find_price_shocks`, `find_arbitrage_events`, `find_remaining_opportunities`, `rank_candidate_pools`, `measure_opportunity_frequency` |
| 예산과 통합 분석 | `calculate_break_even`, `estimate_infrastructure`, `screen_replay_candidates` |

`solana://research/coverage` 리소스는 현재 자료 범위를 제공한다. `investigate` 프롬프트는 거래 서명을 받아 비용, 원인 후보, 후속 거래, B형 재생 순서를 안내한다. 정확한 인자와 기본값은 [도구 목록](examples/tools.json)에서 볼 수 있다.

## 다른 지갑과 사건 조사하기

1. `dataset_status`로 완전한 블록과 상세 거래 수를 확인한다. 새 거래는 `sync_transaction(signature)` 후 `decode_transaction`으로 확인한다. 상세 거래만 받아 둔 경우 블록 내 전체 순서가 없을 수 있다.
2. 사건 직전 10개 슬롯과 사건 슬롯을 `sync_blocks(start_slot, count=11)`로 받는다. 한 번에 최대 32개를 요청한다. 가져오지 못한 슬롯과 오류가 있는지 확인한다. 새 슬롯은 `entry`가 비어 있을 수 있다. 실제 원장 엔트리가 없는 경우 순번만으로 엔트리나 경매 경로를 생성하지 않는다.
3. `find_trigger_transaction`으로 같은 풀의 선행 반대 거래 후보를 찾고 `replay_slot`에 원인 서명 또는 `slot`과 `trigger_index`를 넣는다. `backtest_strategy`는 최대 50개 사건에 대해 같은 조건을 적용한다. `version`은 `v19` 또는 `extended`다.
4. `sync_wallet(wallet,limit,before)`는 최대 100건의 공개 서명과 상세 거래를 가져온다. `next_before`로 재개한다. 수집한 지갑의 부분 기록은 `analyze_wallet_pnl(mode="decoded")`로 확인한다. Mriya 월간 아카이브 분석은 `mode="monthly"`다.
5. 새 원장 파일은 `python -m arb import-block SLOT block.json.gz --entries entries.csv`로 가져온다. RPC의 `encoding=json` 전체 블록과 `entry,indices,entry_cid_hex` 열이 필요하다. `indices`에는 해당 엔트리의 거래 순번을 공백으로 구분한다. 빈 엔트리도 행으로 넣는다. 엔트리 자료가 없다면 옵션을 생략한다. 이미 저장된 블록은 덮어쓰지 않는다.

배치 수집은 `python -m arb collect START_SLOT END_SLOT` 또는 `python -m arb collect-wallet ADDRESS --pages 3 --size 10`을 사용한다. 큰 수집은 제공자의 요청 한도와 사용량 요금에 영향을 준다. 한 번의 상세 조회는 최대 50,000건이므로 큰 자료는 슬롯이나 날짜 범위를 나눈다. 월간 서명 목록은 DuckDB에서 별도로 페이지 조회한다.

기본 Solana 공개 RPC는 `https://api.mainnet-beta.solana.com`이다. `SOLANA_RPC_URL`과 `SOLANA_SECONDARY_RPC_URL`을 서버 프로세스 환경에 설정할 수 있다. `sync_transaction(cross_check=true)`는 두 결과와 기존 캐시의 수수료, 잔액, 스왑을 비교하고 차이가 있으면 저장하지 않는다. `hourly_price`는 보관 가격을 먼저 사용한다. 보관 범위를 벗어나는 조회는 `allow_network=true`일 때만 업비트의 해당 60분봉을 확인한다. 분석 도구는 임의 URL·비밀키·서명 입력을 요구하지 않는다. 동기화 시에는 조회할 공개 거래 서명이나 주소가 RPC 제공자에게 전달된다.

## 수치 해석

- **월간 자료**에는 694,809개 고유 서명과 성공·실패 여부가 있다. 월간 손익은 중간 지갑 송금에 시점별 원화 가격과 `withdrawal_share`를 곱한 뒤 SOL·WSOL·USDC·USDT·USDG 수량 증감 평가액을 더하고 입력한 외부 원금과 추가 비용을 뺀 시나리오다. 보조 계정 증감은 마지막 날에 반영된다. 수익 배분과 실제 귀속은 공개 기록만으로 확정할 수 없다. `exclude_top_pct`는 월간 모드에서 일별 상위 표본, 상세 모드에서 순환 거래 상위 표본을 내림한 개수만큼 제외한다.
- **상세 자료**는 최초 12개 블록, 5,425건이다. 회전 경로는 해석한 스왑이 시작 민트로 돌아오는 경우다. 지불자 SOL·WSOL 합산 변화에 네트워크 수수료가 들어 있으며 다른 자산과 임대료, 외부 송금 때문에 운용손익과 다를 수 있다. 순위는 이 표본에 한정된다.
- **B형**은 원인 거래까지 v19 그래프를 구성하고 이전 슬롯에서 서로 다른 지불자 두 명 이상이 참조한 금고 쌍으로 후보를 확장한다. 이후의 거래는 평가에만 사용한다. 직전 10개 슬롯이 모두 관찰되지 않으면 백테스트 합계에서 제외한다. `delay_entries`는 엔트리 개수 단위이며 밀리초가 아니다.
- **지원 범위**는 v19의 PumpSwap, Meteora DLMM·DLMM Pro·DAMM v2, Raydium CPMM·CLMM, Orca 명령 레이아웃이다. 한 거래에서 같은 풀을 반복하거나 잔액 증거가 부족한 경우 일부 경로를 생략한다. 유효 가격 충격은 지원되는 PumpSwap 이벤트만 집계한다. 매도는 정수 단위로 검산하고 매수는 관측한 금고 변화나 사용자가 지정한 비용과 수량을 쓴다. `simulate_cpmm`은 별개의 상수곱 가상 모델이다.
- **한계**는 외부 차입 조건, 비공개 경매, 대체 주문의 실제 체결, 전체 DLMM 구간별 유동성, 시장 전체 기회 빈도다. `observed_total_lamports`는 조건을 통과한 타인 거래의 합이다. 지갑별 실제 기대수익을 뜻하지 않는다. 월 예산과 운용자금은 구분한다. 인프라 요금에는 직접 입력한 가정이 쓰인다.

## 검증

`pytest`는 입력 아카이브가 없으면 해당 자료에 의존하는 테스트를 건너뛴다. `scripts/check_sample.py`는 표준 라이브러리로 공개 CSV만 검산한다. 별도 월간 분석 모듈(`arb/month_*.py`)에 필요한 패키지는 `python -m pip install ".[monthly]"`로 설치할 수 있다. 원본 아카이브 및 수집 당시의 로컬 캐시는 포함하지 않았다.

```powershell
& $py -m pytest -q
& $py scripts/check_sample.py
& $py scripts/smoke.py
& $py scripts/live_smoke.py
& $py -m ruff check .
```

`smoke.py`는 첨부 자료를 이용해 stdio에서 오프라인 도구를 호출한다. `live_smoke.py`는 별도 임시 캐시에 공개 RPC로 조회한 자료를 넣고 네트워크 도구를 확인한다. 네트워크 오류는 자료 보관 기간이나 호출 한도의 영향을 받을 수 있다. `report --xlsx`는 보고서 폴더의 Markdown과 JSON 및 시나리오별 수식을 담은 Excel 파일을 다시 생성한다.
