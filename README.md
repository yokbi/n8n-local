# 🏠 Yerel n8n Otomasyon Kurulumu

Kendi bilgisayarınızda çalışan, **verileri dışarı göndermeyen** kişisel otomasyon
merkezi: günlük e-posta özeti, önemli mail uyarıları, Telegram'dan yönetilen
yerel görev listesi, fiyat takibi, fatura/harcama kaydı, günlük takvim özeti,
not/hatırlatma ve isterseniz tamamen yerel AI (Ollama).

Yazılım geliştiriyorsanız **geliştirici paketi** (workflow 17–21) da hazır:
servis/uptime nöbetçisi, GitHub inceleme ve CI takibi, kod parçacığı kasası,
internetsiz araç kutusu (uuid · base64 · JWT · cron · JSON) ve kendi webhook
yakalayıcınız. Hepsi **iPhone, Mac ve Windows'tan** kullanılabilir — §13 ve §15.

Günlük hayat için **kişisel takip paketi** (workflow 22–26): alışkanlık
serileri, aylık bütçe limiti, abonelik/ödeme hatırlatıcısı, doğum günü ve
yıl dönümleri, Pazar akşamı haftalık rapor — §14.

Yerel yapay zekâyla **fiş fotoğrafından harcama**, sohbetten kullanım (**MCP**) ve
n8n durursa haber veren **nabız** (workflow 29–31) — §23.

> Bu repo tek başına çalışır: klonlayın, `.env` oluşturun, `docker compose up -d` deyin.
>
> 🚀 **Hızlı başlangıç:** Windows'ta `run-windows.bat`, Intel Mac'te
> `./run-mac-intel.sh`, Apple Silicon Mac'te (M1/M2/M3/M4)
> `./run-mac-apple-silicon.sh` dosyasını çalıştırın — Docker kontrolü, `.env`
> oluşturma ve `docker compose up -d` adımlarını sizin yerinize yapar. Adım
> adım rehber: [`RUNNING.md`](RUNNING.md).

**Neden yerel?** n8n'in kendisi, veritabanı (SQLite), mail şifreleriniz
(şifrelenmiş) ve görev listeniz — hepsi sizin makinenizde durur. Telemetri ve
dışarıya veri gönderen n8n özellikleri `docker-compose.yml` içinde kapatılmıştır.
Panel yalnızca `127.0.0.1`'e bağlıdır: ağdaki başka cihazlar siz istemedikçe erişemez.

---

## İçindekiler

