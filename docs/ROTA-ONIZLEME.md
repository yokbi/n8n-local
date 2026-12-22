# n8n → yerelai: yalnızca yerel rota provası (v1)

**Amaç:** bir iş için hangi yerel model sınıfının düşünülebileceğini, gerçek iş metnini veya depoyu açmadan görmek. Bu araç n8n’i başlatmaz; iş almaz, kuyruğa yazmaz, model çalıştırmaz, kullanım hakkı tüketmez ve dış sağlayıcı seçmez. Mevcut workflow 28 ile bir bağlantı kurulmuş değildir.

## İki dakikalık deneme

Her iki depo ayrı dizinde, Python 3 yüklü olsun. Git sürümü `yerelai rota` komutunu içermiyorsa ilk komut yine çalışır; ikinci adım için LLM deposundaki ilgili sürüm gerekir. Aşağıdaki `senaryo.json`, yalnızca bu deneme için **yeni, boş** bir hedef dosya olsun.

**macOS/Linux (n8n-local dizininde):**

```sh
python3 araclar/rota-onizleme.py < testler/ornek-rota-ustverisi.json > senaryo.json
# Ayrı llm dizininden, oluşan dosyanın gerçek yolunu verin:
python3 -m yerelai rota /tam/yol/n8n-local/senaryo.json
```

**Windows Komut İstemi (cmd.exe, PowerShell değil):**

```bat
py -3 araclar\rota-onizleme.py < testler\ornek-rota-ustverisi.json > senaryo.json
rem Ayrı llm dizininden:
py -3 -m yerelai rota "C:\ornek\n8n-local\senaryo.json"
```

İlk komut yalnız stdout üretir; dosyaya yönlendirmeyi kabuk yapar. Varsayılan sağlayıcı durumları `unknown`, API bütçesi 0 olmalıdır: karar **bekle** olmalı. `--ornek-hazir` ile yeniden üretmek, bütünüyle **sentetik** bir “üç yerel sınıf hazır” örneği gösterir; gerçek RTX donanımı, model kurulumu, kalite veya VRAM ölçümü değildir. Her iki hâlde de ikinci komut iş göndermez. Örneği depoya veya canlı çalışma klasörüne kaydetmek gerekmez.

## İki tarafın sözleşmesi

Köprü yalnız UTF-8 stdin okur (başta BOM kabul edilir); başka dosya, ayar, kimlik bilgisi veya ağ erişimi yoktur. Ham webhook, Telegram metni, dosya yolu, proje adı veya kayıt verisi vermeyin. Girdi kopyası/log tutulmaz. Tanınmayan ve yinelenen alanlar reddedilir, hatada stdout boştur. Tam boyut üst sınırı 64 KiB; 1–64 adet, benzersiz pozitif tamsayı `no` (≤2³¹−1). Üstveriyi operatör hazırlar: `version:1`, `items:[{no,tur,in_bound,out_bound,privacy?}]`. Son iki sayı tahmini giriş/çıkış token üst sınırıdır (1–1.048.576); gerçekleşen kullanım değildir.

| tur | Model becerisi | Zorluk / kalite önerisi |
|---|---|---|
| ozet | chat | 1 / 1 |
| kucuk-kod | code | 2 / 2 |
| kod | code | 3 / 3 |
| plan, magaza | chat | 2 / 2 |
| arastirma | rag (yalnız yerel belgeler varsayılır) | 2 / 2 |
| inceleme | review (elle etiketlenen denetim) | 3 / 3 |

Çıktı her zaman `{version:1,api_cap_micro_usd:0,providers:[…],jobs:[…]}`. İş kimliği `n8n-<no>`; gizlilik belirtilmezse `unknown`. Yalnızca `internal`, `sensitive`, `unknown` geçerlidir. `public` iddiası dahi bu arayüzden geçemez. Adaylar yalnız `local.fast`, `local.code`, `local.deep`; API tarifesi veya `external_candidate` yazılmaz. Çıktı, **yetki belgesi değil**. Bu prova sonuçlarını gerçek sistemde çalıştırmak için kullanmayın.

## Mevcut iş kuyruğuyla farkı

Ana dalın [ajan kaydı](../araclar/ajanlar.json) özet ve mağaza taslağında yerelden sonra Gemini seçebilir (satır 88–112). [Çalıştırıcı](../araclar/ajan-kuyrugu.py) yaklaşık 299–328’de plan modunda bile ajan/model zincirini çağırır; “dosyaya yazmaz” ile “model çağrısı yapmaz” aynı güvence değildir. [Model istemcisi](../araclar/model_istemci.py) 107–150’de proxy’ye istek gönderebilir ve eksik maliyet başlığında 0 döndürebilir; bu **ölçülmüş sıfır maliyet** anlamına gelmez. Köprü bu yolları içe aktarmaz veya değiştirmez. Canlı workflow kopyası geçerli girdi değildir.

Gerçek entegrasyonun sonraki kapısı: tek kuyruk sahibi ve kimlik eşleme, idempotent onay, iş/dosya/hedefe bağlı veri çıkış izni, ölçülmüş anlık kapasite ve ayrı sağlayıcı limitleri; yeniden denemede bütçeyi/işi ikinci kez harcamama. Bu değişiklikte bunlar etkin değildir. Mevcut kuyrukla aynı işi iki tüketiciye vermeyin.

```sh
python3 testler/rota_onizleme_testleri.py
```
