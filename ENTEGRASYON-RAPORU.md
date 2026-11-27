# n8n-local + llm entegrasyonu: durum raporu (2026-10-19)

Amaç: bilgisayardaki yerel model (llm deposundaki **yerelai** ile kurulan Ollama) n8n botlarının
beyni olsun; canlı projelerdeki hataları ayıklasın, işleri maddelere bölsün; Claude'a yalnızca
damıtılmış, kısa görev kartları gitsin. Kapatılan her hata da kendi modelinizi eğitmek için veriye dönüşsün.

```
Canlı projeler ──(Sentry / Alertmanager / webhook)──▶ 27 Canlı Hata Analisti ──▶ Telegram 🚨
                                                        │  aynı hatayı birleştirir, yerel AI ön analiz
                                                        │  /olaykapat 7 neden: …  ──▶ egitim-verisi.json ──▶ llm/ince-ayar
                                                        ▼  /olaykuyruk 7
Telegram /is proje: … ──▶ 28 İş Kuyruğu (yerel AI maddelere böler: plan = 1..n madde) ──▶ is-kuyrugu.json
                                                        ▲
     araclar/claude-kuyrugu.py (bilgisayarınızda) ──────┘  HER MADDE = yeni, kısa `claude -p` oturumu
                                                           madde bitti ✅ → sıradaki · limit ⏸ → sonra aynı yerden
```

## Neler eklendi

