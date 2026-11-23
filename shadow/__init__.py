"""
shadow/ -- perangkat L0 (mode bayangan murni) dan replay, item 3.30 / 3.4.

L0 = sistem MENGHITUNG setpoint rekomendasi dan MENCATATNYA berdampingan dengan setpoint aktual.
Tidak ada rekomendasi ke operator, tidak ada perintah, tidak ada perubahan operasi AC.

Modul:
    hashing        sha256 + manifest; salin berkas mentah apa adanya (syarat replay i)
    indoor_logger  baca berkas logger (teks TSV ber-ekstensi .XLS) + periksa kualitas
    ac_event_log   formulir catatan AC (OB) -> deret setpoint_aktual tanpa melihat masa depan
    l0_dataset     replay yang hanya melihat data <= t0, label mode, dataset L0, cek keselamatan
"""