1. [Ne kuruyorsunuz?](#1-ne-kuruyorsunuz)
2. [Gereksinimler](#2-gereksinimler)
3. [Kurulum (≈5 dakika)](#3-kurulum-5-dakika)
4. [E-posta kimlik bilgileri](#4-e-posta-kimlik-bilgileri)
5. [Workflow'ları içe aktarma](#5-workflowları-içe-aktarma)
6. [Görev API'sini başka uygulamalardan kullanma](#6-görev-apisini-başka-uygulamalardan-kullanma)
7. [Telegram botu, fiyat takibi ve harcama kaydı](#7-telegram-botu-fiyat-takibi-ve-harcama-kaydı)
8. [Takvim özeti, not ve hatırlatma](#8-takvim-özeti-not-ve-hatırlatma)
9. [Günaydın brifingi ve hata nöbetçisi](#9-günaydın-brifingi-ve-hata-nöbetçisi)
10. [Haberler, yedekleme ve sayfa takibi](#10-haberler-yedekleme-ve-sayfa-takibi)
11. [Opsiyonel: Yerel AI (Ollama)](#11-opsiyonel-yerel-ai-ollama)
12. [Yerel AI sohbet ve link özetleyici](#12-yerel-ai-sohbet-ve-link-özetleyici)
13. [Geliştirici paketi (workflow 17–21)](#13-geliştirici-paketi-workflow-1721)
14. [Kişisel takip paketi (workflow 22–26)](#14-kişisel-takip-paketi-workflow-2226)
15. [iPhone, Mac ve Windows'tan kullanmak](#15-iphone-mac-ve-windowstan-kullanmak)
16. [Verileriniz nerede? Yedekleme](#16-verileriniz-nerede-yedekleme)
17. [Başka uygulamalar bağlamak](#17-başka-uygulamalar-bağlamak)
18. [Sorun giderme](#18-sorun-giderme)
19. [Güncelleme](#19-güncelleme)
20. [Otopilot: issue'ları Claude'a sırayla yaptırma](#20-otopilot-issueları-claudea-sırayla-yaptırma)
21. [Ajan çalıştırıcısı: iş kuyruğunu türe göre ajanlara dağıtma](#21-ajan-çalıştırıcısı-iş-kuyruğunu-türe-göre-ajanlara-dağıtma)
22. [Canlı hatalar ve iş kuyruğu (workflow 27–28)](#22-canlı-hatalar-ve-iş-kuyruğu-workflow-2728)
23. [Fiş fotoğrafı, MCP kapısı ve nabız (workflow 29–31)](#23-fiş-fotoğrafı-mcp-kapısı-ve-nabız-workflow-2931)

---

## 1. Ne kuruyorsunuz?

```
┌──────────────────────── Sizin bilgisayarınız ────────────────────────┐
│                                                                      │
│  ┌──────────── n8n (Docker) ────────────┐      ┌─ Ollama (ops.) ─┐   │
│  │ 01 Anlık önemli mail uyarısı  (IMAP) │      │ Yerel AI modeli │   │
│  │ 02 Günlük mail özeti — 08:00 (Gmail) │ ───▶ │ qwen2.5:3b vb.  │   │
│  │ 03 Görev listesi + hatırlatma        │      └─────────────────┘   │
│  │ 04 Yerel AI özet örneği              │                            │
│  │ 05 Telegram görev botu               │                            │
│  │ 06 Fiyat takibi (web)                │                            │
│  │ 07 Fatura/harcama kaydı              │                            │
│  │ 08 Günlük takvim özeti (Google)      │                            │
│  │ 09 Not ve hatırlatma                 │                            │
│  │ 10 Günaydın brifingi — 07:30         │                            │
│  │ 11 Hata nöbetçisi (tüm workflow'lar) │                            │
│  │ 12 Yerel AI sohbet           ────────┼─────▶                      │
│  │ 13 Link özetleyici           ────────┼─────▶                      │
│  │ 14 RSS haber özeti — 08:15   ────────┼─────▶                      │
│  │ 15 Otomatik yedekleme — 03:00        │                            │
│  │ 16 Sayfa değişiklik takibi           │                            │
│  │ ── geliştirici paketi ─────────────  │                            │
│  │ 17 Servis nöbetçisi (uptime)         │                            │
│  │ 18 GitHub nöbetçisi (PR, CI, issue)  │                            │
│  │ 19 Kod parçacığı kasası              │                            │
│  │ 20 Geliştirici araç kutusu           │                            │
│  │ 21 Webhook yakalayıcı                │                            │
│  │ ── kişisel takip paketi ───────────  │                            │
│  │ 22 Alışkanlık takibi — 21:00         │                            │
│  │ 23 Bütçe nöbetçisi — 20:00           │                            │
│  │ 24 Abonelik ve ödemeler — 09:30      │                            │
│  │ 25 Önemli tarihler — 08:30           │                            │
│  │ 26 Haftalık rapor — Pazar 20:00      │                            │
│  │ ── hata, iş ve yapay zekâ ─────────  │                            │
│  │ 27 Canlı hata analisti       ────────┼─────▶                      │
│  │ 28 İş kuyruğu                ────────┼─────▶                      │
│  │ 29 Fiş fotoğrafı → harcama   ────────┼─────▶                      │
│  │ 30 MCP kapısı (sohbetten araç)       │                            │
│  │ 31 Nabız → yerelai                   │                            │
│  └──────┬──────────────────┬────────────┘                            │
│         │                  │                                         │
│   n8n_data volume    local-files/*.json (görev, fiyat, harcama, not) │
│   (DB + şifreli      (düz JSON dosyaları)                            │
│    credential'lar)                                                   │
└──────────────────────────────────────────────────────────────────────┘
          ▲ IMAP/SMTP/Gmail API — yalnızca SİZİN posta kutunuzla konuşur
```

| Workflow | Ne yapar | Gereken credential |
|---|---|---|
| `01-anlik-onemli-mail-bildirimi` | Gelen kutusunu canlı dinler; *acil, fatura, son ödeme…* geçen mailleri anında size iletir | IMAP + SMTP (§4-A) |
| `02-gunluk-mail-ozeti` | Her sabah 08:00'de son 24 saatin maillerini gönderene göre gruplayıp özet mail atar | Gmail OAuth2 (§4-B) |
| `03-gorev-takibi` | Webhook ile görev ekle/tamamla/sil + her sabah 08:05'te açık görevleri hatırlatır; veriler yerel JSON dosyasında | SMTP (§4-A) |
| `04-yerel-ai-ozet-ollama` | Metni internete göndermeden yerel AI ile özetler (örnek/başlangıç noktası) | — |
| `05-telegram-botu` | Telegram'dan görev, harcama, not ve hatırlatma yönetimi + her sabah 08:00 görev özeti telefona; dışa açık URL gerektirmez | — (.env'e bot token, §7.1) |
| `06-fiyat-takibi` | Her gün 09:00'da ürün sayfalarını kontrol eder; eşiğin altına inince / fiyat değişince mail atar | SMTP (§4-A) |
| `07-fatura-harcama-cikarma` | Fatura maillerinden tutarı ayıklayıp yerel dosyaya kaydeder; ayın 1'inde önceki ayın dökümünü mail atar | IMAP + SMTP (§4-A) |
| `08-gunluk-takvim-ozeti` | Her sabah 07:45'te Google Takvim'deki bugünün etkinliklerini Telegram'a (yoksa mail) gönderir | Google Calendar OAuth2 (§8.1) |
| `09-not-hatirlatma` | Hızlı not + hatırlatma: webhook veya Telegram'dan ekleyin, zamanı gelince bildirim gelir; veriler yerel JSON'da | — veya SMTP (§4-A) |
| `10-gunaydin-brifingi` | Her sabah 07:30'da hava durumu, döviz kuru, açık görevler, bugünün hatırlatmaları ve dünkü harcama tek mesajda | — veya SMTP (§9.1) |
| `11-hata-nobetcisi` | Herhangi bir workflow hata verdiğinde anında uyarır; hataları yerel dosyaya kaydeder | — veya SMTP (§9.2) |
| `12-yerel-ai-sohbet` | Ollama ile sohbet: webhook'tan veya Telegram'da `/ai` ile; geçmiş yerel dosyada tutulur | — (Ollama, §12.1) |
| `13-link-ozetleyici` | Gönderdiğiniz bağlantıyı indirip yerel AI ile özetler, okuma listesine kaydeder (`/oku`) | — (Ollama, §12.2) |
| `14-rss-haber-ozeti` | Takip ettiğiniz RSS/Atom beslemelerinden yalnızca **yeni** haberleri gönderir; isteğe bağlı AI özeti | — veya SMTP (§10.1) |
| `15-otomatik-yedekleme` | Her gece `local-files/` klasörünü tarihli klasöre kopyalar; isteğe bağlı workflow yedeği | — (§10.2) |
| `16-sayfa-degisiklik-takibi` | Takip ettiğiniz sayfaların içeriği değişince haber verir (fiyat takibinin metin sürümü) | — veya SMTP (§10.3) |
| `17-servis-nobetcisi` | Siteleriniz/API'leriniz 5 dakikada bir yoklanır; düşünce ve düzelince bir kez haber verir (`/servis`) | — veya SMTP (§13.1) |
| `18-github-nobetcisi` | İncelemenizi bekleyen PR, CI'ı kırık PR, size atanmış issue ve anılmalar (`/pr`) | GitHub token (§13.2) |
| `19-kod-parcacik-kasasi` | Kod parçacıklarınızı kaydedip her cihazdan arayın (`/kod`, `curl`) | — (§13.3) |
| `20-gelistirici-arac-kutusu` | uuid · base64 · JWT · epoch · JSON · SHA-256 · cron — internetsiz (`/arac`) | — (§13.4) |
| `21-webhook-yakalayici` | Gelen HTTP isteğini olduğu gibi kaydeder ve gösterir; kendi request-bin'iniz (`/istekler`) | — (§13.5) |
| `22-aliskanlik-takibi` | Her gün tekrarlanan işler için "yaptım" işareti ve 🔥 seri; akşam 21:00'de eksikleri hatırlatır (`/yaptim`) | — veya SMTP (§14.1) |
| `23-butce-nobetcisi` | Aylık ve kategori bazlı harcama limiti; %80 ve %100'de ayda bir kez uyarır, günlük harcanabilir tutarı söyler (`/butce`) | — veya SMTP (§14.2) |
| `24-abonelik-takibi` | Her ay/her yıl tekrarlanan ödemeleri (Netflix, kira, alan adı) günü gelmeden hatırlatır, aylık yükü gösterir (`/abonelik`) | — veya SMTP (§14.3) |
| `25-onemli-tarihler` | Doğum günü ve yıl dönümlerini her yıl 7 gün önce, 1 gün önce ve gününde hatırlatır; yaşı/yılı söyler (`/tarihler`) | — veya SMTP (§14.4) |
| `26-haftalik-rapor` | Pazar 20:00'de haftanın özeti: görevler, harcama (geçen haftaya göre), bütçe, alışkanlıklar, önümüzdeki 7 gün (`/hafta`) | — veya SMTP (§14.5) |
| `27-canli-hata-analisti` | Canlı projelerden gelen hataları birleştirir, yerel AI ile ön analiz yapıp bildirir (`/olaylar`) | — veya SMTP (§22.1) |
| `28-is-kuyrugu` | Büyük işi maddelere böler, kodlama ajanlarına sırayla dağıtır (`/is`, `/kuyruk`) | — (§22.2) |
| `29-fis-fotografi` | Bota gönderilen fiş fotoğrafını yerel görme modeli okur; onayınızla harcamaya yazar (`/fis`) | — (görme destekli Ollama modeli, §23.1) |
| `30-mcp-kapisi` | Görev, not, bütçe ve raporları Claude Code / Open WebUI gibi sohbetlere araç olarak açar | Bearer Auth (§23.2) |
| `31-nabiz` | 5 dakikada bir yerelai'ye "buradayım" der; n8n durursa yerelai haber verir | — (.env'e anahtar, §23.3) |

Her workflow'un tuvalinde, kurulum adımlarını anlatan Türkçe **sarı not kutuları** vardır.

## 2. Gereksinimler

- **Docker Desktop** (Mac/Windows) veya Docker Engine + Compose (Linux) — <https://docs.docker.com/get-docker/>
- Gmail hesabı (başka sağlayıcılar da olur; §4'teki host adreslerini değiştirmeniz yeterli)

## 3. Kurulum (≈5 dakika)

Repoyu bilgisayarınıza klonlayın (veya ZIP olarak indirin) ve klasörde bir
terminal açın:

```bash
git clone https://github.com/yokbi/n8n-local.git
cd n8n-local

# 1) Ortam dosyasını oluşturun ve şifreleme anahtarını üretin
cp .env.example .env
openssl rand -hex 32   # çıktıyı .env içindeki N8N_ENCRYPTION_KEY= satırına yapıştırın

# 2) Yerel veri dosyalarının başlangıç kopyalarını oluşturun
cp local-files/gorevler.ornek.json local-files/gorevler.json
cp local-files/fiyat-takibi.ornek.json local-files/fiyat-takibi.json
cp local-files/harcamalar.ornek.json local-files/harcamalar.json
cp local-files/notlar.ornek.json local-files/notlar.json
cp local-files/hatalar.ornek.json local-files/hatalar.json
cp local-files/sohbet.ornek.json local-files/sohbet.json
cp local-files/okunacaklar.ornek.json local-files/okunacaklar.json
cp local-files/rss-kaynaklar.ornek.json local-files/rss-kaynaklar.json
cp local-files/rss-durum.ornek.json local-files/rss-durum.json
cp local-files/sayfa-takibi.ornek.json local-files/sayfa-takibi.json
# Geliştirici paketi (workflow 17–21):
cp local-files/servisler.ornek.json local-files/servisler.json
cp local-files/github-durum.ornek.json local-files/github-durum.json
cp local-files/parcacikalar.ornek.json local-files/parcacikalar.json
cp local-files/yakalanan-istekler.ornek.json local-files/yakalanan-istekler.json
# Kişisel takip paketi (workflow 22–26):
cp local-files/aliskanliklar.ornek.json local-files/aliskanliklar.json
cp local-files/butce.ornek.json local-files/butce.json
cp local-files/abonelikler.ornek.json local-files/abonelikler.json
cp local-files/tarihler.ornek.json local-files/tarihler.json
# İş kuyruğu (workflow 28) — madde türü anahtar kelimeleri (isteğe bağlı):
cp local-files/turler.ornek.json local-files/turler.json

# 3) n8n'i başlatın
docker compose up -d
```

Tarayıcıda **<http://localhost:5678>** adresini açın. İlk açılışta bir **sahip
hesabı** oluşturmanız istenir — bu hesap yalnızca sizin makinenizde durur,
hiçbir yere kaydolmazsınız.

> 💡 `N8N_ENCRYPTION_KEY` mail şifrelerinizi diskte şifreler. `.env` dosyasını
> güvenli bir yere yedekleyin; anahtar kaybolursa kayıtlı credential'lar açılamaz.

## 4. E-posta kimlik bilgileri

İki yöntem var; ikisini de kurmanız gerekmez — hangi workflow'ları
kullanacaksanız onun gerektirdiğini kurun.

### A) Uygulama şifresi ile IMAP + SMTP (kolay yol — workflow 01 ve 03)

1. Google hesabınızda **2 Adımlı Doğrulama** açık olmalı:
   <https://myaccount.google.com/security>
2. **Uygulama şifresi** oluşturun: <https://myaccount.google.com/apppasswords>
   → 16 haneli şifreyi kopyalayın (**boşluksuz** girin).
3. Gmail'de IMAP açık olmalı: Gmail → ⚙️ Ayarlar → *Yönlendirme ve POP/IMAP* →
   IMAP'i etkinleştir.
4. n8n'de **Credentials → Add credential**:
   - **IMAP**: user = Gmail adresiniz, password = uygulama şifresi,
     host `imap.gmail.com`, port `993`, SSL/TLS ✔
   - **SMTP**: aynı kullanıcı/şifre, host `smtp.gmail.com`, port `465`, SSL/TLS ✔

> Gmail dışı sağlayıcılar için yalnızca host/port değişir
> (örn. Yandex: `imap.yandex.com` / `smtp.yandex.com`).

### B) Gmail OAuth2 (workflow 02 için)

Gmail node'u Google'ın resmî API'sini kullanır; tek seferlik ~10 dakikalık
Google Cloud kurulumu ister:

1. <https://console.cloud.google.com> → yeni proje oluşturun (adı önemsiz).
2. **APIs & Services → Library** → "Gmail API" → **Enable**.
3. **OAuth consent screen** → External → uygulama adı verin →
   **Test users** kısmına kendi Gmail adresinizi ekleyin.
4. **Credentials → Create credentials → OAuth client ID → Web application**.
5. n8n'de **Credentials → Add credential → Gmail OAuth2 API** açın; gösterilen
   **OAuth Redirect URL**'yi (genelde
   `http://localhost:5678/rest/oauth2-credential/callback`) Google'daki
   **Authorized redirect URIs** alanına yapıştırın.
6. Google'ın verdiği **Client ID / Client Secret**'ı n8n'e girin →
   **Sign in with Google** → izin verin.

Resmî anlatım: <https://docs.n8n.io/integrations/builtin/credentials/google/oauth-single-service/>

## 5. Workflow'ları içe aktarma

1. n8n panelinde sol üstten **Workflows** → sağ üstteki **⋯** menüsü →
   **Import from File…**
2. `workflows/` klasöründeki dosyaları sırayla içe aktarın (hepsini kurmak
   zorunda değilsiniz — işinize yarayanları seçin).
3. Her workflow'u açın, tuvaldeki **sarı not** ne diyorsa yapın
   (credential seçin, `sizin-adresiniz@gmail.com` yazan yerleri değiştirin).
4. Sağ üstteki anahtarla workflow'u **Active** yapın.

> Webhook'lar (görev API'si) yalnızca workflow **Active** iken
> `http://localhost:5678/webhook/...` adresinde çalışır. Editördeki
> **Execute workflow** ile test ederken geçici `webhook-test/...` adresi kullanılır.

### Workflow mantığını Docker'sız denemek

Workflow'ların Code düğümlerindeki mantık (bozuk dosya koruması, "aynı haberi
iki kez gönderme", Ollama kapalıyken veri kaybetmeme…) n8n başlatılmadan
denenebilir:

```bash
node testler/kod-testleri.js
```

Node.js dışında bir şey gerekmez; gerçek HTTP isteği atılmaz, dosya yazılmaz.
Bir Code düğümünü değiştirdikten sonra bunu çalıştırmak iyi bir alışkanlıktır.

Otopilot çalıştırıcısı (§20) için: `python3 testler/otopilot_testleri.py` —
sahte `gh` ve `claude` ile geçici git depolarında tam döngüyü dener (≈1 dk).

### Bütün workflow'ları gerçek n8n'de denemek

```bash
python testler/canli_deneme.py          # hepsi, ≈1–1,5 dk (Docker gerekir)
python testler/canli_deneme.py 05 27    # yalnız bu numaralar
```

Üç geçici n8n kurar, workflow'ları içe aktarıp yayınlar, gerçek tetikleyicilerinden
çalıştırır ve sonucu (yanıt, dosya, Telegram mesajı, mail) denetler; sonunda hiç
çalışmamış düğümleri listeler. Ağın dışarı çıkışı yoktur; Telegram, Gmail, GitHub,
Ollama… hepsi sahtedir. Asıl n8n'inize, `.env`'e ve `local-files/`'a **dokunmaz**.
Bir workflow'u değiştirdiğinizde ya da n8n sürümünü yükseltmeden önce çalıştırın
(yeni sürümü denemek için betikteki `N8N` satırını değiştirin).

## 6. Görev API'sini başka uygulamalardan kullanma

Workflow 03 aktifken bilgisayarınızda iki uç açılır:

```bash
# Görev ekle
curl -X POST http://localhost:5678/webhook/gorev \
  -H 'Content-Type: application/json' \
  -d '{"baslik":"Süt al","not":"markete uğra"}'

# Tamamla / sil
curl -X POST http://localhost:5678/webhook/gorev \
  -H 'Content-Type: application/json' \
  -d '{"islem":"tamamla","id":1}'

# Listele
curl http://localhost:5678/webhook/gorevler
```

Her sabah **08:05**'te açık görevler e-posta ile gelir. Görevler
`local-files/gorevler.json` dosyasında düz JSON olarak durur — istediğiniz
programla açıp okuyabilirsiniz.

**Telefondan kullanmak** (aynı Wi-Fi'da):

1. `docker-compose.yml` içinde `"127.0.0.1:5678:5678"` satırını
   `"5678:5678"` yapın ve `N8N_SECURE_COOKIE=false` satırının başındaki
   `#` işaretini kaldırın; `docker compose up -d` ile yeniden başlatın.
2. Bilgisayarınızın yerel IP'sini öğrenin (örn. `192.168.1.20`).
3. **iPhone**: Kısayollar → yeni kısayol → *URL İçeriğini Al* →
   URL `http://192.168.1.20:5678/webhook/gorev`, Yöntem `POST`,
   İstek Gövdesi `JSON` → `baslik` alanını *Her Seferinde Sor* yapın.
   Ana ekrana ekleyin: tek dokunuşla görev ekleme.
   **Android**: "HTTP Shortcuts" uygulamasıyla aynı isteği tanımlayın.

> 🔒 Bu durumda n8n paneli ağınızdaki herkese açılır. Ev ağınız dışında
> kullanmayın; isterseniz Webhook node'una *Authentication → Header Auth*
> ekleyip kısayola da aynı başlığı koyarak uçları şifreleyebilirsiniz.

> 💡 Ağı hiç açmadan telefondan kullanmanın yolu **Telegram botudur** (§7.1):
> bot dışarıya kapı açmaz, Telegram'ı kendisi yoklar. Hangi özelliğin hangi
> cihazdan nasıl kullanıldığı §15'te tablo hâlinde.

## 7. Telegram botu, fiyat takibi ve harcama kaydı

### 7.1 Telegram botu (workflow 05)

Görevlerinizi, harcamalarınızı ve notlarınızı telefonunuzdan yönetin; her sabah
08:00'de açık görevler Telegram'dan gelir. Veriler workflow 03, 06, 07 ve 09 ile
**aynı yerel dosyalardır** — webhook'tan eklediğinizi botta da görürsünüz.

| Komut | Ne yapar |
|---|---|
| *düz metin* | Yazdığınızı görev olarak ekler |
| `/liste` · `/tamamla 3` · `/sil 3` | Görevleri listeler / tamamlar / siler |
| `/harcama 149,90 market` | Harcamayı `harcamalar.json` dosyasına kaydeder, ayın toplamını söyler |
| `/harcamalar` | Bu ayın harcama dökümü (gönderene göre gruplu) |
| `/fiyat` | Takip listesindeki ürünlerin son fiyatı ve hedefi (workflow 06 verisi) |
| `/not Süt al` | Hızlı not ekler |
| `/hatirlat 18:30 çamaşırı as` | Hatırlatma kurar — `18:30` · `30dk` · `2saat` · `yarın 09:00` · `25.08 14:00` |
| `/notlar` · `/notsil 3` | Notları ve bekleyen hatırlatmaları listeler / siler |
| `/bugun` | Açık görevler + bugünün hatırlatmaları + bugünkü harcama toplamı |
| `/yardim` | Komut listesi |

> ⏰ `/hatirlat` ile kurduğunuz hatırlatmaların **zamanı gelince** gönderilmesi
> için workflow 09'un da Active olması gerekir (§8.2).

1. Telegram'da **@BotFather**'a `/newbot` yazın; verdiği token'ı `.env`
   dosyasına `TELEGRAM_BOT_TOKEN=...` olarak ekleyin.
2. `docker compose up -d` deyin (yeni ortam değişkeninin yüklenmesi için
   yeniden başlatma şarttır).
3. Workflow 05'i içe aktarıp **Active** yapın ve botunuza `/start` yazın —
   bot size sohbet ID'nizi söyler (yanıt ~1 dakika içinde gelir).
4. ID'yi `.env` içine `TELEGRAM_CHAT_ID=...` olarak yazın ve bir kez daha
   `docker compose up -d` deyin. Bundan sonra bot **yalnızca sizi** dinler ve
   sabah özeti Telegram'a gelir.

> Teknik not: bu bot, n8n'in hazır Telegram Trigger'ı yerine dakikada bir
> `getUpdates` yoklaması kullanır — böylece dışarıya port veya tünel açmanız
> gerekmez, kurulum dışa kapalı kalır. Bedeli, yanıtların en fazla ~1 dakika
> gecikmesidir. Mesaj içerikleri doğal olarak Telegram sunucularından geçer;
> görev dosyanız ise makinenizde kalır.

### 7.2 Fiyat takibi (workflow 06)

Takip listesi `local-files/fiyat-takibi.json` dosyasındadır; her ürün için
şunları girersiniz:

```json
{ "ad": "Kulaklık", "url": "https://...", "secici": ".product-price", "esik": 1500 }
```

Her gün 09:00'da kontrol edilir; fiyat eşiğin altına inince veya değişince
mail gelir, son fiyat ve varsa hata (`sonHata`) dosyaya işlenir.

- **CSS seçici bulmak:** ürün sayfasında fiyata sağ tıklayın → *İncele* →
  vurgulanan öğeye sağ tık → *Copy → Copy selector*.
- Fiyatı tarayıcıda sonradan yüklenen (JavaScript) siteler bu yöntemle
  okunamayabilir — **Elle Test Et** tetikleyicisiyle deneyip `sonHata`
  alanına bakın.
- Bazı siteler otomatik istekleri engeller; `sonHata` alanında `403`
  görürseniz o ürün bu yöntemle takip edilemez.

### 7.3 Fatura ve harcama kaydı (workflow 07)

Konu veya gövdesinde *fatura, ekstre, dekont, ödeme, tahsilat, abonelik*
geçen maillerden TL tutarı ayıklanır ("toplam/tutar/ödenecek" yakınındaki
değer tercih edilir) ve `local-files/harcamalar.json` dosyasına eklenir.
Her ayın 1'inde 08:10'da önceki ayın gönderene göre dökümü mail olarak gelir.

- Anahtar kelimeleri workflow'daki **Fatura mı?** düğümünden düzenleyin.
- Aynı fatura (aynı gün + aynı konu) iki kez kaydedilmez.
- Dosya düz JSON'dur: yanlış okunan tutarı elle düzeltebilir, veriyi başka
  bir bütçe uygulamasına kaynak olarak kullanabilirsiniz.

## 8. Takvim özeti, not ve hatırlatma

### 8.1 Günlük takvim özeti (workflow 08)

Her sabah **07:45**'te Google Takvim'inizdeki bugüne ait etkinlikler tek mesajda
gelir: saat aralığı, konum ve varsa Meet bağlantısı. `.env` içinde Telegram
kuruluysa mesaj **Telegram'a**, değilse **mail** olarak gönderilir. Takvimde
etkinlik yoksa mesaj gönderilmez.

Google Takvim credential'ı, Gmail OAuth2 ile aynı yolla kurulur (§4-B); tek
farkı **Library**'de "Google Calendar API"yi etkinleştirmeniz ve n8n'de
**Google Calendar OAuth2 API** credential'ı oluşturmanızdır. Sonra:

1. **Bugünün Etkinlikleri** düğümünde credential'ı seçin, **Calendar** alanından
   takviminizi seçin (varsayılan `primary` = ana takviminiz).
2. Mail yolunu kullanacaksanız **Takvim Özetini Mail At (SMTP)** düğümündeki
   `sizin-adresiniz@gmail.com` alanlarını değiştirin.
3. **Elle Test Et** tetikleyicisiyle deneyin, sonra workflow'u **Active** yapın.

Saati değiştirmek için *Her Sabah 07:45* düğümünü, yarını görmek için
`timeMin`/`timeMax` ifadelerini (`$now` → `$now.plus({ days: 1 })`) düzenleyin.

### 8.2 Not ve hatırlatma (workflow 09)

Notlar ve hatırlatmalar `local-files/notlar.json` dosyasında durur. Workflow üç
işi yapar: webhook'tan not ekleme, listeleme ve **5 dakikada bir** zamanı gelen
hatırlatmaları gönderme (Telegram kuruluysa oraya, yoksa mail).

```bash
# Not ekle (hatirlat alanı isteğe bağlı)
curl -X POST http://localhost:5678/webhook/not \
  -H 'Content-Type: application/json' \
  -d '{"metin":"Çamaşırı as","hatirlat":"18:30"}'

# Sil
curl -X POST http://localhost:5678/webhook/not \
  -H 'Content-Type: application/json' \
  -d '{"islem":"sil","id":3}'

# Listele
curl http://localhost:5678/webhook/notlar
```

`hatirlat` biçimleri: `18:30` (saat geçtiyse yarın) · `yarın 09:00` · `30dk` ·
`2saat` · `25.08 14:00` · ISO tarih (`2026-12-25T14:00:00`). Alanı boş
bırakırsanız düz not olur, bildirim gönderilmez.

Gönderilen hatırlatma `durum: "gonderildi"` olarak işaretlenir, ikinci kez
gelmez. Bildirim en fazla ~5 dakika gecikir; hassaslaştırmak için *Her 5
Dakikada* düğümündeki aralığı 1 dakika yapın.

> Telegram botundan `/hatirlat 18:30 çamaşırı as` yazmak da aynı dosyaya
> hatırlatma ekler (§7.1) — iki workflow tek listeyi paylaşır.

> ⚠️ Bu dosyayı iki workflow da yazabildiği için (bot dakikada bir, hatırlatıcı
> 5 dakikada bir), tam aynı ana denk gelen iki yazma işleminden biri diğerini
> ezebilir. Pratikte nadirdir; şüphelenirseniz `/notlar` ile kontrol edin.

## 9. Günaydın brifingi ve hata nöbetçisi

### 9.1 Günaydın brifingi (workflow 10)

Her sabah **07:30**'da tek bir mesaj: hava durumu, dolar/euro kuru, açık
görevleriniz, bugünün hatırlatmaları ve dünkü harcama toplamı.

Telegram kuruluysa (§7.1) oraya, değilse SMTP mail olarak gider.
**Hiçbir API anahtarı gerekmez** — hava [Open-Meteo](https://open-meteo.com),
kur ise TCMB'nin günlük yayınından okunur.

Konumunuzu `.env` dosyasına yazın (boş bırakılırsa İstanbul kullanılır):

```bash
HAVA_SEHIR=Ankara
HAVA_ENLEM=39.93
HAVA_BOYLAM=32.86
```

Sonra `docker compose up -d` ile n8n'i yeniden başlatın.

> Takvim bilerek dâhil değildir: workflow 08 zaten 07:45'te ayrı bir takvim
> özeti gönderir. İkisini birleştirmek isterseniz 08'in metnini bu workflow'un
> **Brifingi Hazırla** düğümüne taşıyabilirsiniz.
>
> TCMB hafta sonu ve resmî tatillerde kur yayınlamaz; o günlerde **son iş
> gününün** kuru görünür.

### 9.2 Hata nöbetçisi (workflow 11)

Bir workflow bozulduğunda n8n varsayılan olarak **sessiz kalır** — sabah özeti
gelmez, siz de günlerce fark etmezsiniz. Bu workflow o boşluğu kapatır:
herhangi bir workflow hata verdiğinde anında Telegram (yoksa mail) uyarısı
gönderir, hatayı `local-files/hatalar.json` içine yazar (son 200 kayıt) ve aynı
workflow gün içinde tekrar patlarsa *"🔁 Bugün 3. kez"* notunu ekler. Aynı
workflow'un aynı düğümü için en çok **saatte bir** bildirim gelir; 5 dakikada bir
patlayan bir akış telefonunuzu boğmaz, hepsi yine dosyaya yazılır.

**Bunu Active yapmak yetmez.** n8n'de her workflow kendi hata workflow'unu
ayrıca seçer:

1. Workflow 11'i içe aktarın ve **kaydedin**.
2. Diğer workflow'lardan birini açın → sağ üst **⋮ → Settings**.
3. **Error Workflow** listesinden **11 — Hata Nöbetçisi**'ni seçin → **Save**.
4. Aynısını kullandığınız tüm workflow'lar için tekrarlayın.

Denemek için herhangi bir workflow'a geçici bir Code düğümü ekleyip içine
`throw new Error('deneme');` yazın ve elle çalıştırın — uyarı gelmeli.

> Workflow 11'in kendi **Error Workflow** ayarını boş bırakın; nöbetçinin
> nöbetçisi olmaz. Nöbetçi kendisi de asla durmaz: `hatalar.json` bozuksa
> dosyaya yazmayı atlar ama **bildirimi yine gönderir**.

## 10. Haberler, yedekleme ve sayfa takibi

### 10.1 RSS haber özeti (workflow 14)

Takip ettiğiniz beslemeleri her sabah **08:15**'te tarar ve **yalnızca daha
önce göstermediklerini** gönderir. RSS ve Atom desteklenir; hesap, anahtar
veya kayıt gerekmez.

Kaynakları `local-files/rss-kaynaklar.json` dosyasına yazın:

```json
{ "kaynaklar": [
  { "ad": "BBC News Türkçe", "url": "https://feeds.bbci.co.uk/turkce/rss.xml" },
  { "ad": "Kendi blogum",    "url": "https://ornek.com/feed" }
] }
```

Görülen bağlantılar `local-files/rss-durum.json` içinde tutulur, bu yüzden aynı
haber iki kez gelmez.

> **İlk çalıştırma sessizdir:** mevcut haberler "görüldü" diye işaretlenir,
> yüzlerce eski haber gönderilmez. Bildirimler ikinci turdan itibaren başlar.

İsteğe bağlı olarak başlıkları yerel AI'ya özetletebilirsiniz — `.env`
dosyasına `RSS_AI_OZET=1` yazın (Ollama açık olmalı, §11). Ollama kapalıysa
özet atlanır, haber listesi yine gelir.

### 10.2 Otomatik yedekleme (workflow 15)

Her gece **03:00**'te `local-files/` klasöründeki bütün `.json` dosyalarını
tarihli bir klasöre kopyalar:

```
local-files/yedek/2026-09-12-gorevler.json
local-files/yedek/2026-09-12-notlar.json
…
```

Yedekler `local-files/yedek/` klasöründe, dosya adının başında tarihle durur.
Bu klasör depoyla birlikte gelir — n8n'in dosya yazma düğümü var olmayan bir
klasörü kendiliğinden oluşturmadığı için tarih klasör adı değil dosya adıdır.

Workflow'ların kendisi n8n'in veritabanında durur. Onları da yedeklemek
isterseniz panelde **profil → Settings → n8n API → Create an API key** deyip
anahtarı `.env` dosyasına `N8N_API_KEY=...` olarak yazın; artık her gece
`yedek/<tarih>-workflows.json` da oluşur. Anahtar boşsa bu adım sessizce
atlanır.

> ⚠️ **Bu bir dış yedek değildir** — aynı diskte durur. `local-files/`
> klasörünü ayrıca harici bir diske veya bulut yedeğinize dâhil edin (§16).

Yedekler birikir; ayda bir temizlemek için:

```bash
find local-files/yedek -type f -name '*.json' -mtime +30 -delete
```

Geri yükleme: ilgili dosyayı `yedek/` klasöründen tarihsiz adıyla köke
kopyalayın:

```bash
cp local-files/yedek/2026-09-12-gorevler.json local-files/gorevler.json
```

### 10.3 Sayfa değişiklik takibi (workflow 16)

Fiyat takibinin (workflow 06) genel hâli: sayı değil **metin** izler. Bir
duyuru sayfası, iş ilanı listesi, kontenjan tablosu ya da "stokta yok" yazısı
değiştiğinde haber verir. Kontrol **6 saatte bir** yapılır.

`local-files/sayfa-takibi.json`:

```json
{ "sayfalar": [
  { "ad": "Duyurular",
    "url": "https://ornek.com/duyurular",
    "secici": ".duyuru-listesi" }
] }
```

`secici` isteğe bağlıdır — yazılmazsa sayfanın tamamı (`body`) izlenir. Ancak
tüm sayfayı izlerseniz reklam, tarih, sayaç gibi her yüklemede değişen parçalar
yüzünden sürekli uyarı alırsınız; **doğru seçiciyi vermek önemlidir**.
Seçiciyi bulmak için sayfayı tarayıcıda açın → ilgili bölüme sağ tık →
**İncele** → işaretli satıra sağ tık → **Copy → Copy selector**.

> İlk kontrol sessizdir (başlangıç durumu kaydedilir). İçerik JavaScript ile
> yükleniyorsa — workflow 06'daki gibi — bu yöntemle izlenemez; bu durumda
> `sayfa-takibi.json` içindeki `sonHata` alanı sebebi yazar.

## 11. Opsiyonel: Yerel AI (Ollama)

Mail özetini "insan gibi" yazsın ama veriler makineden çıkmasın istiyorsanız:

```bash
docker compose --profile ai up -d
docker exec -it ollama ollama pull qwen2.5:3b   # tek seferlik, ~2 GB
```

Sonra `04-yerel-ai-ozet-ollama` workflow'unu açıp **Execute workflow** deyin —
örnek metnin özeti son düğümde görünür. Kendi verinize bağlamak için
workflow'daki nota bakın (örn. 02'nin özetini Ollama'ya yazdırmak).
Türkçesi daha iyi/kötü modeller için `llama3.2:3b`, `gemma2:2b` gibi
alternatifleri deneyebilirsiniz.

## 12. Yerel AI sohbet ve link özetleyici

Bu iki workflow, §11'de kurduğunuz Ollama'yı günlük kullanıma bağlar. Sorunuz
da cevabı da bilgisayarınızdan çıkmaz.

Hangi modelin kullanılacağını `.env` içindeki `OLLAMA_MODEL` belirler
(varsayılan `qwen2.5:3b`).

### 12.1 Yerel AI sohbet (workflow 12)

```bash
# Soru sor
curl -s -X POST http://localhost:5678/webhook/ai \
  -H 'Content-Type: application/json' \
  -d '{"soru": "Kısaca n8n nedir?"}'

# Sohbet geçmişini temizle
curl -s -X POST http://localhost:5678/webhook/ai \
  -H 'Content-Type: application/json' \
  -d '{"komut": "sifirla"}'
```

Sohbet hatırlanır: `local-files/sohbet.json` içinde oturum başına son 100 mesaj
saklanır, modele son 10 tur gönderilir. `{"soru": "...", "oturum": "is"}`
diyerek ayrı sohbetler tutabilirsiniz.

İlk soru modeli belleğe yüklediği için yavaştır (30 saniyeyi bulabilir),
sonrakiler hızlanır. Model cevap veremezse **geçmiş bozulmaz** — ne soru ne
cevap dosyaya yazılır.

### 12.2 Link özetleyici (workflow 13)

```bash
# Bağlantı ekle
curl -s -X POST http://localhost:5678/webhook/oku \
  -H 'Content-Type: application/json' \
  -d '{"url": "https://ornek.com/yazi", "etiket": "iş"}'

# Okuma listesini görüntüle
curl -s http://localhost:5678/webhook/okunacaklar
```

Sayfa indirilir, metni ayıklanır, yerel AI kısa bir özet çıkarır ve hepsi
`local-files/okunacaklar.json` içine kaydedilir. Ollama kapalı olsa bile
çalışır: özet üretilmez ama başlık, adres ve sayfanın kendi açıklaması
kaydedilir. Aynı adres ikinci kez gönderilirse yeniden indirilmez.

İçerik JavaScript ile yükleniyorsa metin ayıklanamaz; bu durumda model
**bilerek çağrılmaz** (uydurma özet üretmesin diye), bağlantı yine listeye
girer.

### 12.3 Telegram'dan kullanmak

Workflow 05'teki bota şunları yazabilirsiniz:

| Komut | Ne yapar |
|---|---|
| `/ai <soru>` | Soruyu yerel modele sorar, cevabı Telegram'a gönderir |
| `/aisifirla` | O sohbetin geçmişini temizler |
| `/oku <adres>` | Sayfayı özetler ve okuma listesine ekler |

**Tek seferlik ayar gerekir.** Workflow 05'i açın, tuvalin altındaki
*AI Workflow'una İlet* ve *Link Workflow'una İlet* düğümlerine tıklayıp
**Workflow** listesinden 12 ve 13 numaralı workflow'ları seçin, kaydedin.
Bu adım atlanırsa yalnızca bu iki komut çalışmaz; bot diğer her şeye cevap
vermeye devam eder.

> Bu çağrılar **cevabı beklemeden** yapılır. Sebebi: `docker-compose.yml`
> içinde çalıştırmalar sıraya alınmıştır (`N8N_CONCURRENCY_PRODUCTION_LIMIT=1`,
> §16). Bot cevabı bekleseydi, beklediği workflow sıraya girip hiç
> başlayamazdı. Bu yüzden bot önce *"🤔 Düşünüyorum…"* der, cevabı 12 numaralı
> workflow ayrıca gönderir.

## 13. Geliştirici paketi (workflow 17–21)

Bu beş workflow yazılım geliştirirken işe yarayan şeyleri yapar ve üçünü de
aynı anda destekler: **iPhone** (Telegram), **Mac** ve **Windows** (terminal,
tarayıcı, kısayol). Hepsi yereldir; veri dışarı çıkmaz.

| # | Workflow | Ne verir | Gereken |
|---|---|---|---|
| 17 | Servis nöbetçisi | Siteniz/API'niz düşünce anında haber | — |
| 18 | GitHub nöbetçisi | İnceleme bekleyen PR, kırık CI, atanmış issue | `GITHUB_TOKEN` |
| 19 | Kod parçacığı kasası | Komutlarınız her cihazdan erişilebilir | — |
| 20 | Geliştirici araç kutusu | uuid · base64 · JWT · cron · JSON · SHA-256 | — |
| 21 | Webhook yakalayıcı | Gelen isteği olduğu gibi görmek | — |

### 13.1 Servis nöbetçisi (workflow 17)

`local-files/servisler.json` içindeki adresleri **5 dakikada bir** yoklar.

```json
{ "servisler": [
  { "ad": "API sağlık", "url": "https://api.ornek.com/health",
    "beklenenKod": 200, "icerir": "ok", "esik": 2 }
] }
```

| Alan | Anlamı |
|---|---|
| `beklenenKod` | Bu koddan farklı yanıt gelirse arıza (varsayılan `200`) |
| `icerir` | Yanıtın içinde geçmesi gereken metin — boşsa kontrol edilmez |
| `esik` | Kaç üst üste başarısız yoklamadan sonra uyarı (varsayılan `2`) |
| `zamanAsimi` | Milisaniye (varsayılan `15000`) |

**Uyarı yalnızca durum değişince gider:** servis düşünce bir kez, düzelince bir
kez ("*3 sa 12 dk kapalı kaldı*"). Aradaki turlarda telefonunuz susar. Anlık ağ
takılmaları `esik` sayesinde elenir.

```bash
curl http://localhost:5678/webhook/servisler   # o anki durum (JSON)
```
Telegram'dan: `/servis`

### 13.2 GitHub nöbetçisi (workflow 18)

**15 dakikada bir** beş sorgu çalıştırır ve yalnızca **yeni** olanları bildirir:

| | |
|---|---|
| 🔍 | İncelemenizi bekleyen PR'lar |
| 🔴 | CI'ı kırık kendi PR'larınız (`status:failure`) |
| ✅ | Onaylanmış, birleştirilmeyi bekleyen PR'larınız |
| 📌 | Size atanmış issue'lar |
| 📣 | Adınızın geçtiği konular |

**Kurulum.** GitHub → *Settings → Developer settings → Personal access tokens*
ile **okuma yetkili** bir token üretin (classic için `repo` + `notifications`;
yalnızca açık depolar için yetkisiz token da yeter), `.env` dosyasına yazın:

```bash
GITHUB_TOKEN=ghp_...
GITHUB_KULLANICI=            # boşsa token'ın sahibi (@me) izlenir
```
sonra `docker compose up -d`. Token boşsa workflow **sessizce** durur.

İlk tarama bilerek sessizdir (mevcut 40 PR birden telefonunuza düşmesin diye).
Bir sorgu hata verirse o kategorinin işaretleri korunur — sorun geçince eski
kayıtlar "yeni" sanılıp tekrar bildirilmez.

Telegram'dan: `/pr` → son taramanın tam dökümü.

### 13.3 Kod parçacığı kasası (workflow 19)

Bir kez yazdığınız komutu bir daha aramayın; `local-files/parcacikalar.json`
dosyasında durur.

```bash
# Kaydet (Mac/Linux/WSL)
curl -X POST http://localhost:5678/webhook/kod \
  -H 'Content-Type: application/json' \
  -d '{"baslik":"Portu dinleyeni bul","dil":"bash","etiket":"ağ",
       "kod":"lsof -i :5678"}'

# Ara — başlık, etiket, dil ve kod içinde arar
curl 'http://localhost:5678/webhook/kodlar?ara=port'

# Doğrudan panoya (Mac: pbcopy · Windows: clip)
curl -s 'http://localhost:5678/webhook/kodlar?id=1&sade=1' | pbcopy
```

Telegram'dan:

```
/kod docker          → arar, ilk 5 sonucu listeler
/kodgetir 3          → #3'ü kod bloğu olarak gönderir (dokun-kopyala)
/kodkaydet Yedek al #pg
pg_dump -Fc veritabani > yedek.dump
/kodsil 3
```
İlk satır başlık, ikinci satırdan itibaren kodun kendisidir; başlıktaki `#etiket`ler
ayıklanır. Arama puanlıdır: **başlık > etiket/dil > kod içi**, eşitlikte çok
kullanılan öne geçer.

### 13.4 Geliştirici araç kutusu (workflow 20)

Telefonda base64 çözmek ya da JWT'nin içine bakmak için "online decoder"
sitelerine gitmeye gerek yok — hepsi burada, **internetsiz ve saf JavaScript**:

| İşlem | Örnek |
|---|---|
| `uuid` | `/arac uuid` |
| `b64` | `/arac b64 bWVyaGFiYQ==` (kodlamayı/çözmeyi kendi anlar) |
| `jwt` | `/arac jwt eyJhbGciOi…` → başlık, gövde, `exp` süresi geçmiş mi |
| `zaman` | `/arac zaman 1735689600` → ISO, yerel saat, "625 gün önce" |
| `json` | `/arac json {"a":1,}` → hatanın satır ve sütunu |
| `sha256` | `/arac sha256 merhaba` |
| `parola` | `/arac parola 24` |
| `url` | `/arac url merhaba dünya` |
| `cron` | `/arac cron 30 9 * * 1-5` → *"saat 09:30, Pazartesi-Cuma günleri arası"* + sonraki 3 çalışma |
| `slug` | `/arac slug Çağrı Günlüğü` → `cagri-gunlugu` |
| `hex` | `/arac hex 0xff` → onluk, ikilik, sekizlik |

```bash
curl 'http://localhost:5678/webhook/arac?islem=uuid'
curl -X POST http://localhost:5678/webhook/arac \
  -H 'Content-Type: application/json' -d '{"islem":"cron","veri":"0 */4 * * *"}'
```

> `jwt` **imzayı doğrulamaz** (anahtar gerekir, burada bilerek yok) — içeriği
> okunur hâle getirir. `parola` mümkünse `crypto.getRandomValues` kullanır,
> kullanamazsa çıktının altında bunu açıkça söyler.

### 13.5 Webhook yakalayıcı (workflow 21)

Kendi "request bin"iniz: bir servisin gerçekte **ne gönderdiğini** görün.

```bash
# Test edeceğiniz uygulamaya bu adresi verin
http://localhost:5678/webhook/yakala

curl -X POST 'http://localhost:5678/webhook/yakala?etiket=stripe' \
  -H 'X-Imza: abc' -d '{"olay":"odeme.basarili"}'

curl 'http://localhost:5678/webhook/istekler?adet=5'   # son 5 istek
curl 'http://localhost:5678/webhook/istekler?id=3'     # tek isteğin tamamı
```

- `?etiket=stripe` → isteği adlandırır, sonra süzebilirsiniz.
- `?kod=500` → yanıt kodunu seçer (gönderen tarafın hata yolunu denemek için).
- Son **50** istek tutulur; gövde 4 000 karakterde kırpılır.
- **Gizli başlıklar maskelenir**: `Authorization`, `Cookie`, `X-Api-Key` ve
  içinde `token`/`secret`/`imza` geçen başlıklar ilk 6 karakter dışında
  saklanır — telefona düşen ayrıntıda gerçek anahtarınız görünmez.

Telegram'dan: `/istekler` · `/istek 3` · `/istektemizle`

### 13.6 Telegram bağlantısı (tek seferlik ayar)

`/servis`, `/pr`, `/kod`, `/arac` ve `/istekler` komutlarının çalışması için
workflow 05'teki beş **… Workflow'una İlet** düğümünü açıp **Workflow**
listesinden hedefini seçin:

| Düğüm | Hedef |
|---|---|
| *Servis Workflow'una İlet* | 17 — Servis Nöbetçisi |
| *GitHub Workflow'una İlet* | 18 — GitHub Nöbetçisi |
| *Kod Workflow'una İlet* | 19 — Kod Parçacığı Kasası |
| *Araç Workflow'una İlet* | 20 — Geliştirici Araç Kutusu |
| *İstek Workflow'una İlet* | 21 — Webhook Yakalayıcı |
| *Olay Workflow'una İlet (Bot)* | 27 — Canlı Hata Analisti |
| *Kuyruk Workflow'una İlet (Bot)* | 28 — İş Kuyruğu |
| *Fiş Workflow'una İlet* | 29 — Fiş Fotoğrafından Harcama |

⚠️ n8n 2.x'te hedefi **boş** bırakılan tek bir düğüm bile botun tamamını
durdurur ("Parameter Workflow is required"). Kullanmayacağınız düğümleri sağ
tık → **Deactivate** ile devre dışı bırakın. Hedef workflow'ların da
yayınlanmış (**Publish** / Active) olması gerekir.

## 14. Kişisel takip paketi (workflow 22–26)

Tekrarlanan, zamana yayılan işler için beş workflow. Hepsi yereldir,
credential gerektirmez; Telegram kuruluysa bildirim oraya, değilse mail
olarak gider. Tasarım ayrıntıları: [`YENI-OZELLIKLER.md`](YENI-OZELLIKLER.md).

**Telegram'sız kullanım:** `.env`'e `BILDIRIM_MAIL=adresiniz` yazıp
`docker compose up -d`, sonra her workflow'un **… Mail At (SMTP)** düğümünde
SMTP credential'ını seçin (§4-A). Telegram kuruluysa yalnız Telegram'a gider
(çift bildirim olmaz). Telegram da `BILDIRIM_MAIL` da boşsa bildirim anında
workflow *"Bildirim gönderilemedi … BILDIRIM_MAIL boş"* hatasıyla durur
(Executions'ta ve workflow 11'de görünür); durum dosyasına "gönderildi" yazılmaz,
bir sonraki çalışmada yeniden dener.

| # | Workflow | Ne verir | Telegram |
|---|---|---|---|
| 22 | Alışkanlık takibi | 🔥 Seri, son 7 gün, akşam hatırlatması | `/aliskanlik` · `/yaptim 2` |
| 23 | Bütçe nöbetçisi | Limit, kalan, günlük harcanabilir, %80/%100 uyarısı | `/butce` · `/butce limit 20000` |
| 24 | Abonelik ve düzenli ödemeler | Ödemeden 3 gün önce hatırlatma, aylık yük | `/abonelik` · `/abonelik ekle …` |
| 25 | Önemli tarihler | Doğum günü/yıl dönümü, 7 ve 1 gün önceden | `/tarihler` · `/tarih ekle …` |
| 26 | Haftalık rapor | Son 7 gün + önümüzdeki 7 gün, tek mesaj | `/hafta` |

Telegram komutları için workflow 05'teki ilgili **… Workflow'una İlet**
düğümünde hedefi bir kez seçin (§13.6'daki ayarın aynısı): *Alışkanlık* → 22,
*Bütçe* → 23, *Abonelik* → 24, *Tarih* → 25, *Rapor* → 26.

### 14.1 Alışkanlık takibi (workflow 22)

Görev listesinden farkı: alışkanlık tamamlanınca kaybolmaz, **her gün** için
ayrı işaret tutulur ve kaç gündür aralıksız yaptığınız sayılır.

```
/aliskanlik ekle Su iç (2 L)
/aliskanlik ekle 10 dk kitap
/yaptim 1            → bugün işaretle
/yaptim kitap        → adın bir parçası da olur
/yaptim 2 dün        → dün unuttuysanız
/aliskanlik          → liste
/aliskanlik geri 1 · /aliskanlik sil 1
```

`/aliskanlik` çıktısı:

```
🔥 Alışkanlıklar — bugün 1/2
✅ #1 Su iç (2 L)  ●●●○●●●  🔥3
⬜ #2 10 dk kitap  ●●●●●●○  🔥6
```

- **Seri kuralı:** bugün işaretliyse bugünden, değilse **dünden** geriye
  kesintisiz gün sayısı — akşam henüz yapmadığınız alışkanlığın serisi gün
  bitene kadar bozulmuş görünmez.
- **Her akşam 21:00** yapılmayanları tek mesajda hatırlatır
  (*"🔥 6 günlük seri bozulmasın"*). Hepsi tamamsa **sessiz** kalır; aynı gün
  ikinci kez yazmaz.
- Veriler `local-files/aliskanliklar.json` dosyasında; alışkanlık başına son
  400 gün tutulur.

```bash
curl -X POST http://localhost:5678/webhook/aliskanlik \
  -H 'Content-Type: application/json' -d '{"metin":"yaptim 1"}'
curl -X POST http://localhost:5678/webhook/aliskanlik -H 'Content-Type: application/json' -d '{}'   # liste (JSON)
```

### 14.2 Bütçe nöbetçisi (workflow 23)

Harcama kaydı (07, `/harcama`) zaten var; eksik olan **sınırdı**. Bu workflow
`harcamalar.json`'u yalnızca okur ve bu ayı limitlerinizle karşılaştırır.

```
/butce limit 20000              → aylık genel limit
/butce limit Market 6000        → kategori limiti (yoksa oluşturur)
/butce anahtar Market migros,a101
/butce sil Market
/butce                          → durum
```

`/butce` çıktısı:

```
🎯 Bütçe — Eylül 2026 (23/30. gün, 41 kayıt)
Genel ▓▓▓▓▓▓░░░░ %64
  12.720 TL / 20.000 TL · kalan 7.280 TL · günde 910 TL

Kategoriler:
• Market ▓▓▓▓▓▓▓▓░░ %81 — 4.860 TL / 6.000 TL
• Ulaşım: 320 TL (limitsiz)
• Diğer: 7.540 TL

Ay sonu tahmini: 16.591 TL
```

- **Kategori eşleşmesi:** harcamanın açıklamasında (`konu`) ya da
  gönderende (`kimden`) kategorinin adı veya anahtar kelimelerinden biri
  geçiyorsa o kategoriye sayılır; ilk eşleşen kazanır. Örnek dosyada Market,
  Yeme-içme, Ulaşım ve Fatura için hazır kelimeler var.
- **Her akşam 20:00** genel ve kategori limitleri için %80 ve %100
  eşiklerini kontrol eder. Her eşik **ayda bir kez** bildirilir; ay değişince
  sıfırlanır.
- "Günde X TL" = kalan tutar ÷ bugün dahil ayın kalan günleri.
- Yalnızca TL harcamalar sayılır.

```bash
curl http://localhost:5678/webhook/butce          # durum (JSON)
curl -X POST http://localhost:5678/webhook/butce \
  -H 'Content-Type: application/json' -d '{"metin":"limit 20000"}'
```

### 14.3 Abonelik ve düzenli ödemeler (workflow 24)

Workflow 09'daki hatırlatma **tek seferliktir**; her ay tekrarlanan ödeme için
her ay yeniden kurmak gerekir. Bu workflow'da ödemeyi bir kez tanımlarsınız.

```
/abonelik ekle Netflix 229,99 15          → her ayın 15'i
/abonelik ekle Kira 15.000 1              → her ayın 1'i
/abonelik ekle Alan adı 450 yillik 14.03  → her yıl 14 Mart
/abonelik                                 → liste
/abonelik sil 3
```

`/abonelik` çıktısı (sıradaki ödemeye göre sıralı):

```
💳 Düzenli ödemeler — aylık yük 15.267 TL (yıllık 183.210 TL)
• #2 Kira — 15.000 TL · her ayın 1. günü → 8 gün sonra (1 Ekim)
• #1 Netflix — 229,99 TL · her ayın 15. günü → 22 gün sonra (15 Ekim)
• #3 Alan adı — 450 TL · her yıl 14 Mart → 172 gün sonra (14 Mart)
```

- **Her sabah 09:30**, sıradaki ödemesine 3 gün ya da daha az kalanları tek
  mesajda hatırlatır; gününde "💳 **Bugün**" diye tekrar yazar. Her ödeme
  tarihi için hatırlatma bir kez gider.
- **Ayın son günü kuralı:** `31` girilen ödeme 30 çeken ayda 30'unda,
  Şubat'ta 28/29'unda sayılır — hiçbir ay atlanmaz.
- Kaç gün önceden hatırlatılacağı (`onceden`) ve ödemeyi silmeden durdurmak
  (`"aktif": false`) `local-files/abonelikler.json` dosyasından ayarlanır.
- **Bilerek yok:** ödeme günü harcamalara otomatik kayıt. Çekim tarihi ve
  tutarı bankaya göre kayabiliyor; ödedikten sonra `/harcama` ile kaydedin —
  böylece bütçe nöbetçisi (§14.2) de görür.

```bash
curl -X POST http://localhost:5678/webhook/abonelik \
  -H 'Content-Type: application/json' -d '{"metin":"ekle Spotify 59,99 1"}'
```

### 14.4 Önemli tarihler (workflow 25)

Asıl lazım olan "bugün doğum günü" değil, hediye alacak zaman bırakan "bir
hafta sonra doğum günü" mesajıdır. Tarihi bir kez girersiniz; her yıl
kendiliğinden gelir.

```
/tarih ekle 14.03.1964 Annemin doğum günü    → yıl varsa yaşı da yazılır
/tarih ekle 02.06 Evlilik yıl dönümü         → yılsız da olur
/tarihler                                    → yaklaşan 10 tarih
/tarih sil 3
```

Sabah gelen mesaj:

```
🎂 Bugün: Kızımın doğum günü — 6 yaşına giriyor!
💍 7 gün sonra (30 Eylül): Evlilik yıl dönümü — 5. yıl
```

- **Tür** addan anlaşılır: "doğum" → 🎂 (yaş), "yıl dönümü"/"evlilik" → 💍
  (kaçıncı yıl), diğerleri 📅.
- **Her sabah 08:30**: gününde ve 7 gün / 1 gün kala. Kişiye özel pencere
  için `local-files/tarihler.json` içinde `"onceden": [14, 3, 1]` yazın.
- 29 Şubat doğumlular artık olmayan yıllarda 28 Şubat'ta hatırlatılır.

```bash
curl -X POST http://localhost:5678/webhook/tarih \
  -H 'Content-Type: application/json' -d '{"metin":"ekle 02.06 Evlilik yıl dönümü"}'
```

### 14.5 Haftalık rapor (workflow 26)

Her workflow kendi bildirimini gönderiyor; bu workflow **geriye dönüp
bakar**. Her Pazar 20:00'de tek mesaj:

```
📊 Haftalık rapor — 17 Eylül – 23 Eylül

✅ Görevler
1 tamamlandı · 2 eklendi · 1 açık
✓ Vergi beyannamesi

💸 Harcama
2.260 TL, 2 kayıt (geçen hafta 1.500 TL, ▲ %51)
• 1.840 TL — Migros
• 420 TL — Opet akaryakıt

🎯 Bütçe
Bu ay %19 — 3.760 TL / 20.000 TL (ayın 23/30. günü)

🔥 Alışkanlık
🏆 Su iç: 7/7 · 🔥12
• 10 dk kitap: 4/7 · 🔥2

📅 Önümüzdeki 7 gün
25 Eyl Cum · ⏰ Dişçi randevusu
28 Eyl Pzt · 💍 Evlilik yıl dönümü (5. yıl)
```

- Diğer workflow'ların dosyalarını **yalnızca okur**; hiçbir şeye yazmaz,
  kurulum gerektirmez.
- Dosyası olmayan bölüm **atlanır** (örneğin alışkanlık kullanmıyorsanız o
  bölüm hiç görünmez). Dosyası bozuk bölüm "okunamadı" diye yazılır, rapor
  yine gider. Kapalı servis varsa 🩺 bölümü eklenir.
- İstendiği an: Telegram'da `/hafta`, terminalde
  `curl http://localhost:5678/webhook/hafta` (JSON).

## 15. iPhone, Mac ve Windows'tan kullanmak

Panel `127.0.0.1`'e bağlıdır, yani telefon paneli göremez. Buna rağmen her şeyi
telefondan kullanabilirsiniz: **Telegram botu dışarıya hiçbir kapı açmadan
çalışır** (bot, Telegram'ı yoklar; içeriye bağlantı gelmez).

### 15.1 iPhone — Telegram (önerilen, ek ayar yok)

| Komut | Ne yapar |
|---|---|
| `/servis` | İzlenen servisler ayakta mı |
| `/pr` | GitHub: inceleme bekleyen, CI kırık, atanmış |
| `/kod docker` · `/kodgetir 3` | Kasada arama · kod bloğunu getirme |
| `/kodkaydet Başlık` ⏎ kod | Kasaya ekleme |
| `/arac uuid` · `/arac jwt …` | Araç kutusu |
| `/istekler` · `/istek 3` | Yakalanan webhook istekleri |
| `/aliskanlik` · `/yaptim 2` | Alışkanlık serileri · bugünü işaretleme |
| `/butce` · `/butce limit 20000` | Bütçe durumu · limit koyma |
| `/abonelik` · `/abonelik ekle Netflix 229,99 15` | Düzenli ödemeler · aylık yük |
| `/tarihler` · `/tarih ekle 14.03 …` | Yaklaşan doğum günleri, yıl dönümleri |
| `/hafta` | Haftalık rapor (istendiği an) |
| `/is tur=kucuk-kod web-app: …` · `/kuyruk` | İş kuyruğu (28): maddelere böler, türe göre ajan seçilir |
| `/incele 4 onay` · `reddet` · `duzelt <not>` | Son kontrolün onaylamadığı maddeye karar |
| `/pr 4` | İş #4'ün `oto/is-4` dalından taslak PR (çalıştırıcı açar; merge sizde) |
| `/ajanlar` | Hangi ajan kullanım limitinde, ne zaman açılır |
| `/yorumlar` · `/magaza` · `/github` · `/brifing` · `/y <komut>` | yerelai'ye iletilir (`.env`: `YERELAI_URL`, `YERELAI_ANAHTARI`) |
| `/yardim` | Tüm komutlar |

Uyarılar (servis düştü, PR bekliyor) siz bir şey yapmadan gelir.
Telegram'ı kurmadıysanız aynı uyarılar SMTP ile mail olarak gider.

### 15.2 Mac ve Windows — terminal

Bilgisayarınızın kendisinde panel açık olduğu için uçları doğrudan çağırın.
Kullandığınız kabuğa birkaç kısayol tanımlamak işi iyice kısaltır:

```bash
# ~/.zshrc  ya da  ~/.bashrc   (Mac / Linux / WSL)
kod()  { curl -s "http://localhost:5678/webhook/kodlar?ara=$1" | jq -r '.[] | "#\(.id) \(.baslik)"'; }
kodal(){ curl -s "http://localhost:5678/webhook/kodlar?id=$1&sade=1" | pbcopy; echo "panoya kopyalandı"; }
arac() { curl -s "http://localhost:5678/webhook/arac?islem=$1&veri=$2" | jq -r .sonuc; }
```

```powershell
# Windows PowerShell profili:  notepad $PROFILE
function kod  { param($q) (Invoke-RestMethod "http://localhost:5678/webhook/kodlar?ara=$q") |
                          ForEach-Object { "#$($_.id) $($_.baslik)" } }
function kodal { param($id) (Invoke-RestMethod "http://localhost:5678/webhook/kodlar?id=$id&sade=1") | Set-Clipboard }
function arac { param($i,$v) (Invoke-RestMethod "http://localhost:5678/webhook/arac?islem=$i&veri=$v").sonuc }
```

Tarayıcı da yeter: `localhost:5678/webhook/arac?islem=zaman&veri=1735689600`
adresini yer imi yapabilirsiniz.

### 15.3 iPhone — Kısayollar (aynı Wi-Fi'da, isteğe bağlı)

Telegram yerine doğrudan HTTP çağırmak isterseniz önce paneli ev ağınıza
açmanız gerekir (§6'daki adımlar: compose'ta `"5678:5678"` +
`N8N_SECURE_COOKIE=false`). Sonra:

1. **Kısayollar** → yeni kısayol → *URL İçeriğini Al*
2. URL: `http://192.168.1.20:5678/webhook/kod` (kendi yerel IP'niz)
3. Yöntem `POST`, İstek Gövdesi `JSON`, alanlar: `baslik`, `kod`
   → `baslik` için *Her Seferinde Sor*
4. Ana ekrana ekleyin; **Paylaş sayfasında göster** seçeneğini açarsanız
   Safari'de seçtiğiniz metni tek dokunuşla kasaya atabilirsiniz.

> 🔒 Bu adımdan sonra panel ev ağınızdaki herkese açıktır. Ev ağı dışında
> kullanmayın; dilerseniz Webhook düğümlerine *Authentication → Header Auth*
> ekleyip aynı başlığı kısayola da koyun.

### 15.4 Hangisi nerede çalışır?

| | iPhone | Mac | Windows |
|---|:---:|:---:|:---:|
| Telegram komutları | ✅ | ✅ | ✅ |
| Uyarı/bildirim almak | ✅ | ✅ | ✅ |
| `curl` / PowerShell uçları | ⚠️ LAN gerekir (§15.3) | ✅ | ✅ |
| n8n paneli | ⚠️ LAN gerekir | ✅ | ✅ |

## 16. Verileriniz nerede? Yedekleme

| Veri | Yer |
|---|---|
| Workflow'lar, çalıştırma geçmişi, hesap | Docker volume `n8n_data` içindeki SQLite DB |
| Mail şifreleri / OAuth token'ları | Aynı DB'de, `N8N_ENCRYPTION_KEY` ile **şifreli** |
| Görevler, fiyat listesi, harcamalar, notlar | `local-files/*.json` (düz dosyalar, sizde) |
| AI modelleri | Docker volume `ollama_data` |

### Şifreli tam yedek — Mac ve Windows arasında taşınabilir

| | Mac / Linux | Windows |
|---|---|---|
| Yedek al (GitHub'a) | `./araclar/yedekle.sh` | `araclar\yedekle.bat` |
| Geri yükle (GitHub'dan) | `./araclar/geri-yukle.sh` | `araclar\geri-yukle.bat` |
| USB'ye / klasöre | `./araclar/yedekle.sh /Volumes/USB` | `araclar\yedekle.bat E:\n8n-yedek` |
| USB'den / klasörden | `./araclar/geri-yukle.sh /Volumes/USB` | `araclar\geri-yukle.bat E:\n8n-yedek` |

Yedek **tek bir şifreli dosyadır** (`n8n-yedek-<tarih>.enc`, AES-256, sizin
parolanızla). İçinde n8n verisi (hesap, workflow'lar, credential'lar),
okunabilir `workflows.json`, `local-files/` ve `.env` vardır. Şifreleme
bilgisayardaki bir araçla değil n8n Docker imajının içinde yapılır; bu yüzden
**Mac'te alınan yedek Windows'ta, Windows'ta alınan Mac'te açılır**.
**Parolayı unutursanız yedek açılmaz** — bir şifre yöneticisinde saklayın.

**Nereye gider?** Argümansız çalıştırınca GitHub'daki **özel** `n8n-yedek`
deposuna. Ek program gerekmez, yalnızca git (Windows'ta Git for Windows).

1. Bir kez: GitHub'da `n8n-yedek` adında **Private** bir depo açın (boş
   kalabilir). Adres bu reponun adresinden türetilir
   (`…/n8n-local` → `…/n8n-yedek`); başka bir depo için `N8N_YEDEK_REPO`
   ortam değişkenini ayarlayın.
2. Depoda son **10** yedek tutulur; geçmiş her gönderimde tek commit'e
   indirildiği için depo büyümez. Yerel kopyası `.yedek-deposu/` klasöründedir
   (git'e girmez).
3. İki makine aynı anda yedek gönderirse sonradan gelen diğerinin üzerine
   yazmaz, durur ve tekrar çalıştırmanızı söyler.

Klasör verirseniz (USB, harici disk) yedek oraya gider ve sürüm başına bir
kez `imaj/n8n-<sürüm>.tar.gz` de konur: n8n programının kendisi (GitHub'ın
100 MB dosya sınırı yüzünden depoya konmaz). Geri yükleme imajı makinede
bulamazsa önce bu dosyayı, o da yoksa internetten indirmeyi dener — indirme
sunucusu bir gün kapansa bile n8n kurulabilsin diye bir kez USB'ye almanız
iyi olur.

**Yeni bir bilgisayara taşımak:** Docker Desktop'ı kurup açın → repoyu
klonlayın → geri yükleme betiğini çalıştırın, parolayı girin. Betik en yeni
yedeği çeker, `.env`'i ve verileri yerine koyar, n8n'i başlatır; aynı hesapla
girersiniz. Makinede zaten n8n verisi varsa önce onay ister; farklı bir
`.env` varsa `.env.onceki-<tarih>` olarak saklar.

> İki bilgisayar kendiliğinden **senkronize olmaz**: çalıştığınız makineden
> çıkarken yedek alın, diğerine geçince geri yükleyin. Yedek alırken n8n
> birkaç saniye durdurulup yeniden başlatılır (veritabanı tutarlı kopyalansın
> diye). Workflow 15'in gecelik `local-files` yedeğinden farkı: bu, her şeyi
> içeren ve başka makineye taşınabilen yedektir.

Elle yedek almak için:

```bash
docker compose stop n8n
docker run --rm -v n8n_n8n_data:/veri -v "$PWD":/yedek alpine \
  tar czf /yedek/n8n-yedek.tar.gz -C /veri .
docker compose start n8n
```

`.env` dosyasını (şifreleme anahtarını) ve `local-files/` klasörünü de aynı
yedeğe koyun. Geri yükleme aynı komutun `tar xzf` hâlidir.

`docker compose down` veriyi **silmez**; volume'lar durur. Veriyi bilerek
silmek isterseniz: `docker compose down -v` (geri dönüşü yoktur).

> **`local-files/*.json` dosyaları hakkında iki not.** Görev listesini hem
> webhook (03) hem Telegram botu (05) yazdığı için compose'ta
> `N8N_CONCURRENCY_PRODUCTION_LIMIT=1` ayarlıdır: çalıştırmalar sıraya girer,
> böylece iki güncelleme birbirinin üzerine yazmaz. Yazma sırasında bilgisayar
> kapanırsa dosya yine de yarım kalabilir; bu durumda workflow'lar hata verip
> **durur** (boş liste yazmaz), siz de dosyayı düzeltir veya yedekten
> dönersiniz. Bu yüzden `local-files/` klasörünü yedeğe dâhil edin.

## 17. Başka uygulamalar bağlamak

n8n'de yüzlerce hazır node var — Telegram, Google Takvim, Notion, Todoist,
Slack, WhatsApp, RSS… Panelde **+** deyip aramanız yeterli. İki yol:

- **Hazır node'lar**: örn. günlük mail özetini (02) Telegram'dan almak için
  son düğümü, workflow 05'teki **Özeti Telegrama Gönder** HTTP düğümünün bir
  kopyasıyla değiştirmeniz yeterli (credential bile gerekmez, token .env'den
  gelir).
- **Webhook'lar**: workflow 03'teki gibi kendi HTTP uçlarınızı açın; HTTP
  isteği atabilen her uygulama (kısayollar, betikler, diğer programlar)
  n8n'inizi tetikleyebilir.

Hangi servisi bağlarsanız bağlayın, kimlik bilgileri yine yalnızca sizin
makinenizde (şifreli) durur.

## 18. Sorun giderme

| Belirti | Çözüm |
|---|---|
| `localhost:5678` açılmıyor | Docker Desktop çalışıyor mu? `docker compose ps` ve `docker compose logs n8n` çıktısına bakın. |
| "port is already allocated" | 5678 portu doluysa compose'ta `"127.0.0.1:5679:5678"` yapın → panel `localhost:5679`. |
| Tarayıcı "secure cookie" hatası veriyor | IP ile (http) erişiyorsunuz demektir → compose'ta `N8N_SECURE_COOKIE=false` satırını açın. |
| IMAP/SMTP "Invalid credentials" | Uygulama şifresini **boşluksuz** girin; normal Gmail şifresi çalışmaz; IMAP'in Gmail ayarlarından açık olduğundan emin olun. |
| Gmail OAuth "access blocked / 403" | Consent screen'de kendinizi **Test users**'a eklemediniz. |
| Zamanlama yanlış saatte çalışıyor | `.env` içindeki `GENERIC_TIMEZONE` doğru mu? Değiştirince `docker compose up -d` ile yeniden başlatın. |
| Hatırlatma ya da "bugün" 3 saat kayık | n8n 2.x, Code düğümlerine saat dilimini iletmiyor. `docker-compose.yml`'deki `n8n_node` düzeltmesi gerekir: depoyu güncelleyip `docker compose up -d` deyin. Önceden kurulmuş hatırlatmalar kayık saatte kalır; silip yeniden kurun. |
| Webhook 404 dönüyor | Workflow **Active** değil, ya da test modundayken üretim URL'sini çağırdınız (tersi de olur). |
| Görev API'si "dosya bulunamadı" hatası | `cp local-files/gorevler.ornek.json local-files/gorevler.json` adımı atlanmış. |
| Ollama isteği zaman aşımı | Model henüz iniyor olabilir: `docker logs -f ollama`. İlk yanıt model yüklenirken yavaştır. |
| Telegram botu yanıt vermiyor | `.env`'e token yazdıktan sonra `docker compose up -d` yaptınız mı? Workflow 05 **Active** mi? Bot dakikada bir bakar — 1 dk bekleyin. `TELEGRAM_CHAT_ID` doluysa yalnızca o sohbete yanıt verilir. |
| Fiyat okunamıyor / `sonHata` dolu | CSS seçiciyi kontrol edin; sayfayı tarayıcıda *kaynağı görüntüle* ile açın — fiyat kaynakta yoksa (JS ile geliyorsa) bu yöntem çalışmaz. |
| Takvim özeti gelmiyor | Workflow 08 **Active** mi, credential ve **Calendar** alanı seçili mi? Takvimde bugün etkinlik yoksa mesaj gönderilmez — **Elle Test Et** ile deneyin. |
| Hatırlatma zamanı gelince bildirim yok | Workflow 09 **Active** mi? `local-files/notlar.json` kopyalandı mı? Kontrol 5 dakikada bir yapılır. Telegram kuruluysa bildirim mail yerine Telegram'a gider. |
| Bot komutu "dosya bulunamadı" gibi davranıyor | `/harcama`, `/fiyat`, `/not` komutları `harcamalar.json`, `fiyat-takibi.json` ve `notlar.json` dosyalarını okur — §3'teki kopyalama adımını tamamlayın. |
| `sonHata` alanında `403` / `Forbidden` | Site otomatik istekleri engelliyor. Bu siteler bu yöntemle takip edilemez; listeden çıkarın. |
| Telegram `409 Conflict` hatası | Aynı bot token'ında bir webhook kurulu (başka bir uygulama/örnek kullanıyor). `curl https://api.telegram.org/bot<TOKEN>/deleteWebhook` ile silin — bir token'ı yalnızca tek kurulum kullanabilir. |
| `EACCES: permission denied` (dosya yazılamıyor) | Yalnızca Linux'ta olur: konteyner `uid 1000` ile çalışır, klasör başka bir kullanıcıya ait. Çözüm: `sudo chown -R 1000:1000 local-files`. Mac/Windows'ta bu sorun çıkmaz. |
| `... okunamadı; veri kaybını önlemek için durduruldu` | JSON dosyası bozulmuş (ör. yazma sırasında bilgisayar kapanmış). Workflow **bilerek** durur: aksi hâlde listeyi boş sanıp üzerine yazardı. Dosyayı bir metin düzenleyicide açıp düzeltin, ya da yedeğinizden / `.ornek.json`'dan geri kopyalayın. |
| Brifingde hava durumu yok | `.env` içindeki `HAVA_ENLEM`/`HAVA_BOYLAM` sayı mı (ör. `41.01`)? Değiştirdiyseniz `docker compose up -d` yaptınız mı? İnternete erişilemiyorsa brifing hava satırı olmadan gider. |
| Brifingde kur satırı yok | TCMB hafta sonu ve resmî tatillerde yayın yapmaz. Ertesi iş günü kendiliğinden düzelir. |
| Hata nöbetçisi hiç uyarı göndermiyor | Workflow 11'i **Active** yapmak yetmez: uyarı almak istediğiniz **her** workflow'da **⋮ → Settings → Error Workflow** alanından 11'i seçmelisiniz (§9.2). |
| `/ai` veya `/oku` yazınca bot sessiz kalıyor | Workflow 05'teki *AI/Link Workflow'una İlet* düğümlerinde hedef workflow seçilmemiş (§12.3). Ayrıca 12 ve 13 numaralı workflow'lar **Active** olmalı. |
| `/ai` cevabı "Ollama çalışmıyor gibi" diyor | AI profilini başlatın: `docker compose --profile ai up -d`; ilk kullanımda `docker exec -it ollama ollama pull qwen2.5:3b`. |
| RSS özeti hiç gelmiyor | İlk çalıştırma bilerek sessizdir (mevcut haberler işaretlenir). İkinci turdan sonra da gelmiyorsa `rss-kaynaklar.json` içindeki adresleri tarayıcıda açıp gerçekten RSS/Atom olduklarını doğrulayın. |
| Sayfa takibi sürekli "değişti" diyor | Seçici çok geniş (muhtemelen `body`) ve sayfada her yüklemede değişen bir parça var. Daha dar bir CSS seçici verin (§10.3). |
| Yedekleme `.json dosyası bulunamadı` diyor | `local-files/` klasöründe hiç veri dosyası yok — §3'teki `cp ... .ornek.json` adımlarını tamamlayın. |
| Yedekte `workflows.json` yok | `.env` içinde `N8N_API_KEY` boş (isteğe bağlıdır) ya da anahtar geçersiz — §10.2. |
| Servis nöbetçisi hiç uyarmıyor | Uyarı **durum değişince** gider. Ayrıca `esik` kadar (varsayılan 2) üst üste başarısız yoklama gerekir — yani ~10 dk. Hemen denemek için `esik` değerini `1` yapın ve **Elle Test Et** ile çalıştırın. |
| Servis "kapalı" diyor ama tarayıcıda açılıyor | Site otomatik isteklere farklı davranıyor olabilir (403/429) ya da `beklenenKod` yanlış. `servisler.json` içindeki `sonHata` alanına bakın; gerekirse `beklenenKod` değerini gerçek yanıtla eşitleyin. |
| `/pr` "henüz tarama yapılmadı" diyor | Workflow 18 **Active** değil ya da `.env` içindeki `GITHUB_TOKEN` boş. Token yazdıktan sonra `docker compose up -d` gerekir. |
| GitHub nöbetçisi "GITHUB_TOKEN geçersiz" diyor | Token'ın süresi dolmuş ya da yetkisi yetmiyor. Özel depoları izliyorsanız classic token'da `repo` yetkisi gerekir. |
| GitHub ilk turda hiçbir şey göndermedi | İlk tarama bilerek sessizdir (mevcut kayıtlar işaretlenir). İkinci turdan sonra yalnızca yenileri gelir — §13.2. |
| `/kod`, `/arac`, `/servis`, `/butce`, `/hafta` gibi komutlara bot sessiz | Workflow 05'teki *… Workflow'una İlet* düğümünde hedef seçilmemiş (§13.6, §14) ya da hedef workflow **Active** değil. |
| `/webhook/yakala` 404 dönüyor | Workflow 21 **Active** değil. Test modunda `webhook-test/yakala` adresi kullanılır (§5). |
| Yakalanan istekte `Authorization` görünmüyor | Bilerek: gizli başlıklar ilk 6 karakter dışında maskelenir (§13.5). Gerçek değeri görmek için `local-files/yakalanan-istekler.json` yerine isteği gönderen tarafa bakın. |
| `/yaptim` "bulunamadı" diyor | Numara yerine adın bir parçasını da yazabilirsiniz (`/yaptim kitap`); numaraları `/aliskanlik` gösterir. Aynı kelime birden çok alışkanlıkta geçiyorsa ilk eşleşen seçilir — numara kullanın. |
| Bütçede harcama "Diğer"e düşüyor | Kategorinin anahtar kelimesi harcamanın açıklamasında geçmiyor. `/butce anahtar Market <kelime>` ile ekleyin (§14.2). |
| `/abonelik ekle` "Kullanım" diyor | Sıra önemli: **ad, tutar, gün** (`Netflix 229,99 15`). Yıllık için gün.ay: `Alan adı 450 yillik 14.03`. Tutarda nokta binlik, virgül kuruş ayırıcıdır. |
| `/tarih ekle` "Kullanım" diyor | Tarih başta ve gün.ay(.yıl) biçiminde olmalı: `/tarih ekle 14.03.1964 Annem`. Gelecekteki yıl ve takvimde olmayan gün (31.02) reddedilir. |

## 19. Güncelleme

`docker-compose.yml` içinde n8n sürümü **sabittir** (`n8n:2.35.3`) — böylece
büyük sürüm atlamaları kurulumunuzu bir sabah habersiz bozamaz. Güncellemek
için sürüm numarasını elle yükseltin:

```bash
# 1) docker-compose.yml → image: docker.n8n.io/n8nio/n8n:<yeni-sürüm>
# 2) sonra:
docker compose pull
docker compose up -d
```

Yeni sürümler ve varsa geriye dönük uyumsuzluklar:
<https://github.com/n8n-io/n8n/releases>

Workflow'larınız ve credential'larınız volume'da olduğu için güncellemeden
etkilenmez. Yine de büyük sürüm (ör. 2.x → 3.x) geçişinden önce §16'daki
yedeklemeyi yapın.

## 20. Otopilot: issue'ları Claude'a sırayla yaptırma

Telegram'da **`/oto`** yazıp bir depoya dokunursunuz; gerisi kendiliğinden
olur: o deponun açık issue'larını en eskiden başlayarak **Claude Code** tek
tek yapar, her biri için PR açar, CI yeşilse **merge eder** ve sıradakine
geçer. Her adımda Telegram'a kısa bir mesaj düşer.

```
/oto  →  [ben/web-app] [ben/api] …  ← birine dokunun
🛠 web-app#12 başladı: Giriş sayfasına "şifremi unuttum"
✅ web-app#12 … PR #34 merge edildi · 7 dk · 18 tur · $0.62
🛠 web-app#13 başladı: …
🏁 web-app: yapılacak açık issue kalmadı. Yeni issue açılınca kendiliğinden başlarım.
```

### 20.1 Kurulum (bir kez, ≈2 dakika)

Bilgisayarınızda şunlar kurulu ve **giriş yapılmış** olmalı:
[Claude Code](https://docs.claude.com/claude-code) (bir kez `claude` yazıp
giriş yapın), [GitHub CLI](https://cli.github.com) (`gh auth login`) ve git.
Telegram botu (workflow 05, §7.1) çalışıyor olmalı; `.env`'de
`TELEGRAM_BOT_TOKEN` ve `TELEGRAM_CHAT_ID` dolu olmalı.

```bash
python3 araclar/otopilot.py --kur          # Windows: py araclar\otopilot.py --kur
```

Bu komut eksik bir şey varsa ne yapacağınızı söyler; her şey tamamsa
otopilotu **bilgisayar açıldığında kendiliğinden başlayan bir servis** olarak
kurar ve başlatır (Mac: launchd, Linux: systemd, Windows: Görev Zamanlayıcı).
Son olarak workflow 05'i n8n'e **yeniden içe aktarıp yayınlayın** (yeni
komutlar onda). Hedef seçmeniz gereken bir düğüm yoktur.

Telegram botunuza `/oto` yazın, depoyu seçin. Bu kadar.

### 20.2 Komutlar

| Komut | Ne yapar |
|---|---|
| `/oto` | Son güncellenen 12 deponuzu düğme olarak gösterir; dokunduğunuzda başlar |
| `/oto web-app` | Doğrudan o depoda başlar (`ben/web-app` biçimi de olur) |
| `/otodurum` | Ne üzerinde çalışıyor, kota, son 5 iş |
| `/otodur` | Durdurur; çalışan Claude oturumu hemen kesilir, yarım iş atılır |
| `/otoekle Başlık` | Seçili depoya issue açar (2. satırdan itibaren açıklama); sıraya girer |

Düğmelere dokunuş ve komutlar en geç ~1 dakikada işlenir (bot dakikada bir
Telegram'ı yoklar).

### 20.3 Hangi işler, hangi sırayla?

- Depoda **`oto` etiketli** açık issue varsa **yalnızca onlar**; yoksa **sizin
  açtığınız** tüm açık issue'lar. En eski önce.
- 🔒 Başkalarının açtığı issue'lar, siz `oto` etiketi koymadıkça yapılmaz
  (etiketi yalnızca yazma yetkisi olanlar koyabilir). Herkese açık bir depoda
  yabancının yazdığı issue, Claude'a bilgisayarınızda komut çalıştırtmaya
  çalışabilir. Aynı nedenle Claude'a yalnızca depo sahibi, üyeleri ve
  katkıcılarının yorumları gider.
- Claude bir issue'yu yapamazsa (belirsiz, testler geçmiyor, CI kırık…) issue'ya
  **`oto-basarisiz`** etiketi ve nedenini anlatan bir yorum eklenir, atlanır.
  Etiketi kaldırırsanız tekrar denenir.
- CI kırılırsa Claude hata kaydıyla **bir kez** düzeltmeyi dener; yine geçmezse
  PR açık bırakılır.
- Üst üste 3 iş başarısız olursa otopilot kendini duraklatır ve haber verir
  (`/oto` ile depoyu yeniden seçince sürer).
- Kuyruk bitince `🏁` mesajı gelir; otopilot o depoyu izlemeye devam eder,
  yeni issue açılınca (ör. `/otoekle`) kendiliğinden başlar.

Depolar `~/oto-repolar/<sahip>/<depo>` altına ayrıca klonlanır; kendi çalışma
kopyalarınıza dokunulmaz.

### 20.4 Claude kullanım limiti (oturum limiti) koruması

| Önlem | Nasıl |
|---|---|
| Her issue **ayrı ve kısa** bir oturum | `claude -p`, bağlam birikmez; tur (`OTO_MAX_TUR`, 60) ve süre (`OTO_ZAMAN_ASIMI`, 40 dk) sınırlı |
| Oturumun sabit yükü küçük | Yalnızca gereken araçlar yüklenir (okuma, düzenleme, arama, Bash, web); alt ajan yok. MCP sunucuları yüklenmez (`OTO_MCP=1` ile açılır). Deponun `CLAUDE.md`'si, skill'leri ve hook'ları her zaman yüklenir |
| İsteğe bağlı: depo özeti (`OTO_OZET=1`) | İlk issue'dan önce Claude depoyu inceleyip kısa bir özet yazar (yapı, önemli dosyalar, test/derleme komutları, kurallar). Özet `CLAUDE.local.md` olarak yalnızca otopilotun klonunda durur, deponuza commit edilmez; her oturum yönünü onunla bulur, depoyu baştan taramaz; ama değiştireceği dosyaları ve benzer örnekleri yine okur, özetle kod çelişirse koda uyar. Ana dala 10 commit girince yenilenir. Hedef depoda `PROGRESS.md` varsa özet hazırlanmaz; oturum (otopilot ve `ajan-kuyrugu.py`) onu tek giriş noktası olarak okur. **Varsayılan kapalı:** bu depoda gerçek Opus ile ölçüldüğünde (aynı issue, 2 özetli + 2 özetsiz oturum) issue başına fark %7 civarındaydı, yani gürültü içinde; özetin kendisi ise bir oturum tutuyor. Çok büyük depolarda deneyin |
| Aynı anda **tek** Claude oturumu | Kilit dosyası; iş kuyruğunun çalıştırıcısı (workflow 28) da aynı kilidi bekler |
| Kendi kotanız | 5 saatlik pencerede en fazla `OTO_PENCERE_MAX` (8), günde `OTO_GUNLUK_MAX` (25) oturum. Dolunca "⏸ … 15:40'ta devam" der ve bekler; kendi kullanımınıza pay kalır |
| Limit dolarsa | Claude'un mesajındaki sıfırlanma saatini okur (bulamazsa 30 dk), o saate kadar bekler, **aynı issue'dan** sürer. Yarım iş atılır, kayıp olmaz |
| Giriş/kredi sorunu | Otopilot duraklar ve Telegram'a yazar |

Varsayılan model **Opus, yüksek efor**. Kotanızı daha az harcamak için `.env`'e
`OTO_MODEL=sonnet` ya da `OTO_EFOR=medium` yazabilirsiniz.

### 20.5 Ayarlar (`.env`, hepsi isteğe bağlı)

| Değişken | Varsayılan | Anlamı |
|---|---|---|
| `OTO_MOD` | `pr` | `pr`: PR aç → CI → squash merge. `commit`: PR'sız, doğrudan ana dala commit (CI beklenmez) |
| `OTO_PENCERE_MAX` · `OTO_GUNLUK_MAX` | 8 · 25 | 5 saatte / günde en fazla kaç Claude oturumu |
| `OTO_MAX_TUR` · `OTO_ZAMAN_ASIMI` | 60 · 40 | Bir oturumda en fazla tur / dakika |
| `OTO_MODEL` · `OTO_EFOR` | `opus` · `high` | Model ve efor (`low`, `medium`, `high`, `xhigh`, `max`) |
| `OTO_OZET` | boş | `1`: depo özeti hazırlansın (büyük depolar için; yukarıdaki ölçüme bakın) |
| `OTO_MCP` | boş | `1`: Claude Code'a eklediğiniz MCP sunucuları otopilot oturumlarında da yüklensin |
| `OTO_CI_BEKLE` · `OTO_CI_DUZELT` | 30 · 1 | CI için en fazla dakika / kırık CI'ı düzeltme denemesi |
| `OTO_ADMIN_MERGE` | boş | `1`: dal koruması onay istiyorsa `--admin` ile merge et (GitHub kendi PR'ınızı onaylamanıza izin vermez) |
| `OTO_TAM_YETKI` | boş | `1`: Claude'a tüm araç izinlerini ver. Varsayılan: dosya düzenleme + yaygın derleme/test komutları; `git push` ve `gh` her zaman yasak (bunları otopilot yapar) |
| `OTO_REPOLAR` | boş | `/oto` listesinin başına eklenecek depolar (ör. kuruluş depoları): `sirket/api,sirket/web` |
| `OTO_KLASOR` | `~/oto-repolar` | Klonların yeri |

Ayar değiştirince servisi yeniden başlatın: `python3 araclar/otopilot.py --kur`.

### 20.6 Sorun giderme

| Belirti | Çözüm |
|---|---|
| `/oto`'ya "çalıştırıcı kapalı görünüyor" cevabı | Bilgisayarda `python3 araclar/otopilot.py --kur`. Komut 30 dakika bekletilir, servis açılınca uygulanır |
| `/oto`'ya hiç cevap yok | Workflow 05 yeniden içe aktarılıp yayınlanmamış (eski sürüm `/oto`'yu bilinmeyen komut sayar) ya da `TELEGRAM_CHAT_ID` boş |
| "PR merge edilemedi: review required" | Dal koruması onay istiyor: `.env`'e `OTO_ADMIN_MERGE=1` ya da korumayı gevşetin |
| Ne olduğunu görmek | `local-files/otopilot.log`; Telegram'da `/otodurum` |
| Servisi kaldırmak | `python3 araclar/otopilot.py --kaldir` |
| Telegram'sız denemek | `python3 araclar/otopilot.py --depo ben/web-app --tek` (bir issue yapar ve çıkar) |

## 21. Ajan çalıştırıcısı: iş kuyruğunu türe göre ajanlara dağıtma

Workflow 28'in (§22.2) maddelerini (`/is proje: …`) bilgisayarınızda **tek tek**
çalıştırır. Ajanı maddenin **türü** seçer; ilk ajan kullanım limitindeyse
zincirde sıradakine geçilir. Tablo `araclar/ajanlar.json` → `yonlendirme`
içindedir; sırayı kod değiştirmeden oradan değiştirebilirsiniz.

| Tür | İlk ajan → yedekler | Son kontrol |
|---|---|---|
| `ozet` | Yalnız LiteLLM `yerel-hizli` | yok |
| `kucuk-kod` | OpenCode (`nvidia-kod`) → Codex CLI → Antigravity CLI | test + inceleme |
| `kod` | Claude Code → Codex CLI → Antigravity CLI | test + inceleme |
| `plan` | Claude Code (plan modu) → Antigravity CLI | yok |
| `arastirma` | Antigravity CLI → Claude Code (plan modu) | yok |
| `magaza` | Yalnız LiteLLM `yerel-hizli` | her zaman sizin onayınız (yalnızca taslak) |

Varsayılan `ozet` ve `magaza` işleri Gemini'ye geçmez. 429 yanıtında aynı yerel model bir kez daha
denenir. Sınır sürüyorsa iş sıraya döner. LiteLLM'e bağlanılamazsa istemci doğrudan yerel Ollama'yı
deneyebilir. Diğer model hatalarında görev başarısız olur. `--ajan` seçeneği tüm kuyruk için bu
yönlendirmeyi değiştirir. Kişisel işler içeren kuyrukta bir bulut ajanını zorlamayın.

Tür yoksa `local-files/turler.json` anahtar kelime kuralları denenir, o da
tutmazsa (ya da tür geçersizse) `kod` sayılır. Abonelik ajanları (Claude
Code, Codex, Antigravity CLI) kendi girişleriyle çalışır; yalnızca API modelleri
LiteLLM'den (`docker compose up -d` → `litellm` servisi, `litellm/config.yaml`) geçer.

```bash
python3 araclar/ajan-kuyrugu.py --kok ~/projeler                  # plan modu: hiçbir dosyaya dokunmaz
python3 araclar/ajan-kuyrugu.py --projeler projeler.json --yaz    # kod maddelerini yazdırır
python3 araclar/ajan-kuyrugu.py --projeler projeler.json --yaz --surekli   # kuyruğu bekler, limitte durup sürer
```

`projeler.json` değeri eskisi gibi yol ya da test komutlu nesne olabilir:

```json
{"web-app": "/Users/ben/kod/web-app",
 "api": {"yol": "D:/kod/api", "test": "npm test"}}
```

**`--yaz` ile kod maddeleri** (`kucuk-kod`, `kod`):

1. Proje klasörü **temiz bir git deposu** olmalı; değilse madde açık bir
   mesajla başarısız sayılır ve hiçbir dosyaya dokunulmaz.
2. İş `oto/is-<id>` dalında yapılır (ilk maddede o anki daldan açılır, sonraki
   maddeler aynı dalı kullanır); her madde **yerel commit** olur, çalışma
   kopyanız eski dalına döner. **Push yapılmaz.**
3. `test` tanımlıysa çalışır (`--test-zaman-asimi`, 15 dk). Kalırsa çıktının
   son 2 KB'ı aynı ajana bir kez verilir; yine kalırsa `kucuk-kod` → `kod`
   (Claude zinciri) yükseltilir, o da olmazsa madde **incelemenize** düşer.
4. Testler geçince **yalnızca değişiklik** (kart + kabul ölçütleri +
   `git diff --stat` + diff, en fazla 40 KB; büyükse "kısmi") başka bir ajana
   inceletilir: Claude plan modunda, en fazla 8 tur; maddeyi Claude yazdıysa
   Codex, o yoksa Antigravity. İstem: `araclar/inceleme-istemi.md`.
   `onay` → madde biter · `duzelt` → notlar yazana bir kez, sonra test + inceleme
   yeniden · `reddet`, okunamayan cevap ya da inceleyen yok → madde
   `inceleme` durumunda sizi bekler (`/incele <id> onay|reddet|duzelt <not>`).
5. Telegram'dan **`/pr <id>`** yazınca çalıştırıcı dalı push eder ve `gh` ile
   **taslak PR** açar (gövde: madde ve inceleme özetleri). Merge her zaman sizde.

Limit hafızası `local-files/ajan-durum.json`'dadır (Telegram'da `/ajanlar`):
limite takılan ajan, mesajdaki sıfırlanma saatine (yoksa `--limit-bekle`)
kadar atlanır. `.env`'deki `AJAN_PENCERE_MAX` / `AJAN_GUNLUK_MAX` her abonelik
ajanı için 5 saatlik / günlük oturum sınırıdır (inceleme oturumları ve
otopilotun Claude oturumları dahil); `AJAN_KAPALI=codex,opencode` bir ajanı
geçici kapatır. Claude oturumları otopilotla aynı kilidi bekler.

OpenCode varsayılan olarak yerel Ollama'daki `kodcu` modelini kullanır
(`ollama/kodcu:latest`; OpenCode'un kendi ollama sağlayıcısı, `opencode models`).
Kart stdin'den gider. Windows'ta masaüstü uygulamasının CLI'si sürüm klasöründe
durur (`%APPDATA%\ai.opencode.desktop\cli\<sürüm>\opencode-cli.exe`); PATH'teki bir
klasöre en yeni sürümü bulan `opencode.cmd` koyun. npm'deki `opencode-ai` paketi
masaüstünün veritabanıyla uyumsuz olabilir, kullanmayın.

İsterseniz OpenCode'u LiteLLM'e bağlayıp `varsayilan_model`'i `litellm/nvidia-kod`
yapabilirsiniz; `~/.config/opencode/opencode.json`:

```json
{"provider": {"litellm": {"npm": "@ai-sdk/openai-compatible", "name": "LiteLLM",
  "options": {"baseURL": "http://127.0.0.1:4000/v1", "apiKey": "{env:LITELLM_ANAHTARI}"},
  "models": {"nvidia-kod": {"name": "nvidia-kod"}}}}}
```

NVIDIA hata verirse ya da sınırı dolarsa istek yerel `yerel-kod` modeline düşer, Gemini'ye geçmez.

Antigravity CLI (`agy`) Gemini CLI'nin yerini aldı: Google hesabıyla abonelik
modelleri (Gemini 4 Argon vb.) artık oradan kullanılır. Kurulum (Windows):
`winget install --id Google.AntigravityCLI --scope user`, ilk `agy` çalıştırmasında
Google girişi; modeller `agy models`. İstem stdin'den değil `-p`'nin değerinden
gider. LiteLLM'deki `gemini-hizli` ise API anahtarıyla çalışır, bundan bağımsızdır;
yalnızca adıyla istenirse kullanılır.

Codex, Antigravity ve OpenCode bayrakları `araclar/ajanlar.json`'da
`"dogrula"` notuyla durur: kurulumdan sonra her birinde `--help` ile
kontrol edin, gerekirse yalnızca o dosyayı düzeltin. Eski
`araclar/claude-kuyrugu.py` aynı bayraklarla çalışmaya devam eder (yalnızca
Claude; git dalı, test ve inceleme ancak `--inceleme` ile). Testler:
`python3 testler/ajan_testleri.py` (sahte ajanlarla, ağsız).

## 22. Canlı hatalar ve iş kuyruğu (workflow 27–28)

İkisi de Telegram botu (05) üzerinden kullanılır. Kurulum ortak: yeniden içe
aktarın, 05'te **Olay Workflow'una İlet (Bot)** → 27 ve **Kuyruk Workflow'una
İlet (Bot)** → 28 seçin (§13.6), 27'de **Kuyruk Workflow'una İlet** → 28;
hedefi boş kalan "İlet" düğümünü devre dışı bırakın, sonra **Publish**.
Ayrıntılı tablolar workflow içindeki not kutularındadır.

### 22.1 Canlı hata analisti (workflow 27)

Canlı projelerden gelen hataları toplar, **aynı hatayı tek kayıtta birleştirir**
(500 kez gelse de bir bildirim) ve yeni olanları yerel modelle (Ollama) ön
analizden geçirip Telegram'a yollar: 🚨 yeni · 🔁 kapattığınız hata geri döndü ·
📈 sayı 10/100/1000'i geçti · ✅ kaynak "çözüldü" dedi.

```bash
curl -X POST http://localhost:5678/webhook/olay \
  -H 'Content-Type: application/json' -H "x-webhook-anahtari: $WEBHOOK_ANAHTARI" \
  -d '{"proje":"web-app","ortam":"production","mesaj":"TypeError: x is undefined"}'
curl http://localhost:5678/webhook/olaylar        # açık olaylar (JSON)
```

- Sentry webhook'u ve Alertmanager/Grafana `alerts[]` biçimi doğrudan tanınır.
  Sentry yoklaması için `local-files/hata-kaynaklari.json` + `.env`'de `SENTRY_TOKEN`
  (10 dakikada bir; bir projenin ilk yoklaması sessizdir).
- `.env`: `OLLAMA_URL`, `WEBHOOK_ANAHTARI`; isteğe bağlı `OLAY_MODEL`, `OLAY_AI=0` (analizi kapatır).
  Yerel AI kapalıysa bildirim analizsiz gelir.
- Telegram: `/olaylar` · `/olay 7` (Claude için kısa görev kartı) ·
  `/olaykapat 7 neden: …; çözüm: …` · `/olaysessiz 7` · `/olayac 7` · `/olaykuyruk 7` (kartı 28'e koyar).
- Kapatılan her olay `local-files/egitim-verisi.json`'a örnek ekler (llm deposundaki `ince-ayar/` ile kendi modeliniz).

### 22.2 İş kuyruğu (workflow 28)

Büyük bir işi yerel model kısa maddelere böler; her madde **türüne** göre
seçilen ajanın ayrı, kısa bir oturumunda sırayla yapılır (bağlam ve token küçük kalır).
Maddeleri bilgisayarınızdaki çalıştırıcı alır: §21 (`araclar/ajan-kuyrugu.py`).

```
/is web-app: giriş sayfasına "şifremi unuttum" ekle
/is tur=kucuk-kod web-app: README'ye kurulum bölümü ekle
/kuyruk · /isdevam 4 · /isiptal 4 · /incele 4 onay|reddet|duzelt <not> · /pr 4
```

- Tür (`ozet, kucuk-kod, kod, plan, arastirma, magaza`): mesajdaki `tur=` →
  `local-files/turler.json` (isteğe bağlı, `turler.ornek.json`'dan kopyalayın) → yerel model → `kod`.
- Telegram'a düşenler: ✅ madde bitti · ❌ başarısız (plan durur, `/isdevam` bekler) ·
  🔍 son kontrol onaylamadı (`/incele` bekler) · ⏸ kullanım limiti (madde geri sıraya) · 🏁 plan bitti.
- 3 saattir sonuç bildirmeyen madde tekrar verilmez; plan durur.
- Doğrudan API: `POST /webhook/kuyruk` gövdesinde `islem` (`liste`, `is`, `ekle`, `al`, `sonuc`,
  `devam`, `iptal`, `incele`, `pr`, `komutlar`, `pr_sonuc`); alanlar 28'in "Kurulum" not kutusunda.

## 23. Fiş fotoğrafı, MCP kapısı ve nabız (workflow 29–31)

### 23.1 Fiş fotoğrafından harcama (workflow 29)

Bota fişin fotoğrafını gönderin. Yerel görme modeli satıcıyı, tarihi, toplamı ve
kategoriyi okur, size kart olarak gösterir. **Siz onaylamadan harcama yazılmaz.**

| Komut | Ne yapar |
|---|---|
| *(fotoğraf)* | Okur, `#3` numarasıyla onayınıza sunar |
| `/fis onay 3` | `harcamalar.json`'a yazar; bütçe (23) ve haftalık rapor (26) görür |
| `/fis duzelt 3 421,50` · `/fis duzelt 3 Akaryakıt` | Tutarı ya da kategoriyi düzeltir |
| `/fis sil 3` · `/fis` | Vazgeçer · bekleyenleri listeler |

Kurulum: 29'u içe aktarıp yayınlayın, yeniden içe aktardığınız 05'te **Fiş
Workflow'una İlet** → 29 seçin. `OLLAMA_MODEL` görme desteklemiyorsa `.env`'e
`FIS_MODEL` yazın (`ollama show <model>` çıktısında *vision* görünmeli).

- Aynı gün aynı tutarda kayıt varsa ⚠️ ile söyler (ör. e-faturası da geldiyse).
  Aynı fişi iki kez onaylasanız da bir kez yazılır.
- Fişteki yazılar komut sayılmaz; tarih ve tutar ayrıca denetlenir. Yine de
  onaylamadan önce toplamı fişle karşılaştırın: model yanlış okuyabilir.
- Fotoğraf bilgisayarınızda işlenir ve başarılı çalışmada saklanmaz. (Telegram'dan
  gönderirseniz fotoğraf Telegram'ın sunucularından geçer.)
- Telegram'sız: `curl -F foto=@fis.jpg -H "x-webhook-anahtari: …" http://localhost:5678/webhook/fis`

### 23.2 MCP kapısı: otomasyonlar sohbette araç (workflow 30)

MCP destekleyen bir sohbet *"yarın 9'a süt almayı hatırlat"* ya da *"bu ay ne
kaldı?"* dediğinizde bu n8n'deki akışları kullanır. 12 araç vardır: yalnız **görev**
ve **not** ekler, kalan onu okur. Silme, onay ve iş başlatma aracı bilerek yoktur.

1. *Yerel Araçlar (MCP)* düğümünde **Bearer Auth** credential'ı oluşturun (uzun,
   rastgele değer). 03, 09, 23–29 yayında olmalı; sonra 30'u yayınlayın.
2. Claude Code'u bağlamak için (anahtarı ortam değişkeninden okuyun, komuta yazmayın):

```powershell
claude mcp add --transport http yerel-araclar http://127.0.0.1:5678/mcp/yerel-araclar --header "Authorization: Bearer $env:N8N_MCP_ANAHTARI"
```

Open WebUI'de: *Yönetici → Ayarlar → Dış araçlar → MCP (Streamable HTTP)*; kapsayıcıdan
adres `http://host.docker.internal:5678/mcp/yerel-araclar`.

> ⚠️ Bağladığınız sohbet **bulutta** çalışıyorsa (Claude gibi), sorduğunuz bütçe ya da
> notların yanıtı o hizmete gider. Yerelde kalsın isterseniz yerel modelle konuşun.

### 23.3 Nabız: n8n durursa kim haber verecek? (workflow 31)

n8n kapanırsa içindeki nöbetçiler de susar. İki koruma birbirini tamamlar; ikisi de
llm deposundaki yerelai ajanının açık olmasını ister:

| | Neyi yakalar | Kurulum |
|---|---|---|
| yerelai adres izleme | n8n **kapalı** | yerelai'de `olaylar.izleme` listesine `http://127.0.0.1:5678/healthz` ekleyin |
| Nabız (31) | n8n açık ama **zamanlayıcıları takılmış** | `yerelai ajan proje-anahtari n8n` → `.env`: `YERELAI_NABIZ_ANAHTARI` → `docker compose up -d` → 31'i yayınlayın |

Yaklaşık 20 dakika nabız gelmezse yerelai uyarır. Bilgisayar uykudan uyanınca ilk nabza
kadar kısa bir ❌/✅ çifti gelebilir. Tersi için: `local-files/servisler.json`'a
`http://host.docker.internal:8790/v1/saglik` eklerseniz workflow 17 de yerelai'yi izler.