| Parça | Ne yapar |
|---|---|
| `workflows/27-canli-hata-analisti.json` | `POST /webhook/olay` (kendi biçimimiz, Sentry webhook, Alertmanager/Grafana) + 10 dakikada bir Sentry yoklaması. Parmak iziyle tekrarları birleştirir (sayılar/id'ler atılır), yığından kütüphane satırlarını ayıklar, yeni hataları yerel AI ile analiz eder. Bildirim yalnızca yeni / geri dönen / 10-100-1000 eşiğini geçen / çözülen hatada. `GET /webhook/olaylar[?id=7]` |
| `workflows/28-is-kuyrugu.json` | `/is web-app: …` → yerel AI maddeler + kabul ölçütleri → **plan**. Maddeler **sırayla, tek tek** verilir; her maddenin kartı alındığı an kurulur: o madde + önceki maddelerin kısa özetleri + sonraki maddelerin yalnızca başlıkları. Madde başarısızsa plan durur (`/isdevam`), limit dolarsa madde geri sıraya girer. `POST /webhook/kuyruk` (`liste, is, ekle, al, sonuc, devam, iptal`) |
| `araclar/claude-kuyrugu.py` | Sıradaki maddeyi alır, proje klasöründe yeni bir `claude -p` oturumu açar (varsayılan **plan modu**, kodu yazdırmak için `--yaz`), sonucu bildirir, sıradakine geçer. Kullanım limitini tanır; `--surekli` ile bekleyip kaldığı yerden sürer. Yalnızca standart kütüphane |
| Workflow 05 | `/olaylar /olay /olaykapat /olaysessiz /olayac /olaykuyruk /is /kuyruk /isiptal` |
| 04, 12, 13, 14 | Ollama adresi artık `OLLAMA_URL` (yerelai'nin Ollama'sı: `http://host.docker.internal:11434`) |
| llm `ince-ayar/veri_hazirla.py` | `egitim-verisi.json`'u (`{"ornekler": [...]}`) doğrudan okur |

## Gerçek n8n 2.35.3 ile bulunan ve düzeltilen hatalar (mevcut kurulumu da etkiliyordu)

1. **`$env` erişimi varsayılan olarak kapalı** → Code düğümlerinde "access to env vars denied". Telegram,
   GitHub, model adı… hepsi bozuktu. Düzeltme: `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` (doğrulandı).
2. **Dosya erişimi varsayılan olarak `~/.n8n-files` ile sınırlı** → `/files` altındaki tüm JSON dosyaları
   okunamazdı. Düzeltme: `N8N_RESTRICT_FILE_ACCESS_TO=/files`.
3. **Dosya yoksa okuma düğümü hata vermiyor, boş öğe döndürüyor**; kod bunu "bozuk dosya" sanıp duruyordu.
   27/28'de ve Telegram botunda (05, `telegram-offset.json` kurulumda kopyalanmadığı için ilk çalıştırmada)
   düzeltildi; 2026-11-27'de 01–26'ya da uygulandı (tüm okuma/çıkarma düğümlerinde `alwaysOutputData`,
   kodda "binary yok" = dosya yok; `kod-testleri.js`'te yapı kontrolü).

## Doğrulama durumu (dürüst)

- ✅ `node testler/kod-testleri.js` → 228/228 (32'si yeni).
- ✅ llm: `python -m unittest discover -s tests -t .` geçti; `veri_hazirla.py` örnek `egitim-verisi.json` ile denendi.
- ✅ **Gerçek n8n 2.35.3 + sahte Ollama ile uçtan uca** (Docker yerine npm kurulumu):
  - yanlış anahtar → 401; yeni hata → kayıt + yerel AI analizi + Telegram denemesi;
  - aynı hata farklı kullanıcı numarasıyla → **aynı kayıt**, sayı 2, yerel AI ikinci kez çağrılmadı;
  - Alertmanager `alerts[]` → ayrı kayıt, seviye "kritik"; `GET /webhook/olaylar` liste ve kart doğru;
  - `/webhook/kuyruk` `is` → 2 maddelik plan; `claude-kuyrugu.py --yaz` sahte bir `claude` ile 1. maddeyi
    ayrı oturumda bitirdi, 2. maddede "usage limit" alınca maddeyi geri sıraya koyup durdu; ikinci çalıştırmada
    **aynı maddeden** sürdü, plan `2/2 bitti`. Her oturumun kartı ~700-800 karakter.
- ⚠️ Telegram'a bu ortamdan erişim engelli: bildirim gönderimi ve botun (05) ilk çalıştırması
  (`telegram-offset.json` düzeltmesi) gerçek ortamda doğrulanamadı; birim testleri geçiyor.
- ⚠️ `claude-kuyrugu.py` gerçek bir Claude oturumuyla çalıştırılmadı (bayraklar CLI'da mevcut).
- ⚠️ "Deactivate edilen düğüm doğrulamayı atlar" bilgisi denenmedi.

4. **Hedefi boş "Workflow'una İlet" düğümü botun tamamını durdurur** (n8n 2.x, gerçek n8n'de görüldü).
   README ve 05'in notu düzeltildi: kullanılmayan düğümleri devre dışı bırakın.

## Sizin yapmanız gerekenler

1. `docker compose up -d` (yeni ortam değişkenleri için yeniden başlatma şart) ve workflow 05, 27, 28'i
   yeniden içe aktarıp yayınlayın (n8n 2.x'te "Active" yerine **Publish**).
2. `.env`: `OLLAMA_URL=http://host.docker.internal:11434` (Mac/Windows + yerelai), `WEBHOOK_ANAHTARI`
   (`openssl rand -hex 24`), isteğe bağlı `SENTRY_TOKEN` + `local-files/hata-kaynaklari.json`.
3. 05'te **Olay/Kuyruk Workflow'una İlet (Bot)**, 27'de **Kuyruk Workflow'una İlet** düğümlerinde hedefi seçin.
4. Canlı projeden deneme: `curl -X POST localhost:5678/webhook/olay -H 'x-webhook-anahtari: …' -H 'Content-Type: application/json' -d '{"proje":"web","mesaj":"deneme"}'`
5. Çalıştırıcı: önce `python3 araclar/claude-kuyrugu.py --kok ~/projeler` (plan modu, dosyaya dokunmaz), sonra
   `python3 araclar/claude-kuyrugu.py --kok ~/projeler --yaz --surekli` (kodu yazdırır, limitte bekleyip sürer).
6. Yüzlerce kapatılmış olay birikince: `python ince-ayar/veri_hazirla.py <n8n-local>/local-files/egitim-verisi.json`
   → `egit_nvidia.py`/`egit_mac.sh` → `.env` içine `OLAY_MODEL=<model adı>`.

## Token neden azalıyor?
Büyük işi tek oturumda vermek yerine her madde kendi kısa oturumunda çalışır: bağlam her seferinde sıfırdan,
yalnızca o madde ve önceki maddelerin birkaç satırlık özetiyle başlar. Limit dolarsa yapılan maddeler
kaybolmaz; bot kaldığı yerden sürer. Hatalar da yerel modelde birleştirilip tek karta indirilir.

## Beklenti ayarı
Küçük yerel model (3-8B) kod yazmada Claude'un yerini tutmaz; bu kurulumda **ayıklama, sınıflandırma,
özetleme ve maddeleme** yapar. Token tasarrufu üç yerden gelir: tekrar eden hatalar tek karta iner, ham log
yerine ~1-2 KB kart gider, her iş uzun bir sohbet yerine kendi kısa oturumunda çalışır.

## Sonraki adımlar
- Telegram erişimi olan bir makinede botun ilk çalıştırmasını ve bildirimleri doğrulamak.
- README'ye §20 (canlı hatalar ve iş kuyruğu) bölümü; şimdilik ayrıntı workflow içi not kutularında.

---

# Orkestratör katmanı: durum raporu (2026-11-07)

Şartname: "Orkestratör: Kod Görev Belgesi". n8n tek Telegram kapısı; işler türüne göre ajana gider, kod
değişiklikleri testten ve yalnızca diff'i gören bir son kontrolden geçer. llm deposundaki eşlik eden değişiklik:
`telegram.dinle` ayarı ve `POST /v1/komut` köprüsü (docs/AJAN.md).

## Neler eklendi

| Parça | Ne yapar |
|---|---|
| `docker-compose.yml` + `litellm/config.yaml` | LiteLLM servisi (`127.0.0.1:4000`); takma adlar `yerel-hizli`, `yerel-kod`, `nvidia-kod`, `gemini-hizli` ve yedek zincirleri. n8n'e `YERELAI_URL`/`YERELAI_ANAHTARI` geçer |
| `araclar/model_istemci.py` | OpenAI uyumlu çağrı; 429'da tek yeniden deneme, LiteLLM kapalıysa doğrudan Ollama |
| `araclar/ajanlar.json` + `ajanlar.py` | claude, codex, antigravity (agy; Gemini CLI'nin yerine), opencode ve `litellm:<takma ad>`; tür → ajan zinciri (`yonlendirme`), limit hafızası `local-files/ajan-durum.json` |
| `araclar/ajan-kuyrugu.py` | Yeni çalıştırıcı: `oto/is-<id>` dalı, yerel commit (push yok), testler, son kontrol, `/pr` ile taslak PR |
| `araclar/claude-kuyrugu.py` | Eski bayraklarla eski davranışı koruyan ince sarmalayıcı |
| Workflow 28 | Maddelere `tur` (açık `/is tur=…` → `turler.json` kuralları → yerel model → `kod`); `inceleme` durumu, `komutlar`, `incele`, `pr`, `pr_sonuc` |
| Workflow 05 | `/ajanlar`, `/pr <id>`, `/incele <id> onay\|reddet\|duzelt <not>`; `/y`, `/yorumlar`, `/magaza`, `/github`, `/brifing` → yerelai |

Davranış değişikliği: `/github` artık workflow 18 yerine yerelai'ye gider. `sonuc` içindeki `tur` artık iş türüdür;
oturum tur sayısı `tur_sayisi` alanındadır (eski çalıştırıcının sayı gönderen `tur`'u da tanınır).

## Doğrulama durumu (dürüst)

- ✅ `node testler/kod-testleri.js` → 270/270 (30 yeni) · `python3 testler/ajan_testleri.py` → 40 OK ·
  `python3 testler/otopilot_testleri.py` → 18 OK · llm: 414 test OK (17 yeni, 1 atlandı).
- ✅ `docker compose config` ve YAML ayrıştırma `docker-compose.yml` ile `litellm/config.yaml`'ı kabul ediyor.
- ⚠️ Tüm ajanlar, LiteLLM, Telegram ve n8n sahte servislerle denendi; gerçek bağlantı yok.
- ⚠️ Doğrulanmadı: LiteLLM imaj etiketi (`v1.74.3-stable`), `rpm: os.environ/…` desteği, sağlık kontrolü komutu;
  `ajanlar.json`'daki codex/antigravity/opencode bayrakları (`"dogrula"` notlu); Docker'dan `host.docker.internal:8790`'a erişim.

## Yarın gerçek ortamda

1. `.env`: `LITELLM_ANAHTARI` (boş bırakmayın), `NVIDIA_API_KEY`, `GEMINI_API_KEY`, model adları, `YERELAI_URL`,
   `YERELAI_ANAHTARI`. `cp local-files/turler.ornek.json local-files/turler.json`.
   Windows + Docker Desktop'ta n8n (uid 1000) `/files` altında yeni dosya oluşturamaz; kuyruk dosyasını
   bilgisayardan açın: `echo {"sonId":0,"isler":[],"komutlar":[]} > local-files/is-kuyrugu.json`.
2. `docker compose up -d` → `curl -H "Authorization: Bearer $LITELLM_ANAHTARI" http://127.0.0.1:4000/v1/models`.
   İmaj etiketi bulunamazsa compose'daki etiketi güncel bir `-stable` sürümle değiştirin.
3. CLI'ler: Codex (ChatGPT hesabı), Antigravity CLI `agy` (Google hesabı; Gemini CLI'nin yerine), OpenCode (varsayılan yerel `ollama/kodcu`; Windows'ta masaüstü CLI'si için README §21'deki `opencode.cmd`).
   Her birinde `--help` → gerekiyorsa yalnızca `araclar/ajanlar.json`.
4. llm: `yerelai ajan ayar --telegram-dinle hayir` ve `--komut-anahtari` → çıkan anahtar `.env`'deki `YERELAI_ANAHTARI`.
   n8n kapsayıcısından `curl http://host.docker.internal:8790/v1/saglik` (ulaşmazsa docs/AJAN.md'deki `olaylar.host`).
   `/v1/komut` politika (`python -m yerelai.ajan.politika`, 8791) ve denetim
   (`python -m yerelai.ajan.denetim --db <korumalı-klasör>/audit.db`, 8792) servisleri de çalışmadan 503 döner.
5. n8n: 05 ve 28'i yeniden içe aktarın; 05'te **Kuyruk Workflow'una İlet (Bot)** hedefini seçin, boş kalan diğer
   "…'a İlet" düğümlerini devre dışı bırakın; Publish.
6. Telegram: `/ajanlar`, `/yorumlar`; riski düşük bir depoda `/is tur=kucuk-kod <proje>: …` →
   `python3 araclar/ajan-kuyrugu.py --kok ~/projeler` (plan modu), sonra `--yaz` → onaydan sonra `/pr <id>`.
