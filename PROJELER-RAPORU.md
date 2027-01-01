# Projeler Raporu — 10 depo (2026-11-07)

Her deponun kökünde artık **`PROGRESS.md`** var: tek giriş noktası, ~50 satır. Yeni oturumda yalnız
**"PROGRESS.md'deki işten devam et"** demeniz yeterli; uzun belgeler (DEVAM-NOKTASI 1800, DECISIONS 8000,
YAPILACAKLAR 2000 satır) artık baştan okunmuyor. Oturum bitince PROGRESS'e tek satır yazılıyor, şişmiyor.

## 1. Genel tablo

| Depo | Ne | Kod | Test (son ölçüm) | Kullanıma hazırlık | Sıradaki kod işi |
|---|---|---|---|---|---|
| **analiz** | Yatırım asistanı (AL/SAT/TUT) | Fazlar bitti | 2914 vitest + 216 e2e ✓ | 🟡 Yerelde çalışır; canlı anahtarlarla (EVDS/FRED/Claude) denenmedi | TÜİK yayın takvimi |
| **llm** | yerelai: yerel Türkçe AI + ajan | Bitti | **414 ✓ (bugün)** | 🟡 CI'da 3 OS'ta gerçek kurulum ✓; ajan servisleri gerçekte denenmedi | Boş (👤 doğrulama) |
| **n8n-local** | n8n + orkestratör | Bitti, 3 küçük iş | **270 + 40 + 18 ✓ (bugün)** | 🟡 Sahte servislerle ✓; gerçek Telegram/LiteLLM yok | 01–26 "dosya yok" düzeltmesi |
| **vardiya** | Vardiya/zaman muhasebesi | Faz 2 ileri | 1668 .NET + 523 web ✓ | 🔴 IdP, bordro/SGK mevzuatı, KVKK kararları bekliyor | Y16 (UTC gece yarısı kusuru) |
| **expense_tracker** | Harcama takibi (Flutter) | Bitti | 342 + 19 + 80 kural ✓ | 🟡 Cihazda hiç açılmadı | Boş |
| **filemanager** | Tauri dosya yöneticisi | Çok ileri | 492 TS + 785 Rust ✓ | 🟡 Mac/Windows'ta gerçek makinede hiç koşmadı | Çıkarılan sürücü sekmeleri |
| **budgeReceipt** | Fiş tarayıcı (RN) | Bitti | Jest ✓ | 🟡 Emülatörde ✓, telefonda yok | RN 0.86 yükseltmesi |
| **habit-tracker** | Alışkanlık takibi | Bitti | 59+151+51+7 ✓, %97 kapsam | 🟢 En hazır; SMTP/Google gerçek anahtar + sunucu kaldı | Boş |
| **ilan-analiz** | Araç ilanı uzantısı | Bitti | **396 ✓ (bugün)** | 🟡 Gerçek Gemini anahtarıyla denenmedi | CI tetikleyicisini daralt |
| **PerformanceManagement** | Limak performans sistemi | Aktif (Hakan) | 386+137+12 (8 Eki) | 🟢 Test sitesi yayında; canlıya geçiş bekliyor | Ölçümü güncelle |

**Özet:** Kod tarafı 10 depoda da büyük ölçüde bitti; darboğaz artık **kod değil, sizin yapacağınız gerçek
ortam denemeleri** (cihaz, anahtar, hesap, karar). Gerçek kullanıcıya en yakın: **habit-tracker** ve
**PerformanceManagement**; kişisel kullanım için en hızlı fayda: **llm + n8n-local**.

## 2. llm + n8n-local: çalışmaya hazır mı?

**Kod olarak evet, gerçek ortamda henüz doğrulanmadı.** Mimari şu:

