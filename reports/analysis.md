# HAMX 거래 재생과 Mriya 월간 대조

사건 직전 4,719건에서 B형은 잔액이 증가했던 매수 풀 3개 중 1개를 찾았다. 금고 후보를 포함하면 3개가 관찰됐다. 사전 포착만으로 체결을 보장할 수 없으며 단일 사건이다.

## 슬롯 481573110의 거래 순서

[원인 후보](https://solscan.io/tx/HXn8QtUYHEgwMnHyq2ZLxACJxshgxP7mWptfuBDdYCVx7C6fiAaU6xg9iqAPVd5MxRLEJ11Y85NHEcLbjXAWhPT)와 [Mriya 거래](https://solscan.io/tx/42FS3eks1d6XTnLAzffEuP4sxEyBMuq6ymA4CGM2aUquMqSU8FiLBaMvroBzmaj6g2WJkfNU6HzUrg5jhA3eKogM)는 같은 엔트리에 기록됐다. PumpSwap 유효 가격은 약 172.20배로 움직였다. 경매 참여나 입찰 기록은 공개 자료로 확정되지 않았다.

| 순번 | 엔트리 | 매수 경로 | 기존 B형 | 금고 포함 | SOL·WSOL 변화량 |
|---:|---:|---|:---:|:---:|---:|
| [11](https://solscan.io/tx/42FS3eks1d6XTnLAzffEuP4sxEyBMuq6ymA4CGM2aUquMqSU8FiLBaMvroBzmaj6g2WJkfNU6HzUrg5jhA3eKogM) | 9 | DLMM | 누락 | 포착 | +476.903791474 |
| [18](https://solscan.io/tx/4D2fqdB5AFuZYXrvopYhQDEhRzyFjK36r3yxcvyZm2B9X466TBamwdMNf5kWJvALqsxRb6BB8yPmyZVsoHJiAMad) | 16 | DLMM Pro | 포착 | 포착 | +208.223727587 |
| [48](https://solscan.io/tx/4nHrAtwQazqkQpHB5KwYbhyGpKqtMVDYMg6Nm6DRwN461q6wiuHS9zARU3fasF8sWJAFW7QtD81fuCbuWbJEoLjq) | 41 | DLMM Pro | 포착 | 포착 | +0.525926605 |
| [51](https://solscan.io/tx/3o7ooZcVXAFuhHdDEPaiaUioSi5S9Q7VPmbbzTe1obQnSUZXN39hoqKFhGcEijURuoqMuinv4xcQjd6FzBVVxW1S) | 44 | DAMM v2 | 누락 | 포착 | +15.909149495 |
| [58](https://solscan.io/tx/4vNyAMmaEN2kRWkoQWwCyxAL8UnXvTrq7oW9PfRS4x1yhwKbgupopJn2j1axhXLz9meS4Rp8kVTeXJheF19Ey1Zy) | 49 | DAMM v2 | 누락 | 포착 | -0.000022384 |
| [61](https://solscan.io/tx/5W5JrcaY2ztWQLBwA7jXT64aaW9UDFZYb6kCPw57ZAW7dZnvQZKKPj6SWu4f9w6GcYPwcGDstFsAzSvHxQhFUND3) | 52 | DLMM | 누락 | 포착 | -0.000020232 |
| [65](https://solscan.io/tx/65icM99w223qALZUEFiBkD2Quj5PuDWsbCHgh8emR8VdchKGfH8hz6dvBfcqYZ2AD1fH1k68g4CbQSn8oHmpyxKE) | 56 | DLMM Pro | 포착 | 포착 | -0.000022189 |
| [70](https://solscan.io/tx/5iGfV5bBfJZYggyWaLN78qtXRHPryNjx9yHVixcU45HubFsSJgmyUuVooCWD9pymgVkhtMujhCXLG9uFhhYjhAxE) | 61 | DLMM Pro | 포착 | 포착 | -0.000019652 |

11번은 관측된 매수액 6.281838844 SOL과 매도 재계산액 508.185635318 SOL의 차이에서 수수료 25.000005000 SOL을 한 번 차감했다. 매도액은 원장과 일치한다. DLMM의 매수량을 바꿀 때의 호가는 별도 검증이 필요하다.

18번 지불자가 앞서 같은 민트를 참조했다가 실패한 거래는 31건이다. 총 수수료는 179,698 lamports다.

## 월간 송금 귀속 가정별 결과

한국 시간 2026-11-30부터 2026-12-29까지 고유 서명 694,809건을 집계했다. 실패 429,282건을 포함한다. 전체 서명에 대한 개별 손익 분류 자료는 없다.

중간 주소로의 송금 668건이 후속 송금 650건으로 묶였다. 전송 간격 중앙값은 135.5초다. SOL과 WSOL 잔액이 함께 보인 152건 중 146건은 송금 후 1,400 SOL에서 ±0.01 SOL 이내였다.

| 인출 귀속률 | 기간 추정 운용손익 | 일평균 |
|---:|---:|---:|
| 0% | 97,564원 | 3,252원 |
| 50% | 367,961,406원 | 12,265,380원 |
| 100% | 735,825,247원 | 24,527,508원 |

송금액에 해당 시간의 보관 시세와 귀속률을 적용하고 일별 수량 변화 평가액을 합산했다. 다른 원금 유입, 비공개 배분, 인프라 비용, 세금은 확인되지 않는다. 개인의 확정 수익이나 미래 수익으로 해석할 수 없다.

원본은 공유 대화의 HAMX_replay.zip과 Mriya_audit.zip이다. [계산 결과 JSON](evidence.json)에 거래별 근거와 일별 집계를 담았다.
