# jalankan_revisi.ps1
# Menjalankan tes dan evaluasi revisi reviewer, lalu menyimpan semua keluaran ke results\log_revisi.txt
# Cara pakai (dari folder BE):  powershell -ExecutionPolicy Bypass -File .\jalankan_revisi.ps1
# Tanpa pytest (lebih cepat):    powershell -ExecutionPolicy Bypass -File .\jalankan_revisi.ps1 -TanpaTes

param([switch]$TanpaTes)

$ErrorActionPreference = "Continue"
Set-Location -Path $PSScriptRoot
$log = Join-Path $PSScriptRoot "results\log_revisi.txt"
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
"=== log revisi $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" | Out-File -FilePath $log -Encoding utf8

# proyek memakai Python bawaan Windows (folder .venv kosong), jadi venv TIDAK diaktifkan
if ($env:VIRTUAL_ENV) {
    Write-Host "Terminal masih di dalam venv ($env:VIRTUAL_ENV). Ketik 'deactivate' dulu lalu jalankan skrip ini lagi." -ForegroundColor Yellow
    exit 1
}

function Jalan($judul, $perintah) {
    Write-Host "`n>>> $judul" -ForegroundColor Cyan
    "`n>>> $judul`n$perintah" | Out-File -FilePath $log -Append -Encoding utf8
    cmd /c "$perintah >> `"$log`" 2>&1"
    Write-Host "    selesai (kode $LASTEXITCODE)"
}

Jalan "Versi Python dan pustaka" "python -c `"import sys, lightgbm, sklearn; print(sys.executable); print('lightgbm', lightgbm.__version__); print('sklearn', sklearn.__version__)`""

$ver = (python -c "import lightgbm; print(lightgbm.__version__)") 2>$null
if ($ver -like "4.7*") {
    Write-Host "`nlightgbm $ver terpasang. Pasang versi teruji dulu lalu jalankan skrip ini lagi:" -ForegroundColor Yellow
    Write-Host "    python -m pip install lightgbm==4.6.0 pytest-asyncio" -ForegroundColor Yellow
    "BERHENTI: lightgbm $ver" | Out-File -FilePath $log -Append -Encoding utf8
    exit 1
}

if (-not $TanpaTes) { Jalan "Tes otomatis (pytest)" "python -m pytest -q -p no:faulthandler --tb=line" }
Jalan "Cek prophet" "python -c `"import prophet; print('prophet', prophet.__version__)`""
Jalan "Pemilihan model" "python -m ai_forecast.compare.select_best_model"
Jalan "Ramalan beban hibrida" "python -m ai_forecast.compare.hybrid_load"
Jalan "Evaluasi ramalan lengkap" "python -m ai_forecast.compare.evaluasi_ramalan"

Write-Host "`nSemua selesai. Log tersimpan di $log" -ForegroundColor Green
