# RCT4 Offline Mod

Server HTTP lokal untuk RollerCoaster Tycoon 4 Mobile 1.13.5 di Android. Server berjalan di dalam aplikasi pada `127.0.0.1:8192`. Saat game dibuka, server ikut aktif. Setelah APK dipasang, mode ini tidak memerlukan PC atau koneksi ke Atari.

**Status eksperimen.** Server sudah diuji offline di Android 17. Game penuh belum terverifikasi sampai taman bisa dimainkan. Mesin game memakai ARM 32-bit (`armeabi`). APK ini belum menjadi port ARM64.

## Hasil uji

| Lingkungan | Hasil |
| --- | --- |
| Android 17 API 37, emulator 64-bit, mode pesawat | Aplikasi uji server berhasil membuka 92 paket data. Registrasi, login, konfigurasi, peta, baca dan tulis taman mendapat respons. Nama taman dan 41 entri bangunan terbaca setelah aplikasi ditutup paksa lalu dibuka ulang. |
| Android 17 API 37, emulator 64-bit | APK game ditolak dengan `INSTALL_FAILED_NO_MATCHING_ABIS`. |
| Android 11, emulator x86 dan x86_64 dengan penerjemah ARM | APK terpasang dan server menyala. Game berhenti di `libndk_translation.so`. |
| Android 7.1, emulator ARM 32-bit | Proses sistem emulator macet saat instalasi. |
| POCO F4 | Belum diuji langsung. Periksa ABI di bawah. |

## Cara mencoba di HP

1. Jika pernah memasang RCT4M, simpan cadangan progres dulu. APK memakai nama paket yang sama dan kunci lokal. Android dapat menolak pembaruan dari penanda tangan berbeda. Jangan hapus aplikasi berisi taman yang belum dicadangkan.
2. Salin **Park-Local.apk** hasil build ke HP. Pasang di profil uji atau HP yang belum memiliki RCT4M. Data ekspansi sudah disertakan dalam APK hasil build.
3. Nyalakan mode pesawat, matikan Wi-Fi lalu buka RollerCoaster Tycoon. Tunggu proses ekstraksi pertama. Tidak perlu mengisi alamat server.
4. Untuk memastikan progres tersimpan, ubah nama taman atau tambahkan satu wahana, tunggu penyimpanan, lalu tutup dan buka game lagi tanpa jaringan. Simpanan lama di server Atari tidak dipulihkan.

**Server-Test.apk** hanya untuk pengujian layanan. Tutup aplikasi uji sebelum membuka game karena keduanya memakai port yang sama. Data uji dan data game tersimpan dalam paket Android terpisah.

### Mengecek kompatibilitas

Dengan USB debugging di perangkat uji dan Android Platform Tools di PC, jalankan perintah berikut. Ganti SERIAL dengan ID perangkat dari baris pertama.

```powershell
adb devices
py -3 check_device.py -s SERIAL
```

