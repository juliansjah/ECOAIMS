# Ringkasan validasi rolling-origin (walk-forward)


## temp nowcast (2026-12-09T19:34:03)

| Model | Fold | MAE rata-rata | Simpangan | Jam sama kemarin | Persistensi | Fold menang |
|---|---|---|---|---|---|---|
| lightgbm | 5 | 0.268 | 0.021 | 0.631 | 1.801 | 5/5 |
| mlp | 5 | 0.261 | 0.013 | 0.631 | 1.801 | 5/5 |

## temp dayahead (2026-12-09T19:26:44)

| Model | Fold | MAE rata-rata | Simpangan | Jam sama kemarin | Persistensi | Fold menang |
|---|---|---|---|---|---|---|
| mlp | 5 | 0.449 | 0.013 | 0.631 | 2.660 | 5/5 |

## load nowcast (2026-12-09T18:44:50)

| Model | Fold | MAE rata-rata | Simpangan | Jam sama kemarin | Persistensi | Fold menang |
|---|---|---|---|---|---|---|
| lightgbm | 3 | 1.255 | 0.357 | 1.539 | 1.753 | 3/3 |
| mlp | 3 | 1.636 | 0.307 | 1.539 | 1.753 | 1/3 |

## load dayahead (2026-12-09T18:53:27)

| Model | Fold | MAE rata-rata | Simpangan | Jam sama kemarin | Persistensi | Fold menang |
|---|---|---|---|---|---|---|
| lightgbm | 3 | 1.686 | 0.500 | 1.547 | 3.899 | 1/3 |
| mlp | 3 | 1.939 | 0.372 | 1.547 | 3.899 | 1/3 |
