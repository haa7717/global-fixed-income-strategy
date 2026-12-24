# Fixed Income Strategy & Portfolio Risk

미국 채권 운용전략과 포트폴리오 위험. 실제 국채 가격으로 곡선과 종목을 평가하고, 1억 달러 가상 포트폴리오의 금리, 커브, 크레딧 위험과 상대가치 전략을 검토한 개인 연구입니다.

| 결과물 | 내용 |
|---|---|
| [Research Note (PDF, 6쪽)](reports/Fixed_Income_Research_Note.pdf) | 투자 판단, 커브, 가격평가, 포트폴리오 위험, 상대가치, 기존 전략 검증 |
| [Market View (PDF, 1쪽)](reports/Rates_Credit_Market_View.pdf) | 시장 전망, 운용 아이디어, 판단 변경 조건 |
| [Risk Workbook (Excel)](reports/Fixed_Income_Risk_Workbook.xlsx) | 금리와 스프레드를 바꾸면 곡선부터 손익까지 다시 계산되는 수식 모델 |

가격 기준일 2026-12-22, 작성일 2026-12-24.

## 결론

1. **듀레이션은 소폭 줄인다.** 5.17년으로 벤치마크 5.65년보다 짧다. 2년 국채를 4%p 늘리고 20~30년 국채를 3%p 줄였다. 3개월 동안 버틸 수 있는 금리 상승폭이 2년물 11.3bp, 10년물 3.2bp, 30년물 1.8bp이기 때문이다. 대가로 3개월 캐리와 롤다운은 0.27%로 벤치마크 0.31%보다 작다.
2. **하이일드는 5%에서 2%로 줄인다.** 침체 시나리오에서 포트폴리오는 +2.57%로 벤치마크보다 0.76%p 낫다. 반대로 금리가 100bp 내리면 0.54%p 뒤진다.
3. **2s10s 스티프너는 채택하지 않는다.** 비용을 뺀 3개월 캐리는 플러스지만 손익분기가 5.0bp에 그친다. 세 채택 기준 가운데 두 개를 충족하지 못했다.
4. **기존 ETF 국면 전략은 미채택을 유지한다.** 체결 시점, 비용, 무위험수익률을 바로잡으면 Sharpe는 0.20으로 동일가중 0.33보다 낮다. 12월 20일 보고서에서 제안한 전환 기준도 그때 적은 채택 기준에 미달했다.

![시나리오 손익](reports/figures/scenario_pnl.png)

## 모델과 검증

- **할인곡선.** Treasury par yield 10개 만기를 선형 보간해 반기 par yield를 만들고 QuantLib으로 부트스트랩. 노드 사이는 ln D 선형 보간. par yield를 zero rate로 쓰지 않음
- **종목.** 국채 7종은 실제 지표물과 FedInvest 종가. IG와 HY 3종은 상수 스프레드를 얹은 가상 채권
- **대조.** QuantLib, 직접 작성한 현금흐름 할인, Excel 수식을 비교. 국채 325종에서 QuantLib과 독립 계산의 가격 차이는 10⁻¹² 미만
- **시장 적합도.** 곡선이 계산한 YTM과 실제 YTM의 차이는 2~5년 구간 중간값 0.5bp, 10~20년 구간 6.4bp. 수식이 맞는 것과 시장에 맞는 것은 구분해서 기록
- **위험.** 키레이트 DV01 합계와 평행 이동 DV01 일치, 스트레스는 근사가 아닌 재평가, 캐리와 롤다운은 현금 손익과 대사

![키레이트 DV01](reports/figures/key_rate_dv01.png)

방법과 정의는 [docs/METHODOLOGY.md](docs/METHODOLOGY.md), 가정과 채택 기준은 [config/assumptions.json](config/assumptions.json)에 있습니다.

## 기존 ETF 전략, 수정 전후

| 누적 수정 | 국면 전략 연수익 | Sharpe | 최대낙폭 | 동일가중 Sharpe |
|---|---:|---:|---:|---:|
| 기존 결과 재현 | 3.05% | 0.49 | -18.0% | 0.54 |
| 일별 NAV로 낙폭 측정 | 3.05% | 0.49 | -19.2% | 0.54 |
| 매수와 매도 금액에 각각 10bp | 2.84% | 0.46 | -19.5% | 0.54 |
| 자료 공개 이후인 2거래일 뒤 종가 체결 | 2.55% | 0.42 | -20.2% | 0.55 |
| 3개월 국채 수익률 차감 | 2.55% | 0.20 | -20.2% | 0.33 |

2008년 5월부터 2026년 7월까지이며 규칙을 만들 때 이미 본 기간이라 미관측 표본이 아닙니다. 최초 연구의 노트북, 그림, 보고서는 [archive/phase0](archive/phase0)에 보존했습니다.

## 재현

```bash
pip install -r requirements.txt
python scripts/run_analysis.py      # data/public만으로 곡선, 가격, 포트폴리오, 상대가치 계산
python scripts/build_workbook.py    # LibreOffice가 있으면 수식 값까지 저장
python scripts/build_reports.py     # Chrome 또는 playwright install chromium, Noto Sans CJK KR 필요
python scripts/check_consistency.py
python -m pytest tests
```

원자료가 없으면 ETF 검증과 Baa 비교는 저장된 결과를 그대로 씁니다. 이 부분까지 다시 계산하려면 먼저 `python scripts/download_data.py`로 원자료를 받습니다. Colab에서도 같은 순서로 실행됩니다.

## 자료와 재배포

| 자료 | 저장소 포함 | 비고 |
|---|---|---|
| Treasury par yield, FedInvest 국채 가격, HQM, 연준 H.15와 GSW, BLS, BEA | 포함 | 미국 정부와 연준 공개자료 |
| ICE BofA IG, HY OAS | 제외 | FRED가 2026년 4월부터 3년치만 제공하고 ICE가 재배포를 금지 |
| Moody's Baa 스프레드, Yahoo Finance ETF 가격 | 제외 | 직접 내려받아 사용. 전략 단위 결과만 저장 |

## 한계

- IG와 HY는 가상 채권이다. OAS, 부도확률, 유동성을 측정하지 않는다
- IG 80~100bp, HY 350bp, 레포 가산, 거래비용은 작성자 가정이다
- 캐리와 롤다운은 곡선 불변을 전제로 한 기준점이며 전망이 아니다
- 초장기 제로금리는 보간 방법에 민감하다. 30년에서 연준 GSW와 16bp 차이가 난다
- 스티프너는 현물 가격으로 계산한 가상 전략이다. 공매도, 레포 스페셜, 헤어컷, 선물의 최저가 인도채권은 반영하지 않았다

실제 운용 실적이나 투자 권유가 아닙니다. 분석 설계 보조, 코드 작성과 문장 초안에 AI 도구를 사용했고, 계산은 QuantLib, 별도 Python 코드, Excel 수식으로 대조했습니다.
