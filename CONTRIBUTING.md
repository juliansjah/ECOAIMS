# Contributing to ECO-AIMS

## Workflow Pull Request
1. Fork dan clone repo
2. Buat branch fitur: `git checkout -b fitur-baru`
3. Commit perubahan: `git commit -m "feat: tambah optimasi baru"`
4. Push branch: `git push origin fitur-baru`
5. Buka PR ke `main`, sertakan deskripsi dan hasil test

## Standar Code Review
- Pastikan CI hijau (test & lint lulus)
- Perubahan harus ada test unit baru atau memperbarui test yang ada
- Dokumentasi README/ARCHITECTURE diperbarui jika perlu
- Hindari breaking change tanpa diskusi di issue
- Gunakan type-hints dan docstring untuk fungsi publik

## Commit Message
Format: `<type>: <subject>`
- feat: fitur baru
- fix: perbaikan bug
- docs: perubahan dokumentasi
- test: tambah/perbarui test
- refactor: restruktur kode tanpa perubahan fungsi

Contoh: `feat: tambah endpoint /settings untuk menyimpan preferensi sensor`