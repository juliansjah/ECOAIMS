# ECOAIMS Backend — Panduan Operasional (Start / Restart / Stop)

Dokumen ini merangkum **semua cara** untuk menghidupkan, merestart, dan
mematikan backend FastAPI ECOAIMS — lengkap dengan rekomendasi berdasarkan
kebutuhan.

---

## 📋 Daftar Isi

1. [Prasyarat](#1-prasyarat)
2. [Metode 1 — Script `start-be.sh` (Rekomendasi Harian)](#2-metode-1--script-start-besh-rekomendasi-harian)
3. [Metode 2 — Makefile `make run-api` (Development Cepat)](#3-metode-2--makefile-make-run-api-development-cepat)
4. [Metode 3 — `scripts/run_backend_server.sh` (Background Persistent)](#4-metode-3--scriptsrun_backend_serversh-background-persistent)
5. [Metode 4 — Launchd Service macOS (Always-On / Demo)](#5-metode-4--launchd-service-macos-always-on--demo)
6. [Metode 5 — Docker (Production Deployment)](#6-metode-5--docker-production-deployment)
7. [Metode 6 — Uvicorn Langsung (Foreground, Debug)](#7-metode-6--uvicorn-langsung-foreground-debug)
8. [Tabel Perbandingan Cepat](#8-tabel-perbandingan-cepat)
9. [Troubleshooting Umum](#9-troubleshooting-umum)

---

## 1️⃣ Prasyarat

> **Pastikan virtual environment sudah dibuat dan dependensi terinstall.**

```bash
# Buat virtual environment (sekali saja)
python3 -m venv .venv

# Install dependency
make install
```

Setelah instalasi selesai, Anda siap menggunakan metode mana pun di bawah ini.

---

## 2️⃣ Metode 1 — Script `start-be.sh` (Rekomendasi Harian)

Script **all-in-one** yang otomatis: kill proses lama → validasi venv →
start uvicorn di background → verifikasi contract.

| Operasi | Perintah |
|---------|----------|
| **Start / Restart** | `./start-be.sh` |
| **Stop** | `./start-be.sh stop` |
| **Status** | `./start-be.sh status` |
| **Log** | `./start-be.sh logs` |
| **Help** | `./start-be.sh help` |

### ✅ Start / Restart
```bash
./start-be.sh
```
Script akan:
1. Matikan proses uvicorn lama di port `8008` (jika ada)
2. Validasi virtual environment (`.venv/`)
3. Buat direktori `.run/` jika belum ada
4. Jalankan uvicorn di background → log ke `.run/backend.log`
5. Verifikasi `/startup-info` & `/contracts/index` (retry sampai 30 detik)
6. Tampilkan ringkasan

> **💡 Untuk restart**, cukup jalankan ulang `./start-be.sh` — proses lama
> akan dihentikan otomatis.

### 🛑 Stop
```bash
./start-be.sh stop
```

### 📊 Status
```bash
./start-be.sh status
```

### 📜 Log
```bash
./start-be.sh logs
TAIL=50 ./start-be.sh logs   # custom jumlah baris
```

### ⚙️ Environment Override
```bash
PORT=8009 ./start-be.sh                # ganti port
HOST=0.0.0.0 ./start-be.sh             # ganti host
APP_MODULE=api.qa_scorecard_fastapi:app ./start-be.sh
LOG_FILE=.run/custom_backend.log ./start-be.sh
```

---

## 3️⃣ Metode 2 — Makefile `make run-api` (Development Cepat)

Cocok untuk **development cepat** di foreground — langsung terlihat output
terminal.

| Operasi | Perintah |
|---------|----------|
| **Start** | `make run-api API_PORT=8008` |
| **Stop** | `Ctrl+C` |
| **Restart** | `Ctrl+C` lalu `make run-api API_PORT=8008` |

### ✅ Start
```bash
make run-api API_PORT=8008
```

### 🛑 Stop
Tekan `Ctrl+C` di terminal.

### 🔄 Restart
```bash
# Stop dulu
Ctrl+C

# Lalu start lagi
make run-api API_PORT=8008
```

### 💡 Tips
```bash
# Ganti port jika 8008 sudah dipakai
make run-api API_PORT=8009

# Aktifkan Live Energy File
ECOAIMS_DISABLE_LIVE_ENERGY_FILE=0 make run-api API_PORT=8008
```

> **Catatan:** Jika port sudah dipakai, Makefile akan menampilkan pesan error.
> Gunakan `./start-be.sh` jika ingin auto-kill proses lama.

---

## 4️⃣ Metode 3 — `scripts/run_backend_server.sh` (Background Persistent)

Script yang lebih mature dengan **pidfile management** dan environment
persistence. Cocok untuk **background service** yang perlu persist auth
environment saat restart.

### 📦 Setup (Sekali)
```bash
bash scripts/run_backend_server.sh install
bash scripts/run_backend_server.sh bootstrap-env
```

Setelah setup, semua operasi jadi mudah:

| Operasi | Perintah |
|---------|----------|
| **Start** | `bash scripts/run_backend_server.sh start` |
| **Stop** | `bash scripts/run_backend_server.sh stop` |
| **Restart** | `bash scripts/run_backend_server.sh restart` |
| **Status** | `bash scripts/run_backend_server.sh status` |
| **Log** | `bash scripts/run_backend_server.sh logs` |

### ✅ Start
```bash
bash scripts/run_backend_server.sh start
```

### 🔄 Restart
```bash
bash scripts/run_backend_server.sh restart
```

### 🛑 Stop
```bash
bash scripts/run_backend_server.sh stop
```

### 📊 Status & Log
```bash
bash scripts/run_backend_server.sh status
bash scripts/run_backend_server.sh logs
```

### 🔧 Rotasi Log Manual
```bash
bash scripts/run_backend_server.sh rotate-logs
```

---

## 5️⃣ Metode 4 — Launchd Service macOS (Always-On / Demo)

Untuk **demo lane (port 8008)** yang berjalan terus-menerus di macOS —
auto-restart jika crash, survive setelah reboot.

### 🔧 Setup (Sekali)
```bash
# Demo lane (BE + contract watcher)
make demo-backend-install
```

### ✅ Start
Service otomatis start setelah `install`. Jika perlu manual:
```bash
launchctl start com.ecoaims.backend.demo8008
```

### 🔄 Restart
```bash
launchctl kickstart -k system/com.ecoaims.backend.demo8008
```

Atau uninstall lalu install ulang:
```bash
make demo-backend-uninstall
make demo-backend-install
```

### 🛑 Stop
```bash
# Stop service (tanpa uninstall)
launchctl stop com.ecoaims.backend.demo8008

# Stop + uninstall permanent
make demo-backend-uninstall
```

### 📊 Status
```bash
make demo-backend-status
```

### 🔄 Full Demo Stack (BE + FE + Contract Watcher)
```bash
# Install
make demo-full-install

# Status
make demo-full-status

# Uninstall
make demo-full-uninstall
```

---

## 6️⃣ Metode 5 — Docker (Production Deployment)

Untuk deployment menggunakan Docker.

### 🔧 Setup
```bash
# Build & start backend
docker-compose up -d backend

# Atau build dari awal
docker-compose up --build -d backend
```

### ✅ Start
```bash
docker-compose up -d backend
```

### 🔄 Restart
```bash
docker-compose restart backend
```

### 🛑 Stop
```bash
docker-compose down backend

# Atau stop semua container
docker-compose down
```

### 📊 Status & Log
```bash
docker-compose ps
docker-compose logs -f backend
```

---

## 7️⃣ Metode 6 — Uvicorn Langsung (Foreground, Debug)

Cara paling mentah — langsung menggunakan uvicorn. Cocok untuk **debugging
atau development lokal** tanpa SSH tunnel.

| Operasi | Perintah |
|---------|----------|
| **Start** | `python -m uvicorn api.qa_scorecard_fastapi:app --host 127.0.0.1 --port 8008 --reload` |
| **Stop** | `Ctrl+C` |
| **Restart** | `Ctrl+C` lalu jalankan ulang perintah start |

### ✅ Start
```bash
python -m uvicorn api.qa_scorecard_fastapi:app --host 127.0.0.1 --port 8008 --reload
```

### 🛑 Stop
Tekan `Ctrl+C`.

### 🔄 Restart
```bash
# Stop dulu
Ctrl+C

# Lalu start lagi
python -m uvicorn api.qa_scorecard_fastapi:app --host 127.0.0.1 --port 8008 --reload
```

> **Catatan:** Flag `--reload` membuat server otomatis restart saat ada
> perubahan kode. Cocok untuk development.

---

## 8️⃣ Tabel Perbandingan Cepat

| Metode | Start | Stop | Restart | Cocok Untuk |
|--------|-------|------|---------|-------------|
| **`./start-be.sh`** | ✅ | ✅ stop | ✅ jalankan ulang | **Development harian** |
| **`make run-api`** | ✅ | Ctrl+C | Ctrl+C → run ulang | Development cepat |
| **`run_backend_server.sh`** | ✅ | ✅ stop | ✅ restart | Background persistent |
| **Launchd macOS** | ✅ | ✅ stop/uninstall | ✅ kickstart | Production/Demo macOS |
| **Docker** | ✅ | ✅ down | ✅ restart | Production deployment |
| **Uvicorn langsung** | ✅ | Ctrl+C | Ctrl+C → run ulang | Debugging |

---

## 9️⃣ Troubleshooting Umum

### ❌ Port 8008 sudah dipakai
```bash
# Cek siapa yang pakai port 8008
lsof -nP -iTCP:8008 -sTCP:LISTEN

# Kill proses
kill <PID>
# Atau force kill
kill -9 <PID>
```

### ❌ Virtual environment tidak ditemukan
```bash
python3 -m venv .venv
source .venv/bin/activate
make install
```

### ❌ Backend tidak merespon setelah start
```bash
# Cek log
cat .run/backend.log | tail -50

# Cek apakah proses berjalan
./start-be.sh status

# Cek kesehatan
curl -s http://127.0.0.1:8008/health

# Cek startup-info
curl -s http://127.0.0.1:8008/api/startup-info
```

### ❌ Modul `api.qa_scorecard_fastapi` tidak bisa di-import
```bash
# Install dependency
make install

# Verifikasi
python -c "import api.qa_scorecard_fastapi; print('OK')"
```

### ❌ Ingin melihat semua proses yang listen di port tertentu
```bash
lsof -nP -iTCP:8008 -sTCP:LISTEN
lsof -nP -iTCP:8050 -sTCP:LISTEN
```

### ✅ Verifikasi setelah start
```bash
# Health check
curl -s http://127.0.0.1:8008/health

# Startup info
curl -s http://127.0.0.1:8008/api/startup-info | python3 -m json.tool

# Contract index
curl -s http://127.0.0.1:8008/api/contracts/index | python3 -m json.tool
```

---

> **Dokumen ini dibuat dari hasil eksplorasi terhadap:**
> - `README_BE.md` — Panduan utama backend
> - `start-be.sh` — Script development launcher
> - `Makefile` — Automation targets (make run-api, make stack-*, make demo-*)
> - `docker-compose.yml` — Docker deployment
> - `docs/QUICKSTART.md` — Quickstart guide
> - `scripts/run_backend_server.sh` — Background server manager
