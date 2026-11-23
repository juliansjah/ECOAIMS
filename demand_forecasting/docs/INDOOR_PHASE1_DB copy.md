# ECOAIMS Indoor Phase-1 — Database Ops (SQLite)

## Scope

Dokumen ini hanya untuk fitur Indoor Phase-1 (BE) dan tidak mengubah jalur energy-live/pipeline yang sudah ada.

Database default: `.run/ecoaims.db`

## Flags (default OFF)

Lihat `.env.example`:

- `INDOOR_SENSOR_ENABLED=false`
- `INDOOR_CSV_ENABLED=false`
- `PRECOOLING_INDOOR_READ_ONLY=false`
- `PRECOOLING_INDOOR_ACTUATION_ZONES=`

## SQLite Settings (per connection)

Backend mengatur PRAGMA pada setiap koneksi baru:

- `journal_mode=WAL`
- `synchronous=NORMAL`
- `journal_size_limit=67108864`
- `cache_size=-20000`
- `mmap_size=134217728`
- `temp_store=MEMORY`
- `busy_timeout=5000`

Verifikasi:

```bash
curl -s http://127.0.0.1:8008/health/deep | python -m json.tool
```

## Migrations (apply / rollback)

Phase-1 menggunakan `Base.metadata.create_all()` sebagai mekanisme apply sederhana.

Apply:

```bash
python scripts/indoor_db_migrate.py apply
```

Rollback (drop tables Indoor saja):

```bash
python scripts/indoor_db_migrate.py rollback
```

Catatan rollback:

- Rollback akan menghapus seluruh data Indoor (`indoor_*`).
- Tabel non-Indoor (mis. `app_configs`, `simulation_data`, `daily_metrics`) tidak disentuh.

## Backup yang aman: VACUUM INTO

Dilarang melakukan raw copy (`cp .run/ecoaims.db ...`) saat writer aktif kecuali ada approval eksplisit, karena file dapat inkonsisten walau WAL aktif.

Metode backup yang disarankan:

```bash
python scripts/sqlite_vacuum_backup.py
```

Output: path backup database, contoh `.run/ecoaims.backup.20260418T120000Z.db`.

## Cron suggestion

Jalankan backup pada jam low-traffic (mis. malam).

Contoh cron (macOS/Linux):

```bash
0 2 * * * cd /path/to/ECOAIMS_Adv_BE\ v-4 && ./.venv/bin/python scripts/sqlite_vacuum_backup.py >> .run/backup.log 2>&1
```