Jika daftar memuat `armeabi` atau `armeabi-v7a`, uji pemasangan langsung. Pada perangkat yang hanya menyediakan `arm64-v8a`, mengganti target SDK saja tidak mengubah kode mesin. Lihat [penjelasan Android tentang ABI 64-bit](https://developer.android.com/google/play/requirements/64-bit).

Untuk HP 64-bit saja, jalur yang bisa dicoba adalah [Android virtual dengan dukungan aplikasi 32-bit](https://www.vphoneos.com/help/android/32bit-android/). Pilih sistem Mixed atau ARM 32-bit, impor Park-Local.apk di dalamnya, lalu uji dalam mode pesawat. Kompatibilitas RCT4M dan kebutuhan koneksi aplikasi virtual belum diuji. Hindari memasukkan akun pribadi di lingkungan percobaan.

## Membuat APK server sendiri di Windows

Siapkan Python 3.11+, JDK 17, [Android SDK](https://developer.android.com/studio) Platform 35 dan Build Tools 35.0.0, serta [Apktool 3.0.3](https://github.com/iBotPeaches/Apktool/releases/tag/v3.0.3). Contoh memakai PowerShell dari direktori proyek.

Input lokal yang didukung adalah basis offline 1.13.5 dengan data ekspansi dari [arsip GooglyBlox](https://archive.notaspider.dev/details/rollercoaster-tycoon-4-mobile-offline). SHA-256 yang diperiksa oleh builder adalah `3fe88eeb8f129d6c6fce7dd2dfbdc0b2b224b278bd6452d25a31811002ab0915`. APK stok 1.13.5 berukuran 71,8 MB tidak berisi data ekspansi dan modul offline yang dibutuhkan. Gunakan salinan yang berhak kamu gunakan. Repositori ini tidak menyertakan APK, OBB, kode hasil dekompilasi, atau kunci.

```powershell
$sdk = "$env:LOCALAPPDATA\Android\Sdk"
$tools = "$sdk\build-tools\35.0.0"
$android = "$sdk\platforms\android-35\android.jar"
py -3 build.py "D:\Input\RCT4Mobile-1.13.5-unlimited.apk" --apktool "D:\Tools\apktool_3.0.3.jar" --tools $tools --android-jar $android
```

Hasil ada di `build/Park-Local.apk`. Builder memilih varian standard dari basis komunitas. Saldo awal, progres, dan fitur toko dapat berbeda dari layanan asli. Opsi `--unlimited` mempertahankan varian sandbox dari input. Simpan folder `.private` dengan aman untuk menandatangani pembaruan lokal berikutnya.

### Bagian yang bisa diubah

- `src/OfflineServer.java` mengatur siklus server, koneksi lokal, rute aset dan pemanggilan modul. Endpoint `/health` mengembalikan status. Tidak ada antarmuka debug jarak jauh.
- `src/ParkHttp.java` membaca GET dan POST formulir, membatasi ukuran permintaan dan menulis respons JSON.
- `build.py` mengganti layanan HTTP di input lokal, melewati inisialisasi AppsFlyer dan Crashlytics pada jalur awal, lalu merakit dan memverifikasi APK. SDK pihak ketiga lain masih ada. Gunakan mode pesawat saat pengujian offline.
- `Modules`, `Assets`, `State`, pengalihan koneksi klien, dan data ekspansi berasal dari basis komunitas. `stubs/` hanya mendeklarasikan antarmuka saat kompilasi. Implementasi server ini masih bergantung pada basis tersebut.
- Aplikasi lain di perangkat yang sama dapat mencoba mengakses port lokal. Jangan meneruskan port ini ke internet.

## Uji server terpisah di Android 17

Gunakan emulator uji yang tidak berisi data pribadi. Tes menulis nama taman acak di aplikasi uji, lalu menghentikan dan membuka ulang aplikasi itu. Ganti SERIAL sesuai `adb devices`. Tunggu ekstraksi pertama hingga selesai.

```powershell
py -3 probe.py --tools $tools --android-jar $android
adb -s SERIAL install -r build/Server-Test.apk
py -3 tests/smoke.py --serial SERIAL
adb -s SERIAL shell am force-stop dev.park.localtest
```

Uji parser Java dan kontrol browser di PC dapat dijalankan tanpa APK.

```powershell
javac -d build/test src/ParkHttp.java tests/ParkHttpTest.java
java -ea -cp build/test com.atari.mobile.rct4m.ParkHttpTest
py -3 -m pip install Pillow
py -3 -m unittest discover -s tests
```

## Opsi browser di jaringan lokal

Eksperimental. Memerlukan **emulator khusus di PC yang sudah bisa membuka taman**. Gunakan hanya pada jaringan pribadi tepercaya. Ini memakai HTTP tanpa enkripsi. Jangan teruskan port ke internet. Hanya gunakan emulator kosong tanpa akun pribadi atau notifikasi. Opsi ini belum diuji dengan taman yang berjalan.

```powershell
py -3 remote/play.py --serial emulator-5554 --bind 192.168.1.10
```

Ganti nomor emulator dan IP dengan milik PC. Buka tautan sesi lengkap yang tercetak di terminal dari browser HP di Wi-Fi yang sama. Putar HP mendatar dan ketuk **Mulai**. Kontrol mendukung ketukan dan geser satu jari setelah dilepas. Kecepatan gambar terbatas, tanpa audio dan tanpa gestur dua jari. Hentikan dengan Ctrl+C. Server menolak permintaan tanpa kunci sesi dan memeriksa bahwa jendela game aktif.

## Sumber

RollerCoaster Tycoon 4 Mobile adalah game Atari dan On5. Mod ini proyek pribadi tidak resmi. Basis offline berasal dari GooglyBlox. Fitur sosial, hadiah harian, misi dan beberapa fitur peta belum didukung penuh oleh basis komunitas. Dukungan versi Android berikutnya perlu diuji ulang pada perangkat yang sesuai.
