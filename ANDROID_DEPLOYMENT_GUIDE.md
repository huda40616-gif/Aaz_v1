<!-- Remediasi 2026-12-12, basis audit 1a34a794, branch integration/android-termux-gateway. Tanpa secret. -->

# Panduan Deployment & Operasi AAZ

## Rotasi unified key FreeLLMAPI (Owner sendiri)
1. Buka dashboard http://127.0.0.1:3001 menu Kunci/Keys, buat/regenerasi unified key baru. Jangan kirim key ke chat.
2. Isi key baru di aplikasi Agentic AI Studio pengaturan Penyedia AI (tersimpan Secret Vault) dan bila bridge dipakai: simpan ke ~/.config/aaz/freellmapi.key (chmod 600) atau env AAZ_PROXY_API_KEY.
3. Cabut/hapus key lama di dashboard setelah yang baru terbukti jalan.

## Update di tablet
1. Di Termux perbarui runtime: cd ~/aaz-runtime && git pull
2. Unduh artifact aaz-android-debug-apk dari GitHub Actions run terbaru branch integration, ekstrak, instal app-debug.apk MENIMPA APK lama (jangan uninstall).
3. Nyalakan layanan satu perintah: aaz-on (FreeLLMAPI 3001 -> llama.cpp 8080 -> Gateway 3002, tunggu HTTP 200).
4. Token gateway satu jalur: cat ~/.aaz-gateway-token | tr -d '\n' | termux-clipboard-set lalu tempel HANYA ke AAZ Device Control, Simpan token & mulai bridge, AccessibilityService AKTIF, cek status TERDAFTAR.
5. Uji Zero agent lalu Multi agent; jawaban lokal bisa 1-2 menit per agen.
