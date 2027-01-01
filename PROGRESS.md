# PROGRESS — n8n-local

> **YerelAI geçişi** — Günlük kullanım ve Telegram dinleyicisi YerelAI'de kalacak.
> Aşamalar için llm deposundaki docs/N8N-GECIS-PLANI.md belgesine bak.
> Akışlar geri dönüş için korunuyor. Arşivleme aşaması henüz uygulanmadı.
> Aşağıdaki eski kurulum adımlarını kendiliğinden çalıştırma veya akışları yayımlama.

## Ne
Yerel n8n (Docker, 127.0.0.1) + 31 workflow (mail, Telegram botu, görev, bütçe, GitHub, canlı hata analisti,
iş kuyruğu, fiş fotoğrafı, MCP kapısı, nabız) + orkestratör: LiteLLM (`yerel-hizli`, `yerel-kod`, `nvidia-kod`, `gemini-hizli`), ajan zinciri
(claude/codex/antigravity/opencode), `araclar/ajan-kuyrugu.py`, `araclar/otopilot.py`. Beyin: llm deposundaki yerelai/Ollama.

## Durum (2026-12-31)
- YerelAI geçişi, aşama 2 tamamlandı. Varsayılan `ozet` ve `magaza` zincirleri yalnız `yerel-hizli` kullanıyor.
  429 ve 503 denemelerinde sahte sunucuya farklı bir model isteği gelmedi. `--ajan` bu seçimi değiştirir.
- 2027-01-01: LiteLLM'de `nvidia-kod` hata verince artık Gemini'ye değil `yerel-kod`'a düşüyor. Gerçek LiteLLM 1.74.3 ve
  sahte sağlayıcılarla denendi. Antigravity zincirleri kullanıcı kararıyla aynen duruyor.
- **31 workflow gerçek n8n 2.35.3'te çalıştırıldı** (`testler/canli_deneme.py`, ölçülen 56–87 sn): dışa kapalı ağ, sahte servisler,
  625/625 düğüm. Bulunan ve düzeltilenler: Code düğümlerinde saat 3 saat geri (compose → `n8n_node`), 08 yayınlanamıyordu,
  Telegram kesintisinde bildirim kaybı (09, 14, 16–18, 22–25, 27), 17'de HTML sayfada yanlış "kapalı", 06'da her gün aynı mail,
  19 boş kasada hata, 11'de bildirim seli. **Düzeltilenlerin asıl n8n'e yeniden içe aktarılması gerekir.**
- Fiş okuma gerçek yerel modelle (`hizli`) 4 uydurma görüntüde denendi; gerçek fişle denenmedi.
- Hâlâ denenmedi: gerçek Telegram, Gmail, Takvim, GitHub, Sentry hesapları; Claude Code / Open WebUI'den gerçek MCP bağlantısı.
- Testler: `kod-testleri.js` **343/343** · `ajan_testleri.py` **42 OK** · `otopilot_testleri.py` **20 OK**.
- 2026-12-23, Windows + RTX 5080: gerçek LiteLLM→Ollama (`yerel-hizli`) ve n8n kapsayıcısı→`host.docker.internal:8790/v1/komut` doğrulandı.
  Köprü için llm tarafında ajan + politika (8791) + denetim (8792) birlikte açık olmalı. 22–27 içe aktarıldı, pasif.
- Gerçek n8n 2.35.3 + sahte Ollama ile 27/28 uçtan uca denendi. **Gerçek** Telegram ve Codex/Antigravity/OpenCode
  bayrakları doğrulanmadı.

## Doğrulama
```bash
node testler/kod-testleri.js && python3 testler/ajan_testleri.py && python3 testler/otopilot_testleri.py
python3 testler/canli_deneme.py    # Docker; workflow değişince
```
Ölçülen süreler (2027-01-01, üçü aynı anda, Linux kapsayıcısı): ajan 40 sn, otopilot 80 sn. Windows'ta ajan testleri için
`python:3.12` imajı kullanıldı; `python:3.12-slim` içinde git yok.

## Sıradaki kod işi (🤖)
1. [x] **01–26'da "dosya yok" davranışı** — n8n 2.x'te okuma düğümü dosya yoksa boş öğe döndürüyor; 27/28 ve 05'teki
   düzeltmeyi diğer dosya okuyan workflow'lara uygula + `kod-testleri.js`'e yapı kontrolü (ENTEGRASYON-RAPORU "Sonraki adımlar").
2. [x] **README bölümü: 27 canlı hata analisti + 28 iş kuyruğu** — şu an yalnız workflow içi not kutularında; kısa bölüm yaz.
3. [x] **Otopilot/ajan-kuyrugu oturum istemine `PROGRESS.md`** — hedef depoda `PROGRESS.md` varsa oturum onu tek
   giriş noktası olarak okusun (token tasarrufu); `otopilot_testleri.py`'a test.
4. [x] **Telegram'sız kullanım (22–26)** — Telegram boşsa bildirim `BILDIRIM_MAIL` adresine SMTP ile gider; ikisi de
   boşsa "Bildirim gönderilemedi …" hatası (sessiz düşmez); `.env.example`, compose, README §14, `kod-testleri.js` testleri.

## Eski kurulum adımları (yalnızca geri dönüş için)
1. `.env`: `OLLAMA_URL`, `WEBHOOK_ANAHTARI`, `LITELLM_ANAHTARI`, `NVIDIA_API_KEY`, `GEMINI_API_KEY`, `YERELAI_URL/ANAHTARI`.
2. `docker compose up -d` → `curl -H "Authorization: Bearer $LITELLM_ANAHTARI" http://127.0.0.1:4000/v1/models`
   (imaj etiketi yoksa güncel `-stable`).
3. Değişen workflow'ları (05, 06, 08, 09, 11, 14, 16–19, 22–25, 27) ve yeni 29–31'i içe aktar; `docker compose up -d` (saat düzeltmesi); "…'a İlet" hedeflerini seç, boş kalanları devre dışı bırak; Publish.
4. Telegram: `/ajanlar`, `/yorumlar`; düşük riskli depoda `/is tur=kucuk-kod <proje>: …` → `ajan-kuyrugu.py --kok ~/projeler`
   (plan modu) → `--yaz` → `/pr <id>`.
5. N2 listesi: gerçek hesaplarla dene, bozulanı buraya madde olarak yaz.

## Son oturumlar
- 2026-12-31 — Bütün workflow'lar geçici n8n'de denendi, 14'ü ve compose saat dilimi düzeltildi; 29 fiş fotoğrafı, 30 MCP kapısı, 31 nabız eklendi.
- 2026-12-23 — #19 test edilip birleştirildi (Linux: 40+20+8, `kod-testleri.js` 318/318); bu makinede n8n + LiteLLM + yerelai köprüsü çalışır doğrulandı.
- 2026-12-03 — 22–26 Telegram'sız kullanım: `BILDIRIM_MAIL` ile mail yedeği + ikisi de yoksa anlaşılır hata, 41 yeni test; testler yeşil.
- 2026-11-27 — 01–26 "dosya yok" (n8n 2.x) düzeltmesi + yapı testi, README §22 (27/28), otopilot/ajan-kuyrugu PROGRESS.md istemi; testler yeşil.
- 2026-11-07 — PROGRESS.md + PROJELER-RAPORU.md (10 depo genel durum) eklendi; testler yeşil.
