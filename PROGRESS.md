# PROGRESS — n8n-local

> **Tek giriş noktası.** Yeni oturum: bu dosyayı oku → "Sıradaki kod işi"nde ilk `[ ]` maddeyi yap →
> bitince `[x]` yap, "Son oturumlar"a **tek satır** ekle (en fazla 5 satır tut, eskisini sil).
> Başka belgeyi yalnız maddede adı geçiyorsa aç (README 1400+ satır: yalnız ilgili bölüm).
> Kod işi kalmadıysa yeni iş uydurma; "kod sırası boş" de ve 👤 listesini göster.

## Ne
Yerel n8n (Docker, 127.0.0.1) + 28 workflow (mail, Telegram botu, görev, bütçe, GitHub, canlı hata analisti,
iş kuyruğu) + orkestratör: LiteLLM (`yerel-hizli`, `yerel-kod`, `nvidia-kod`, `gemini-hizli`), ajan zinciri
(claude/codex/antigravity/opencode), `araclar/ajan-kuyrugu.py`, `araclar/otopilot.py`. Beyin: llm deposundaki yerelai/Ollama.

## Durum (2026-12-23)
- Testler bu oturumda koşuldu: `kod-testleri.js` **318/318** · `ajan_testleri.py` **40 OK** · `otopilot_testleri.py` **20 OK**.
- 2026-12-23, Windows + RTX 5080: gerçek LiteLLM→Ollama (`yerel-hizli`) ve n8n kapsayıcısı→`host.docker.internal:8790/v1/komut` doğrulandı.
  Köprü için llm tarafında ajan + politika (8791) + denetim (8792) birlikte açık olmalı. 22–27 içe aktarıldı, pasif.
- Gerçek n8n 2.35.3 + sahte Ollama ile 27/28 uçtan uca denendi. **Gerçek** Telegram ve Codex/Antigravity/OpenCode
  bayrakları doğrulanmadı.
- 01–26 hiçbir zaman gerçek n8n'de tek tek çalıştırılmadı (YAPILACAKLAR N2 kontrol listesi); 22–26 mail yedeği gerçek SMTP ile denenmedi.

## Doğrulama
```bash
node testler/kod-testleri.js && python3 testler/ajan_testleri.py && python3 testler/otopilot_testleri.py
```

## Sıradaki kod işi (🤖)
1. [x] **01–26'da "dosya yok" davranışı** — n8n 2.x'te okuma düğümü dosya yoksa boş öğe döndürüyor; 27/28 ve 05'teki
   düzeltmeyi diğer dosya okuyan workflow'lara uygula + `kod-testleri.js`'e yapı kontrolü (ENTEGRASYON-RAPORU "Sonraki adımlar").
2. [x] **README bölümü: 27 canlı hata analisti + 28 iş kuyruğu** — şu an yalnız workflow içi not kutularında; kısa bölüm yaz.
3. [x] **Otopilot/ajan-kuyrugu oturum istemine `PROGRESS.md`** — hedef depoda `PROGRESS.md` varsa oturum onu tek
   giriş noktası olarak okusun (token tasarrufu); `otopilot_testleri.py`'a test.
4. [x] **Telegram'sız kullanım (22–26)** — Telegram boşsa bildirim `BILDIRIM_MAIL` adresine SMTP ile gider; ikisi de
   boşsa "Bildirim gönderilemedi …" hatası (sessiz düşmez); `.env.example`, compose, README §14, `kod-testleri.js` testleri.

## Senden beklenen (👤)
1. `.env`: `OLLAMA_URL`, `WEBHOOK_ANAHTARI`, `LITELLM_ANAHTARI`, `NVIDIA_API_KEY`, `GEMINI_API_KEY`, `YERELAI_URL/ANAHTARI`.
2. `docker compose up -d` → `curl -H "Authorization: Bearer $LITELLM_ANAHTARI" http://127.0.0.1:4000/v1/models`
   (imaj etiketi yoksa güncel `-stable`).
3. Workflow 05, 27, 28'i yeniden içe aktar; "…'a İlet" hedeflerini seç, boş kalanları devre dışı bırak; Publish.
4. Telegram: `/ajanlar`, `/yorumlar`; düşük riskli depoda `/is tur=kucuk-kod <proje>: …` → `ajan-kuyrugu.py --kok ~/projeler`
   (plan modu) → `--yaz` → `/pr <id>`.
5. N2 listesi: workflow'ları tek tek dene, bozulanı buraya madde olarak yaz.

## Son oturumlar
- 2026-12-23 — #19 test edilip birleştirildi (Linux: 40+20+8, `kod-testleri.js` 318/318); bu makinede n8n + LiteLLM + yerelai köprüsü çalışır doğrulandı.
- 2026-12-03 — 22–26 Telegram'sız kullanım: `BILDIRIM_MAIL` ile mail yedeği + ikisi de yoksa anlaşılır hata, 41 yeni test; testler yeşil.
- 2026-11-27 — 01–26 "dosya yok" (n8n 2.x) düzeltmesi + yapı testi, README §22 (27/28), otopilot/ajan-kuyrugu PROGRESS.md istemi; testler yeşil.
- 2026-11-07 — PROGRESS.md + PROJELER-RAPORU.md (10 depo genel durum) eklendi; testler yeşil.
