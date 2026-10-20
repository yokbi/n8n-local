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
   düzeltildi. Diğer workflow'lar README'deki `cp *.ornek.json` adımı yapıldıysa etkilenmez.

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
- Diğer workflow'lardaki "dosya yok" kontrolünü de n8n 2.x davranışına uyarlamak.
- README'ye §20 (canlı hatalar ve iş kuyruğu) bölümü; şimdilik ayrıntı workflow içi not kutularında.