```
Telegram ──▶ n8n (workflow 05, tek dinleyici)
               ├─ /is tur=… proje: …  ──▶ 28 İş Kuyruğu ──(yerel model maddeler)──▶ ajan-kuyrugu.py
               │                                         └─ her madde = kısa ajan oturumu (claude/codex/antigravity/opencode)
               │                                            → oto/is-<id> dalı, test, diff incelemesi, /pr <id>
               ├─ /oto <depo> ──▶ otopilot.py: `oto` etiketli issue'ları sırayla yapar, PR açar
               ├─ /yorumlar /magaza /github /brifing ──▶ yerelai POST /v1/komut (llm deposu)
               └─ canlı hatalar ──▶ 27 Canlı Hata Analisti (yerel AI birleştirir) ──▶ /olaykuyruk → 28
LiteLLM (127.0.0.1:4000): yerel-hizli / yerel-kod (Ollama) · nvidia-kod / gemini-hizli (hata olursa yerele düşer)
```

Diğer 8 depo bu sisteme **hedef proje** olarak bağlanıyor (`--kok ~/projeler` altında klonlu olmaları yeterli);
depolarda ek kod gerekmiyor.

### Kendiniz için orkestrasyon — önerilen günlük akış
1. **Bir kez kurulum** (≈1 saat): `n8n-local/PROGRESS.md` → "Senden beklenen" 1–4 ve `llm/PROGRESS.md` → 1–2.
   Hepsini `~/projeler/` altına klonlayın.
2. **Küçük ve net işler** (Y16 gibi): Telegram'dan `/is tur=kucuk-kod vardiya: PROGRESS.md'deki ilk maddeyi yap`
   → `ajan-kuyrugu.py --kok ~/projeler` (önce plan modu) → `--yaz` → diff'e bakıp `/pr <id>`.
3. **Büyük işler / karar gerektirenler**: doğrudan Claude Code oturumu açıp "PROGRESS.md'deki işten devam et".
4. **Toplu iş**: depoda issue açıp `oto` etiketi verin → `/oto <depo>`; limit dolarsa kaldığı yerden sürer.
5. **Haftada bir**: her depoda 👤 listesinden bir madde yapın (cihazda deneme, anahtar girme); çıkan hata
   PROGRESS.md'ye 🤖 madde olarak yazılır ve 2. adıma döner.

Güvenlik notu: başta ajanı yalnız **plan modunda** ve düşük riskli depoda (ilan-analiz, habit-tracker) deneyin;
PerformanceManagement şirket verisine bağlı — otomatik ajana açmayın.

## 3. Test durumu (özet)

- **Bugün bu oturumda koşulan ve yeşil olan:** llm 414, n8n-local 270+40+18, ilan-analiz 396.
- **Bu ortamda koşulamayan** (araç yok: .NET, Flutter): vardiya, habit-tracker, PerformanceManagement,
  expense_tracker → değerler belgelerdeki son ölçümden; PROGRESS.md'de tarihleriyle yazılı.
- **Ortak açık:** testlerin neredeyse tamamı sahte servis/emülatörle. Gerçek cihaz, gerçek anahtar ve gerçek
  Mac/Windows denemesi hiçbir depoda tam yapılmadı — kullanıma hazırlığın asıl eksiği bu.
- **CI:** analiz'de GitHub Actions hesap/kota yüzünden checkout'tan önce düşüyor; diğer depolar `[skip ci]`
  birleştirmeleriyle ilerliyor. Doğrulama yerelde yapılıp PR'a yazılıyor.

## 4. Ne yapacağız — öncelik sırası

1. **llm + n8n-local kurulumu** (sizde, bir kez) — diğer her şeyi hızlandırır.
2. **vardiya Y16** (🤖, küçük, kullanıcıya görünür kusur) — orkestratörün ilk gerçek denemesi için ideal.
3. **habit-tracker'ı yayına alma** (👤 SMTP + Google + sunucu) — en hazır ürün.
4. **ilan-analiz gerçek Gemini denemesi** (👤, 30 dk) — ürünün çalıştığının tek kanıtı.
5. **expense_tracker / budgeReceipt telefonda ilk çalıştırma** (👤).
6. Kalan 🤖 maddeler: analiz TÜİK takvimi, filemanager sekme işleri, n8n "dosya yok", budgeReceipt RN 0.86.
