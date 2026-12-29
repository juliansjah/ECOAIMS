# Ramalan beban hibrida per horizon -- 2026-12-10T10:39:25

Pilihan per horizon dari fold validasi, nilai di fold uji pada pasangan yang sama dengan pembanding. MAE dalam kW.

## nowcast

| Model | Model saja | Hibrida | Pembanding | Hibrida menang | Horizon pakai model |
|---|---:|---:|---:|---|---|
| model1_xgboost | 1.159 | 1.159 | 1.314 | ya | h01, h02, h03, h04, h05, h06 |
| model2_lightgbm | 1.150 | 1.150 | 1.314 | ya | h01, h02, h03, h04, h05, h06 |
| model3_lstm | 1.835 | 1.835 | 1.314 | tidak | h01, h02, h03, h04, h05, h06 |
| model4_prophet | 1.301 | 1.301 | 1.314 | ya | h01, h02, h03, h04, h05, h06 |
| model5_mlp | 1.981 | 1.624 | 1.314 | tidak | h01, h02, h03, h05 |

## dayahead

| Model | Model saja | Hibrida | Pembanding | Hibrida menang | Horizon pakai model |
|---|---:|---:|---:|---|---|
| model1_xgboost | 1.697 | 1.697 | 1.325 | tidak | h01, h02, h03, h04, h05, h06, h07, h08, h09, h10, h11, h12, h13, h14, h15, h16, h17, h18, h19, h20, h21, h22, h23, h24 |
| model2_lightgbm | 1.686 | 1.686 | 1.325 | tidak | h01, h02, h03, h04, h05, h06, h07, h08, h09, h10, h11, h12, h13, h14, h15, h16, h17, h18, h19, h20, h21, h22, h23, h24 |
| model3_lstm | 2.510 | 2.112 | 1.325 | tidak | h01, h02, h03, h05, h06, h07, h08, h09, h14, h15, h16, h17, h18, h19, h23, h24 |
| model4_prophet | 1.679 | 1.430 | 1.325 | tidak | h01, h02, h03, h04, h05, h06, h18, h19, h20, h21, h22, h23, h24 |
| model5_mlp | 1.971 | 1.699 | 1.325 | tidak | h01, h02, h03, h04, h08, h09, h10, h11, h12, h14, h15, h16, h17, h18, h19 |
