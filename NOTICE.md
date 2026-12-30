# 자료와 코드 출처

두 입력 아카이브의 식별값과 사용 범위를 아래에 기록했다. 원본 압축 파일과 로컬 캐시는 공개 저장소에서 제외했다. 월간 표본의 추가 출처는 [Sodae](https://sodae.io/mev/arbitrage), [Old Faithful](https://docs.old-faithful.net/) 및 Solana 공개 RPC다.

| 자료 | SHA-256 | 사용 범위 |
| --- | --- | --- |
| HAMX_replay.zip | 6fc0c4328d1ecf6f82cb9bafce2eef069601d2dcc35505ef735e8d40ab8b497e | 슬롯 481573100~481573111, 거래 순서와 엔트리 대조, v19 알고리즘 |
| Mriya_audit.zip | e0240dcd678289a0df3df791c14082b6a7571b7be372e4956c7ec657e7179c19 | 서명 페이지, 잔액 경계, 송금 대조, 시세, 일별 검산 |

- `arb/v19/feed.py`와 `arb/v19/engine.py`는 HAMX 자료의 `screen/feed.py`, `screen/engine.py`, `screen/config.json`에서 오프라인 부분을 옮기고 패키지 경로와 초기화를 수정했다. 네트워크 스트림 및 사건 후 사전 등록 목록은 제거했다. 시세 및 검색 금액 격자는 원본 재현용이다.
- `arb/decode.py`의 PumpSwap 이벤트 필드, `arb/replay.py`의 정수 수수료와 사전 금고 탐색 기준은 해당 자료의 `pools/replay.py`와 `screen/inventory.py`를 참조했다.
- 월간 보조 계정 조정은 Mriya 자료의 `books22.py` 방식대로 마지막 날에 한 번 반영한다. 거래소 라벨과 중간 주소 송금 매칭은 보관 자료의 분류를 사용한다.
- 초기화 시 두 압축 파일 안의 SHA256SUMS에 기록된 파일을 대조한다. 이 검사는 파일 변경 여부 확인용이다. 첨부 파일 안의 프로그램은 초기화 과정에서 실행하지 않는다.

외부 규격은 [Solana RPC 거래 구조](https://solana.com/docs/rpc/json-structures), [슬롯 조회](https://solana.com/docs/rpc/http/getblock), [주소별 서명 조회](https://solana.com/docs/rpc/http/getsignaturesforaddress), [Yellowstone 원장 구조](https://github.com/rpcpool/yellowstone-faithful/blob/main/ledger.ipldsch), [업비트 분봉](https://docs.upbit.com/kr/reference/list-candles-minutes)에서 확인할 수 있다.
