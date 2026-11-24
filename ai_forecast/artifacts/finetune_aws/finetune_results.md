# Fine-tuning suhu luar ke AWS lokal -- 2026-11-24T11:37:11

Fine-tuning AWS 2025, uji AWS 2026. MAE dalam °C.

## dayahead

| Model | Tanpa fine-tuning | MOS | Residual | Hibrida per horizon | Baseline jam-sama-kemarin | Residual menang | Hibrida menang | Horizon pakai model |
|---|---:|---:|---:|---:|---:|---|---|---|
| model1_xgboost | 1.493 | 1.243 | 1.203 | 1.117 | 1.128 | tidak | ya | h01, h02, h03, h04, h05, h06, h12, h24 |
| model2_lightgbm | 1.302 | 1.202 | 1.170 | 1.122 | 1.128 | tidak | ya | h01, h02, h03, h04, h05, h06, h07, h08, h09, h10, h12, h15, h18, h19, h24 |
| model3_lstm | 1.856 | 1.319 | 1.244 | 1.211 | 1.128 | tidak | tidak | h01, h02, h03, h04, h05, h06, h07, h08, h09, h10, h12, h13, h15, h17, h19, h21, h23, h24 |
| model4_prophet | 2.005 | 1.413 | 1.214 | 1.085 | 1.128 | tidak | ya | h01, h02, h03, h04, h05 |
| model5_mlp | 1.437 | 1.199 | 1.153 | 1.102 | 1.128 | tidak | ya | h01, h02, h03, h04, h05, h06, h07, h08, h10, h12, h24 |

## nowcast

| Model | Tanpa fine-tuning | MOS | Residual | Hibrida per horizon | Baseline jam-sama-kemarin | Residual menang | Hibrida menang | Horizon pakai model |
|---|---:|---:|---:|---:|---:|---|---|---|
| model1_xgboost | 1.479 | 1.232 | 1.072 | 1.052 | 1.128 | ya | ya | h01, h02, h03, h04, h05 |
| model2_lightgbm | 1.286 | 1.179 | 1.014 | 1.010 | 1.128 | ya | ya | h01, h02, h03, h04, h05, h06 |
| model3_lstm | 1.343 | 1.066 | 1.045 | 1.042 | 1.128 | ya | ya | h01, h02, h03, h04, h05, h06 |
| model4_prophet | 1.185 | 1.106 | 0.996 | 0.972 | 1.128 | ya | ya | h01, h02, h03, h04 |
| model5_mlp | 1.140 | 1.055 | 0.943 | 0.943 | 1.128 | ya | ya | h01, h02, h03, h04, h05 |
