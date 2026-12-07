# Fine-tuning suhu luar ke AWS lokal -- 2026-11-24T15:27:05

Fine-tuning AWS 2025, uji AWS 2026. MAE dalam °C.

## dayahead

| Model | Tanpa fine-tuning | MOS | Residual | Hibrida per horizon | Baseline jam-sama-kemarin | Residual menang | Hibrida menang | Horizon pakai model |
|---|---:|---:|---:|---:|---:|---|---|---|
| model1_xgboost | 1.493 | 1.242 | 1.198 | 1.112 | 1.128 | tidak | ya | h01, h02, h03, h04, h05, h06, h07, h12 |
| model2_lightgbm | 1.302 | 1.202 | 1.160 | 1.123 | 1.128 | tidak | ya | h01, h02, h03, h04, h05, h06, h07, h08, h09, h10, h11, h12, h13, h15, h18, h19, h22, h24 |
| model3_lstm | 1.856 | 1.317 | 1.240 | 1.211 | 1.128 | tidak | tidak | h01, h02, h03, h04, h05, h06, h07, h08, h09, h10, h12, h13, h15, h16, h19, h21, h22, h23, h24 |
| model4_prophet | 2.005 | 1.411 | 1.213 | 1.086 | 1.128 | tidak | ya | h01, h02, h03, h04, h05 |
| model5_mlp | 1.437 | 1.198 | 1.148 | 1.101 | 1.128 | tidak | ya | h01, h02, h03, h04, h05, h06, h07, h08, h10, h14 |

## nowcast

| Model | Tanpa fine-tuning | MOS | Residual | Hibrida per horizon | Baseline jam-sama-kemarin | Residual menang | Hibrida menang | Horizon pakai model |
|---|---:|---:|---:|---:|---:|---|---|---|
| model1_xgboost | 1.479 | 1.232 | 1.066 | 1.046 | 1.128 | ya | ya | h01, h02, h03, h04, h05 |
| model2_lightgbm | 1.286 | 1.179 | 1.014 | 1.011 | 1.128 | ya | ya | h01, h02, h03, h04, h05, h06 |
| model3_lstm | 1.343 | 1.065 | 1.040 | 1.036 | 1.128 | ya | ya | h01, h02, h03, h04, h05, h06 |
| model4_prophet | 1.185 | 1.106 | 0.987 | 0.963 | 1.128 | ya | ya | h01, h02, h03, h04 |
| model5_mlp | 1.140 | 1.055 | 0.950 | 0.950 | 1.128 | ya | ya | h01, h02, h03, h04, h05 |
