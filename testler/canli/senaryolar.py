"""Bütün workflow'ların canlı senaryoları. Her işlev bir workflow'u gerçek tetikleyicisinden çalıştırır ve
dışarıdan görülen sonucu denetler: yanıt, dosya, Telegram mesajı ya da mail. Veriler uydurmadır."""
import base64
import time
from datetime import datetime, timedelta

ANAHTAR = {"x-webhook-anahtari": "sahte-webhook"}


def var(kosul, mesaj):
    if not kosul:
        raise AssertionError(mesaj)


def iceriyor(metinler, *parcalar):
    hepsi = "\n".join(metinler) if isinstance(metinler, list) else str(metinler)
    for p in parcalar:
        var(p in hepsi, f"“{p}” bekleniyordu, gelen: {hepsi[:500]!r}")


def tek(metinler, *parcalar):
    var(len(metinler) == 1, f"tek mesaj bekleniyordu, {len(metinler)} geldi: {[m[:80] for m in metinler]}")
    iceriyor(metinler, *parcalar)


def mail(o, *parcalar, adet=1):
    m = o.mailler()
    var(len(m) == adet, f"{adet} mail bekleniyordu, {len(m)} geldi: {[x['konu'] for x in m]}")
    if adet:
        iceriyor([m[-1]["konu"] + "\n" + m[-1]["metin"]], *parcalar)


# ── 01–04 ──
def w01(o):
    o.posta("Haftalık bülten", "Sıradan bir mail.")
    o.posta("[n8n] Önemli: acil", "Kendi bildirimimiz döngü yapmamalı.")
    mail(o, adet=0)
    o.posta("Acil: sunucu çöktü", "Lütfen hemen bakın. Şifre değişti.", kimden="Ayşe <ayse@site.test>")
    mail(o, "[n8n]", "Acil: sunucu çöktü", "ayse@site.test")


def w02(o):
    o.ayar(gmail=[])
    o.tetikle("02", "Her Sabah 08:00")
    mail(o, "yeni e-posta yok")
    o.temiz()
    o.ayar(gmail=[["Ayşe <ayse@site.test>", "Toplantı <b>", "Yarın 14:00"], ["Ayşe <ayse@site.test>", "Ek", "Dosya"], ["Banka", "Ekstre", "x"]])
    o.tetikle("02", "Her Sabah 08:00")
    mail(o, "3 e-posta", "Ayşe", "Toplantı &lt;b&gt;")


def w03(o):
    o.sil("gorevler.json")
    var(o.cagir("GET", "gorevler") == [], "dosya yokken liste boş dönmeli")
    y = o.cagir("POST", "gorev", {"baslik": "Süt al", "not": "markete uğra"})
    var(y["ok"] and y["acikGorevSayisi"] == 1, y)
    o.cagir("POST", "gorev", {"baslik": "Çağrı yap"})
    o.cagir("POST", "gorev", {"islem": "tamamla", "id": 1})
    o.cagir("POST", "gorev", {}, kod=None)
    liste = o.cagir("GET", "gorevler")
    var([(g["baslik"], g["durum"]) for g in liste][:2] == [("Süt al", "tamam"), ("Çağrı yap", "acik")], liste)
    var(len(liste) == 2, f"boş istek görev eklememeli: {liste}")
    o.tetikle("03", "Her Sabah 08:05")
    mail(o, "Çağrı yap")
    o.cagir("POST", "gorev", {"islem": "sil", "id": 1})
    var(len(o.oku("gorevler.json")["gorevler"]) == 1, "silinmedi")


def w04(o):
    r = o.tetikle("04", "Elle Çalıştır")
    cikti = o.calisma(r[0]["id"])["runData"]["Özeti Al"][0]["data"]["main"][0][0]["json"]
    var(cikti["ozet"] == "Bu bir sahte model yanıtıdır.", cikti)


# ── 06–11 ──
def w06(o):
    o.yaz("fiyat-takibi.json", {"urunler": [{"ad": "Kulaklık", "url": "https://site.test/urun", "secici": ".fiyat", "esik": 1500, "sonFiyat": None}]})
    o.tetikle("06", "Elle Test Et")
    mail(o, "Kulaklık", "1.299,9")
    var(o.oku("fiyat-takibi.json")["urunler"][0]["sonFiyat"] == 1299.9, o.oku("fiyat-takibi.json"))
    o.temiz()
    o.tetikle("06", "Her Sabah 09:00")
    mail(o, adet=0)
    o.ayar(sayfa_kod=503)
    o.tetikle("06", "Her Sabah 09:00")
    var(o.oku("fiyat-takibi.json")["urunler"][0]["sonFiyat"] == 1299.9, "sayfa açılmayınca eski fiyat silinmemeli")
    o.ayar(sayfa_kod=200, fiyat="999 TL")
    o.temiz()
    o.tetikle("06", "Her Sabah 09:00")
    var(o.oku("fiyat-takibi.json")["urunler"][0]["sonFiyat"] == 999, o.oku("fiyat-takibi.json"))


def w07(o):
    o.sil("harcamalar.json")
    o.posta("Merhaba", "İlgisiz")
    o.posta("Elektrik faturanız", "Sayın müşterimiz, ödenecek tutar: 1.249,90 TL. Son ödeme 15.01.2027", kimden="Elektrik AŞ <f@site.test>")
    h = o.oku("harcamalar.json")["harcamalar"]
    var(len(h) == 1 and h[0]["tutar"] == 1249.9 and h[0]["kimden"] == "Elektrik AŞ", h)
    o.posta("Elektrik faturanız", "Sayın müşterimiz, ödenecek tutar: 1.249,90 TL.", kimden="Elektrik AŞ <f@site.test>")
    var(len(o.oku("harcamalar.json")["harcamalar"]) == 1, "aynı fatura iki kez yazıldı")
    o.temiz()
    gecen = (datetime.now().replace(day=1) - timedelta(days=5)).strftime("%Y-%m-%dT10:00:00.000Z")
    o.yaz("harcamalar.json", {"harcamalar": [{"tarih": gecen, "kimden": "Market", "konu": "x", "tutar": 250.5, "paraBirimi": "TL"}]})
    o.tetikle("07", "Her Ayın 1i 08:10")
    mail(o, "Market", "250,5")


def w08(o):
    o.ayar(takvim=[])
    o.tetikle("08", "Elle Test Et")
    var(not o.telegram(), "etkinlik yokken mesaj gitmemeli")
    g = datetime.now().strftime("%Y-%m-%d")
    o.ayar(takvim=[{"id": "2", "status": "confirmed", "summary": "Diş", "start": {"dateTime": g + "T15:00:00+03:00"}, "end": {"dateTime": g + "T16:00:00+03:00"}, "location": "Kadıköy"},
                   {"id": "1", "status": "confirmed", "summary": "Tatil", "start": {"date": g}, "end": {"date": g}}])
    o.tetikle("08", "Her Sabah 07:45")
    tek(o.telegram(), "2 etkinlik", "15:00–16:00", "Diş", "Tüm gün")


def w09(o):
    o.sil("notlar.json")
    var(o.cagir("GET", "notlar") == [], "dosya yokken liste boş dönmeli")
    var(o.cagir("POST", "not", {"metin": "Çamaşırı as", "hatirlat": "30dk"})["ok"], "not eklenmedi")
    o.cagir("POST", "not", {"metin": "Sade not"})
    n = o.oku("notlar.json")
    n["notlar"][0]["hatirlat"] = (datetime.utcnow() - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    o.yaz("notlar.json", n)
    o.ayar(telegram_kod=500)
    o.tetikle("09", "Her 5 Dakikada", hata_beklenir=True)
    var(o.oku("notlar.json")["notlar"][0]["durum"] == "acik", "Telegram kesikken hatırlatma gönderildi sayıldı (kaybolur)")
    o.ayar(telegram_kod=200)
    o.temiz()
    o.tetikle("09", "Her 5 Dakikada")
    tek(o.telegram(), "Çamaşırı as")
    o.tetikle("09", "Her 5 Dakikada")
    var(len(o.telegram()) == 1, "aynı hatırlatma ikinci kez gitti")
    o.cagir("POST", "not", {"islem": "sil", "id": 2})
    var(len(o.oku("notlar.json")["notlar"]) == 1, o.oku("notlar.json"))


def w10(o):
    simdi = datetime.now()
    o.yaz("gorevler.json", {"gorevler": [{"id": 1, "baslik": "Süt al", "durum": "acik"}]})
    o.yaz("notlar.json", {"notlar": [{"id": 1, "metin": "Doktoru ara", "hatirlat": simdi.strftime("%Y-%m-%dT20:00:00.000Z"), "durum": "acik"}]})
    o.tetikle("10", "Elle Test Et (Brifing)")
    tek(o.telegram(), "Günaydın", "Ankara", "9°", "47.20", "Süt al")
    for ad in ("gorevler.json", "notlar.json", "harcamalar.json"):
        o.sil(ad)
    o.ayar(hava_kod=500)
    o.temiz()
    o.tetikle("10", "Her Sabah 07:30")
    tek(o.telegram(), "Hava durumu alınamadı")
    o.ayar(hava_kod=200)


def w11(o):
    o.sil("hatalar.json")
    o.yaz("gorevler.json", "{bozuk")
    o.cagir("POST", "gorev", {"baslik": "x"}, kod=None, hata_beklenir=True)
    o.dur()
    tek(o.telegram(), "Görev Takibi", "gorevler.json okunamadı")
    var(open("/files/gorevler.json", encoding="utf-8").read() == "{bozuk", "bozuk dosyanın üzerine yazıldı")
    o.cagir("POST", "gorev", {"baslik": "x"}, kod=None, hata_beklenir=True)
    o.dur()
    var(len(o.telegram()) == 1, "aynı hata bir saat içinde ikinci kez bildirildi")
    var(len(o.oku("hatalar.json")["hatalar"]) == 2, "her hata dosyaya yazılmalı")
    o.sil("gorevler.json")


# ── 12–16 ──
def w12(o):
    o.sil("sohbet.json")
    y = o.cagir("POST", "ai", {"soru": "Kısaca n8n nedir?"})
    var(y["cevap"] == "Bu bir sahte model yanıtıdır.", y)
    o.cagir("POST", "ai", {"soru": "Devam et"})
    g = o.kayit("ollama", "/api/chat")[-1]["govde"]
    var(g["model"] == "sahte-model" and any("Kısaca n8n" in m["content"] for m in g["messages"]), "önceki soru modele gitmedi")
    o.ayar(ollama=False)
    var(o.cagir("POST", "ai", {"soru": "x"}, kod=None), "model kapalıyken yanıt yok")
    o.ayar(ollama=True)
    o.cagir("POST", "ai", {"komut": "sifirla"})
    o.cagir("POST", "ai", {}, kod=None)


def w13(o):
    o.sil("okunacaklar.json")
    var(o.cagir("GET", "okunacaklar") == [], "dosya yokken liste boş dönmeli")
    y = o.cagir("POST", "oku", {"url": "https://site.test/yazi", "etiket": "iş"})
    var(y["ozet"] == "Bu bir sahte model yanıtıdır." and y["baslik"] == "Deneme yazısı", y)
    iceriyor(o.kayit("ollama")[-1]["govde"]["prompt"], "ğüşıöç")
    o.ayar(ollama=False)
    o.cagir("POST", "oku", {"url": "https://site.test/ikinci"})
    o.ayar(ollama=True, sayfa_kod=404)
    o.cagir("POST", "oku", {"url": "https://site.test/yok"})
    o.ayar(sayfa_kod=200)
    o.cagir("POST", "oku", {"url": "file:///etc/passwd"}, kod=None)
    adresler = [b["url"] for b in o.cagir("GET", "okunacaklar")]
    var(len(adresler) == 3 and not any("passwd" in a for a in adresler), adresler)


def w14(o):
    o.yaz("rss-kaynaklar.json", {"kaynaklar": [{"ad": "Deneme", "url": "https://site.test/rss.xml"}, {"ad": "Bozuk", "url": "https://site.test/yok.xml"}]})
    o.sil("rss-durum.json")
    o.tetikle("14", "Elle Test Et (RSS)")
    var(not any("Birinci haber" in m for m in o.telegram()), "ilk tur sessiz olmalı")
    o.ayar(haberler=[["h2", "İkinci haber"], ["h1", "Birinci haber"]])
    o.temiz()
    o.tetikle("14", "Her Sabah 08:15")
    iceriyor(o.telegram(), "kinci haber")
    var("Birinci haber" not in "\n".join(o.telegram()), "eski haber yeniden gönderildi")
    o.temiz()
    o.tetikle("14", "Her Sabah 08:15")
    var(not o.telegram(), "yeni haber yokken mesaj gitti")


def w15(o):
    o.yaz("gorevler.json", {"gorevler": [{"id": 1, "baslik": "Yedeklenecek", "durum": "acik"}]})
    o.tetikle("15", "Elle Test Et (Yedek)")
    gun = datetime.now().strftime("%Y-%m-%d")
    import glob
    import json
    dosyalar = glob.glob("/files/yedek/**/*", recursive=True)
    gorev = [d for d in dosyalar if d.endswith("gorevler.json")]
    akis = [d for d in dosyalar if d.endswith("workflows.json")]
    var(gorev and gun in gorev[0], f"görev yedeği yok: {dosyalar}")
    var(json.load(open(gorev[0], encoding="utf-8"))["gorevler"][0]["baslik"] == "Yedeklenecek", "yedek içeriği farklı")
    var(akis and "Görev Botu" in open(akis[0], encoding="utf-8").read(), f"workflow yedeği yok: {dosyalar}")
    o.tetikle("15", "Her Gece 03:00")


def w16(o):
    o.yaz("sayfa-takibi.json", {"sayfalar": [{"ad": "Duyurular", "url": "https://site.test/duyurular", "secici": "#d", "sonIz": None, "sonOzet": None, "sonKontrol": None, "sonHata": None}]})
    o.tetikle("16", "Elle Test Et (Sayfa)")
    var(not o.telegram(), "ilk tur sessiz olmalı")
    o.ayar(duyuru="Yeni sınav tarihi açıklandı")
    o.tetikle("16", "6 Saatte Bir")
    tek(o.telegram(), "Duyurular", "Yeni sınav")
    o.temiz()
    o.ayar(sayfa_kod=500)
    o.tetikle("16", "6 Saatte Bir")
    o.ayar(sayfa_kod=200)
    o.temiz()
    o.tetikle("16", "6 Saatte Bir")
    var(not o.telegram(), "geçici hata sonrası aynı sayfa 'değişti' sanıldı")


# ── 17–21 ──
def w17(o):
    o.yaz("servisler.json", {"servisler": [{"ad": "Web", "url": "https://site.test/servis", "yontem": "GET", "beklenenKod": 200, "icerir": "çalışıyor", "zamanAsimi": 5000, "esik": 2, "ardArda": 0, "uyarildi": False}]})
    o.tetikle("17", "Elle Test Et (Servis)")
    var(not o.telegram(), "servis ayaktayken mesaj gitti")
    o.ayar(servis_kod=502)
    o.tetikle("17", "Her 5 Dakikada (Servis)")
    var(not o.telegram(), "eşik 2 iken ilk hatada mesaj gitti")
    o.tetikle("17", "Her 5 Dakikada (Servis)")
    tek(o.telegram(), "Web", "502")
    o.tetikle("17", "Her 5 Dakikada (Servis)")
    var(len(o.telegram()) == 1, "aynı kesinti iki kez bildirildi")
    o.ayar(servis_kod=200)
    o.tetikle("17", "Her 5 Dakikada (Servis)")
    var(len(o.telegram()) == 2, "düzeldi mesajı gelmedi")
    d = o.cagir("GET", "servisler")
    var(d[0]["ad"] == "Web" and d[0]["kod"] == 200, d)


def pr(no, baslik):
    return {"id": no, "number": no, "title": baslik, "html_url": f"https://github.com/deneme/depo/pull/{no}", "updated_at": "2026-12-31T10:00:00Z",
            "created_at": "2026-12-30T10:00:00Z", "repository_url": "https://api.github.com/repos/deneme/depo", "user": {"login": "biri"}, "state": "open", "draft": False}


def w18(o):
    o.sil("github-durum.json")
    o.ayar(github={"review-requested": [pr(1, "Eski PR")]})
    o.tetikle("18", "Elle Test Et (GitHub)")
    var("Eski PR" not in "\n".join(o.telegram()), "ilk tur sessiz olmalı")
    o.ayar(github={"review-requested": [pr(1, "Eski PR"), pr(2, "Yeni PR")], "status:failure": [pr(3, "Kırık PR")]})
    o.temiz()
    o.tetikle("18", "Her 15 Dakikada (GitHub)")
    iceriyor(o.telegram(), "Yeni PR", "Kırık PR")
    var("Eski PR" not in "\n".join(o.telegram()), "eski PR yeniden bildirildi")
    var(all(k["anahtar"] == "Bearer sahte-github" for k in o.kayit("api.github.com")), "token başlığı eksik")


def w19(o):
    o.sil("parcacikalar.json")
    var(o.cagir("GET", "kodlar") == [], "dosya yokken liste boş dönmeli")
    var(o.cagir("POST", "kod", {"baslik": "Portu dinleyeni bul", "dil": "bash", "etiket": "ağ", "kod": "lsof -i :5678 | grep 'x' && echo \"tamam\""})["ok"], "kaydedilmedi")
    o.cagir("POST", "kod", {"baslik": "Başka", "kod": "ls"})
    l = o.cagir("GET", "kodlar?ara=port")
    var(len(l) == 1, l)
    sade = o.cagir("GET", f"kodlar?id={l[0]['id']}&sade=1")
    var(sade == "lsof -i :5678 | grep 'x' && echo \"tamam\"", sade)
    o.cagir("POST", "kod", {"komut": "sil", "id": 2}, kod=None)


def w20(o):
    import re
    var(re.match(r"[0-9a-f-]{36}\n", o.cagir("GET", "arac?islem=uuid")["sonuc"]), "uuid gelmedi")
    var("4" in o.cagir("POST", "arac", {"islem": "cron", "veri": "0 */4 * * *"})["sonuc"], "cron açıklaması yok")
    b = o.cagir("POST", "arac", {"islem": "base64", "veri": "çğ"})
    var(b["ok"] and "w6fEnw" in b["sonuc"], b)
    var(o.cagir("GET", "arac?islem=yokboyle", kod=None)["ok"] is False, "bilinmeyen işlem başarılı göründü")


def w21(o):
    o.sil("yakalanan-istekler.json")
    y = o.cagir("POST", "yakala?etiket=stripe", {"olay": "odeme.basarili"}, {"X-Imza": "abc", "Authorization": "Bearer cok-gizli-anahtar-123456"})
    var(y["ok"], y)
    o.cagir("GET", "yakala?kod=503&etiket=x", kod=503)
    l = o.cagir("GET", "istekler?adet=5")
    var("cok-gizli" not in str(l) and "cok-gizli" not in str(o.oku("yakalanan-istekler.json")), "gizli başlık dosyaya yazıldı")
    d = o.cagir("GET", f"istekler?id={y['id']}")
    iceriyor(str(d), "odeme.basarili")


# ── 22–26 ──
def w22(o):
    o.sil("aliskanliklar.json")
    o.cagir("POST", "aliskanlik", {"metin": "ekle Su iç (2 L)"})
    o.cagir("POST", "aliskanlik", {"metin": "ekle Kitap"})
    y = o.cagir("POST", "aliskanlik", {"metin": "yaptim 1"})
    var(y["ok"], y)
    o.tetikle("22", "Elle Test Et (Alışkanlık)")
    tek(o.telegram(), "Kitap")
    var("Su iç" not in o.telegram()[0], "yapılan alışkanlık hatırlatıldı")
    o.tetikle("22", "Her Akşam 21:00 (Alışkanlık)")
    var(len(o.telegram()) == 1, "aynı gün iki kez hatırlatıldı")


def w23(o):
    o.sil("butce.json")
    o.sil("harcamalar.json")
    var(o.cagir("GET", "butce"), "durum boş")
    o.cagir("POST", "butce", {"metin": "limit 1000"})
    o.yaz("harcamalar.json", {"harcamalar": [{"tarih": datetime.now().strftime("%Y-%m-%dT09:00:00.000Z"), "kimden": "Elle", "konu": "market", "tutar": 900, "paraBirimi": "TL"}]})
    o.tetikle("23", "Elle Test Et (Bütçe)")
    tek(o.telegram(), "900", "1.000")
    o.tetikle("23", "Her Akşam 20:00 (Bütçe)")
    var(len(o.telegram()) == 1, "aynı uyarı iki kez gitti")
    iceriyor(str(o.cagir("GET", "butce")), "900")


def w24(o):
    o.sil("abonelikler.json")
    yarin = (datetime.now() + timedelta(days=1)).day
    y = o.cagir("POST", "abonelik", {"metin": f"ekle Müzik 59,99 {yarin}"})
    var(y["ok"] and y["aylikYuk"], y)
    o.tetikle("24", "Elle Test Et (Abonelik)")
    tek(o.telegram(), "Müzik", "59,99", "arın")
    o.tetikle("24", "Her Sabah 09:30 (Abonelik)")
    var(len(o.telegram()) == 1, "aynı ödeme iki kez hatırlatıldı")


def w25(o):
    o.sil("tarihler.json")
    yarin = (datetime.now() + timedelta(days=1)).strftime("%d.%m")
    y = o.cagir("POST", "tarih", {"metin": f"ekle {yarin} Evlilik yıl dönümü"})
    var(y["ok"], y)
    o.tetikle("25", "Elle Test Et (Tarih)")
    tek(o.telegram(), "Evlilik yıl dönümü")
    o.tetikle("25", "Her Sabah 08:30 (Tarih)")
    var(len(o.telegram()) == 1, "aynı tarih iki kez hatırlatıldı")


def w26(o):
    for f in ("gorevler", "harcamalar", "butce", "aliskanliklar", "notlar", "abonelikler", "tarihler", "servisler"):
        o.sil(f + ".json")
    y = o.cagir("GET", "hafta")
    var(y["metin"], "dosyalar yokken rapor boş")
    o.yaz("gorevler.json", {"gorevler": [{"id": 1, "baslik": "Rapor görevi", "durum": "tamam", "tamamlanma": datetime.utcnow().isoformat() + "Z", "olusturulma": datetime.utcnow().isoformat() + "Z"}]})
    o.tetikle("26", "Elle Test Et (Rapor)")
    tek(o.telegram(), "1")
    o.tetikle("26", "Her Pazar 20:00 (Rapor)")


# ── 27–28 ──
def w27(o):
    for f in ("olaylar", "egitim-verisi"):
        o.sil(f + ".json")
    o.yaz("hata-kaynaklari.json", {"kaynaklar": [{"tur": "sentry", "ad": "web-app", "org": "deneme", "proje": "web-app", "adres": "https://sentry.io"}]})
    o.ayar(ai_json={"ciddiyet": "yuksek", "ozet": "Tanımsız değişken", "neden": "x boş geliyor", "oneri": ["x'i denetle"]})
    olay = {"proje": "web-app", "ortam": "production", "mesaj": "TypeError: x is undefined", "yigin": "at a.js:10"}
    o.cagir("POST", "olay", olay, kod=401)
    var(not o.telegram(), "anahtarsız istek bildirim üretti")
    o.cagir("POST", "olay", olay, ANAHTAR)
    tek(o.telegram(), "web-app", "x is undefined", "Tanımsız değişken")
    o.cagir("POST", "olay", olay, ANAHTAR)
    var(len(o.telegram()) == 1, "aynı hata iki kez bildirildi")
    o.cagir("GET", "olaylar", kod=401)
    var(o.cagir("GET", "olaylar", basliklar=ANAHTAR), "olay listesi boş")
    s = {"id": "77", "title": "ValueError: eski", "level": "error", "count": "3", "culprit": "app.py", "permalink": "https://sentry.io/77", "lastSeen": "2026-12-31T10:00:00Z", "metadata": {"type": "ValueError", "value": "eski"}}
    o.ayar(sentry=[s])
    o.tetikle("27", "Elle Test Et (Olay)")
    var(len(o.telegram()) == 1, "projenin ilk yoklaması sessiz olmalı")
    o.ayar(sentry=[s, {**s, "id": "78", "title": "KeyError: yeni", "metadata": {"type": "KeyError", "value": "yeni"}}])
    o.tetikle("27", "Her 10 Dakikada (Olay)")
    iceriyor(o.telegram(), "yeni")
    o.temiz()
    o.ayar(sentry_kod=401)
    o.tetikle("27", "Her 10 Dakikada (Olay)")
    iceriyor(o.telegram(), "401")
    o.ayar(sentry_kod=200, sentry=[], ai_json=None)


def w28(o):
    o.sil("is-kuyrugu.json")
    o.yaz("turler.json", {"kurallar": [{"tur": "kucuk-kod", "kelimeler": ["readme"]}]})
    k = lambda g, **x: o.cagir("POST", "kuyruk", g, ANAHTAR, **x)  # noqa: E731
    o.cagir("POST", "kuyruk", {"islem": "liste"}, kod=401)
    o.ayar(ai_json={"baslik": "Şifre akışı", "maddeler": [{"metin": "Formu ekle", "tur": "kod"}, {"metin": "README yaz", "tur": "ozet"}], "bitti": ["Testler geçer"]})
    k({"islem": "is", "metin": "web-app: şifremi unuttum ekle"})
    isler = o.oku("is-kuyrugu.json")["isler"]
    var(len(isler) == 1 and len(isler[0]["maddeler"]) == 2, isler)
    var(isler[0]["maddeler"][1]["tur"] == "kucuk-kod", "turler.json kuralı uygulanmadı")
    a = k({"islem": "al"})
    iceriyor(str(a), "Formu ekle")
    k({"islem": "sonuc", "id": 1, "madde": 1, "basarili": True, "ozet": "yapıldı"})
    b = k({"islem": "al"})
    iceriyor(str(b), "README yaz")
    o.temiz()
    k({"islem": "sonuc", "id": 1, "madde": 2, "basarili": False, "ozet": "olmadı"})
    iceriyor(o.telegram(), "❌")
    k({"islem": "devam", "id": 1})
    k({"islem": "iptal", "id": 1})
    o.ayar(ollama=False)
    k({"islem": "is", "metin": "web-app: model kapalı"})
    var(len(o.oku("is-kuyrugu.json")["isler"]) == 2, "model kapalıyken iş kayboldu")
    o.ayar(ollama=True, ai_json=None)


# ── 05: diğerlerinden sonra, onların verisiyle ──
def w05_yerel(o):
    for f in ("gorevler", "harcamalar", "notlar", "telegram-offset", "otopilot-komutlar", "otopilot-durum", "ajan-durum"):
        o.sil(f + ".json")
    o.yaz("fiyat-takibi.json", {"urunler": [{"ad": "Kulaklık", "url": "https://site.test/urun", "secici": ".fiyat", "esik": 1500, "sonFiyat": 1299.9}]})
    iceriyor(o.bot("/start"), "4242")
    iceriyor(o.bot("Süt al"), "Süt al")
    iceriyor(o.bot("/liste"), "Süt al")
    iceriyor(o.bot("/tamamla 1"), "Tamamlandı")
    iceriyor(o.bot("/harcama 149,90 market"), "149,9")
    iceriyor(o.bot("/harcamalar"), "149,9")
    iceriyor(o.bot("/fiyat"), "Kulaklık")
    iceriyor(o.bot("/not Fatura öde"), "Fatura öde")
    iceriyor(o.bot("/hatirlat 30dk çayı demle"), "çayı demle")
    o.bot("/hatirlat 23:59 saat denemesi")
    an = datetime.fromisoformat(o.oku("notlar.json")["notlar"][-1]["hatirlat"].replace("Z", "+00:00")).astimezone()
    var((an.hour, an.minute) == (23, 59), f"23:59 hatırlatması yerel saatle {an:%H:%M} olarak kuruldu (saat dilimi)")
    iceriyor(o.bot("/notlar"), "Fatura öde", "çayı demle")
    iceriyor(o.bot("/notsil 1"), "silindi")
    iceriyor(o.bot("/bugun"), "149,9")
    iceriyor(o.bot("/yardim"), "/harcama")
    iceriyor(o.bot("/yokboyle"), "/yardim")
    var(not o.bot("merhaba", sohbet=999), "yabancı sohbete yanıt verildi")
    var(all(g["baslik"] != "merhaba" for g in o.oku("gorevler.json")["gorevler"]), "yabancı sohbet görev ekledi")
    y = o.bot("Ekmek al", "/harcama 20 simit", "/not toplu", "/liste")
    var(len(y) == 4, f"tek turda gelen 4 mesaja {len(y)} yanıt: {y}")
    o.temiz()
    o.tetikle("05", "Her Sabah 08:00 (Bot)")
    tek(o.telegram(), "Ekmek al")


def w05_fis(o):
    foto = {"photo": [{"file_id": "fis-kucuk", "file_size": 900}, {"file_id": "fis-buyuk", "file_size": 90000}]}
    for f in ("fisler.json", "harcamalar.json"):
        o.sil(f)
    o.ayar(ai_json=fis())
    iceriyor(o.bot(foto), "fiş okunuyor", "Fiş #1", "Deneme Market", "1.250,50 TL")
    iceriyor(o.bot("/fis"), "#1 Deneme Market")
    iceriyor(o.bot("/fis onay 1"), "✅ Harcama kaydedildi")
    iceriyor(o.bot("/harcamalar"), "1.250,5")
    iceriyor(o.bot({"photo": [{"file_id": "silinmis"}]}), "indirilemedi")
    var(not o.bot(foto, sohbet=999), "yabancı sohbete yanıt gitti")
    o.ayar(ai_json=None)


def w05_iletiler(o):
    o.yaz("servisler.json", {"servisler": [{"ad": "Web", "url": "https://site.test/servis", "sonDurum": "ayakta", "sonKod": 200}]})
    o.ayar(ai_json={"baslik": "İş", "maddeler": [{"metin": "Adım", "tur": "kod"}]})
    iceriyor(o.bot("/ai merhaba"), "sahte model")
    o.bot("/aisifirla")
    iceriyor(o.bot("/oku https://site.test/botyazi"), "sahte model")
    iceriyor(o.bot("/servis"), "Web")
    iceriyor(o.bot("/pr"), "PR")
    iceriyor(o.bot("/kodkaydet Deneme #etiket\necho 1"), "Deneme")
    iceriyor(o.bot("/kod"), "Deneme")
    iceriyor(o.bot("/kodgetir 1"), "lsof")
    iceriyor(o.bot("/arac uuid"), "-")
    iceriyor(o.bot("/arac"), "uuid")
    o.cagir("POST", "yakala?etiket=stripe", {"olay": "odeme.basarili"})
    iceriyor(o.bot("/istekler"), "stripe")
    iceriyor(o.bot("/istek 1"), "odeme.basarili")
    o.bot("/istektemizle")
    iceriyor(o.bot("/aliskanlik ekle Yürüyüş"), "Yürüyüş")
    iceriyor(o.bot("/yaptim Yürüyüş"), "Yürüyüş")
    iceriyor(o.bot("/butce"), "TL")
    iceriyor(o.bot("/abonelik ekle Dizi 100 15"), "Dizi")
    iceriyor(o.bot("/tarih ekle 02.06 Doğum günü"), "Doğum günü")
    iceriyor(o.bot("/tarihler"), "Doğum günü")
    var(o.bot("/hafta"), "/hafta yanıtsız")
    iceriyor(o.bot("/olaylar"), "web-app")
    iceriyor(o.bot("/olay 1"), "web-app")
    iceriyor(o.bot("/olaykuyruk 1"), "#")
    o.bot("/olaysessiz 1")
    o.bot("/olayac 1")
    var(o.bot("/olaykapat 1 neden: boş; çözüm: denetim"), "/olaykapat yanıtsız")
    var(o.oku("egitim-verisi.json"), "eğitim örneği yazılmadı")
    iceriyor(o.bot("/is web-app: giriş ekle"), "Adım")
    var(o.bot("/kuyruk"), "/kuyruk yanıtsız")
    var(o.bot("/ajanlar"), "/ajanlar yanıtsız")
    var(o.bot("/oto"), "/oto yanıtsız")
    iceriyor(o.bot("/y /durum"), "yerelai yanıtı")
    k = o.kayit("yerelai")
    var(k and k[0]["anahtar"] == "sahte-komut" and k[0]["govde"]["metin"] == "/durum", k)
    o.ayar(yerelai_kod=401)
    var(o.bot("/y /durum"), "yerelai reddedince yanıt yok")
    o.ayar(yerelai_kod=200, ai_json=None)
    y = o.bot("/arac uuid", "/butce", "/servis")
    var(len(y) == 3, f"tek turda 3 iletme isteğine {len(y)} yanıt: {[m[:60] for m in y]}")


def kesinti(o):
    """Telegram kesikken hiçbir bildirim kaybolmamalı: servis dönünce aynı bildirim gelmeli."""
    g = datetime.now()
    yarin = g + timedelta(days=1)
    hatalar = []

    def dene(no, tetik, parca, hazirla=lambda: None, once=1):
        try:
            hazirla()
            for _ in range(once - 1):
                o.tetikle(no, tetik)
            o.temiz()
            o.ayar(telegram_kod=500)
            o.panel("POST", f"/workflows/{o.kimlik[no]}/run", {"triggerToStartFrom": {"name": tetik}})
            o.dur()
            var(o.telegram(), "gönderme denenmedi")
            o.ayar(telegram_kod=200)
            o.temiz()
            o.tetikle(no, tetik)
            iceriyor(o.telegram(), parca)
            o.temiz()
            o.tetikle(no, tetik)
            var(not any(parca in m for m in o.telegram()), "başarılı gönderimden sonra tekrarlandı")
        except Exception as e:  # noqa: BLE001
            hatalar.append(f"{no}: {str(e)[:200]}")
        finally:
            o.ayar(telegram_kod=200)

    def haber():
        o.yaz("rss-kaynaklar.json", {"kaynaklar": [{"ad": "Deneme", "url": "https://site.test/rss.xml"}]})
        o.sil("rss-durum.json")
        o.ayar(haberler=[["k1", "Eski"]])
        o.tetikle("14", "Her Sabah 08:15")
        o.ayar(haberler=[["k2", "Kesinti haberi"], ["k1", "Eski"]])

    def sayfa():
        o.yaz("sayfa-takibi.json", {"sayfalar": [{"ad": "Duyurular", "url": "https://site.test/duyurular", "secici": "#d"}]})
        o.tetikle("16", "6 Saatte Bir")
        o.ayar(duyuru="Kesinti duyurusu")

    def servis():
        o.yaz("servisler.json", {"servisler": [{"ad": "KesintiWeb", "url": "https://site.test/servis", "yontem": "GET", "beklenenKod": 200, "esik": 1}]})
        o.ayar(servis_kod=500)

    def github():
        o.sil("github-durum.json")
        o.ayar(github={}, servis_kod=200)
        o.tetikle("18", "Her 15 Dakikada (GitHub)")
        o.ayar(github={"review-requested": [pr(50, "Kesinti PR")]})

    def butce():
        o.yaz("butce.json", {"aylikLimit": 100, "kategoriler": [], "uyarilar": {"ay": None, "gonderilen": []}})
        o.yaz("harcamalar.json", {"harcamalar": [{"tarih": g.strftime("%Y-%m-%dT09:00:00.000Z"), "kimden": "x", "konu": "y", "tutar": 95}]})

    dene("09", "Her 5 Dakikada", "Kesinti notu", lambda: o.yaz("notlar.json", {"notlar": [{"id": 1, "metin": "Kesinti notu", "hatirlat": "2026-01-01T00:00:00.000Z", "durum": "acik"}]}))
    dene("14", "Her Sabah 08:15", "Kesinti haberi", haber)
    dene("16", "6 Saatte Bir", "Kesinti duyurusu", sayfa)
    dene("17", "Her 5 Dakikada (Servis)", "KesintiWeb", servis)
    dene("18", "Her 15 Dakikada (GitHub)", "Kesinti PR", github)
    dene("22", "Her Akşam 21:00 (Alışkanlık)", "Kesinti alışkanlığı", lambda: o.yaz("aliskanliklar.json", {
        "aliskanliklar": [{"id": 1, "ad": "Kesinti alışkanlığı", "gunler": [], "olusturulma": "2026-12-01T00:00:00.000Z"}], "sonHatirlatma": None}))
    dene("23", "Her Akşam 20:00 (Bütçe)", "95", butce)
    dene("24", "Her Sabah 09:30 (Abonelik)", "Kesinti aboneliği", lambda: o.yaz("abonelikler.json", {"abonelikler": [
        {"id": 1, "ad": "Kesinti aboneliği", "tutar": 10, "paraBirimi": "TL", "periyot": "aylik", "gun": yarin.day, "ay": None, "onceden": 3, "aktif": True, "sonHatirlatilan": None}]}))

    def tarih():
        o.sil("tarihler.json")
        o.cagir("POST", "tarih", {"metin": f"ekle {yarin:%d.%m} Kesinti tarihi"})

    dene("25", "Her Sabah 08:30 (Tarih)", "Kesinti tarihi", tarih)
    # 27: hata anlıktır; olay dosyada kalmalı, bildirimi sonraki boş turda gitmeli.
    try:
        o.sil("hata-kaynaklari.json")
        o.ayar(telegram_kod=500)
        o.cagir("POST", "olay", {"proje": "kesinti-app", "mesaj": "RangeError: kesinti"}, ANAHTAR)
        o.ayar(telegram_kod=200)
        o.temiz()
        o.tetikle("27", "Her 10 Dakikada (Olay)")
        iceriyor(o.telegram(), "RangeError: kesinti")
        o.temiz()
        o.tetikle("27", "Her 10 Dakikada (Olay)")
        var(not o.telegram(), "27 aynı bildirimi tekrarladı")
    except Exception as e:  # noqa: BLE001
        hatalar.append(f"27: {str(e)[:200]}")
    o.ayar(telegram_kod=200, servis_kod=200, github={}, haberler=[["h1", "Birinci haber"]], duyuru="Birinci duyuru")
    var(not hatalar, " | ".join(hatalar))


def fis(**k):
    return {"fis_mi": True, "satici": "Deneme Market", "tarih": datetime.now().strftime("%d.%m.%Y"), "toplam": "1.250,50",
            "para_birimi": "TL", "kategori": "Market", "kalemler": ["ekmek", "süt"], **k}


def coklu(ad, tur, veri):
    """curl -F foto=@fis.jpg'nin gönderdiği gövde."""
    s = "----deneme"
    return (f'--{s}\r\nContent-Disposition: form-data; name="foto"; filename="{ad}"\r\nContent-Type: {tur}\r\n\r\n'.encode()
            + veri + f"\r\n--{s}--\r\n".encode()), {**ANAHTAR, "Content-Type": f"multipart/form-data; boundary={s}"}


def w29(o):
    foto = b"\xff\xd8\xff\xe0" + bytes(range(256)) * 4
    for f in ("fisler.json", "harcamalar.json"):
        o.sil(f)
    o.ayar(ai_json=fis())
    govde, b = coklu("fis.jpg", "image/jpeg", foto)
    o.cagir("POST", "fis", govde, {**b, "x-webhook-anahtari": "yanlis"}, kod=401)
    var(not o.kayit("ollama"), "anahtarsız fotoğraf modele gitti")
    y = o.cagir("POST", "fis", govde, b)
    var(y["ok"] and y["fis"]["tutar"] == 1250.5 and y["bekleyen"] == 1, y)
    g = o.kayit("ollama")[-1]["govde"]
    var(base64.b64decode(g["messages"][0]["images"][0]) == foto, "modele giden fotoğraf bozuldu")
    var(g["model"] == "sahte-goren" and g["think"] is False, g["model"])
    var(not (o.dosya / "harcamalar.json").exists(), "onaysız harcama yazıldı")
    iceriyor(o.cagir("POST", "fis", govde, b)["mesaj"], "#1 ile aynı fiş")
    o.cagir("POST", "fis", {"metin": "onay"}, ANAHTAR, kod=404)
    var(o.cagir("POST", "fis", {"metin": "duzelt 1 1.100"}, ANAHTAR)["fis"]["tutar"] == 1100, "düzeltilmedi")
    iceriyor(o.cagir("POST", "fis", {"metin": "onay 1"}, ANAHTAR)["mesaj"], "kaydedildi", "1.100,00 TL")
    o.cagir("POST", "fis", {"metin": "onay 1"}, ANAHTAR, kod=404)
    o.cagir("POST", "fis", {"metin": "sil 2"}, ANAHTAR)
    h = o.oku("harcamalar.json")["harcamalar"]
    var(len(h) == 1 and h[0]["tutar"] == 1100 and o.oku("fisler.json") == {"sonNo": 2, "fisler": []}, h)
    iceriyor(str(o.cagir("GET", "butce")), "1100")      # bütçe nöbetçisi (23) aynı kaydı görüyor
    o.cagir("POST", "fis", *coklu("fatura.pdf", "application/pdf", b"%PDF-1.4 deneme"), kod=415)
    o.ayar(ollama=False)
    iceriyor(o.cagir("POST", "fis", govde, b, kod=502)["mesaj"], "FIS_MODEL")
    o.ayar(ollama=True, ai_json=fis(fis_mi=False))
    o.cagir("POST", "fis", govde, b, kod=422)
    var(o.oku("fisler.json")["fisler"] == [] and len(o.oku("harcamalar.json")["harcamalar"]) == 1, "hatalı istek dosyayı değiştirdi")
    o.ayar(ai_json=None)


def w30(o):
    for f in ("gorevler.json", "notlar.json"):
        o.sil(f)
    basla = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "deneme", "version": "1"}}
    var(o.mcp("initialize", basla, anahtar="yanlis")[0] in (401, 403), "yanlış anahtar kabul edildi")
    kod, y, s = o.mcp("initialize", basla)
    var(kod == 200 and y.get("result") and s, f"{kod} {y}")
    o.mcp("notifications/initialized", oturum=s, bildirim=True)
    araclar = {a["name"]: a for a in o.mcp("tools/list", oturum=s)[1]["result"]["tools"]}
    var(len(araclar) == 12 and "baslik" in araclar["gorev_ekle"]["inputSchema"]["properties"], list(araclar))

    def cagir(ad, **arg):
        r = o.mcp("tools/call", {"name": ad, "arguments": arg}, oturum=s)[1]
        o.bitir()
        var("result" in r and not r["result"].get("isError"), f"{ad}: {str(r)[:300]}")
        return r["result"]["content"][0]["text"]

    cagir("gorev_ekle", baslik='Tırnaklı "süt" al', **{"not": ""})
    iceriyor(cagir("gorevleri_listele"), "süt")
    var(o.oku("gorevler.json")["gorevler"][0]["baslik"] == 'Tırnaklı "süt" al', "başlık bozuldu")
    cagir("not_ekle", metin="MCP notu", hatirlat="30dk")
    iceriyor(cagir("notlari_listele"), "MCP notu")
    var(o.oku("notlar.json")["notlar"][0]["hatirlat"], "hatırlatma kurulmadı")
    for ad in set(araclar) - {"gorev_ekle", "gorevleri_listele", "not_ekle", "notlari_listele"}:
        yanit = cagir(ad)
        var(yanit and "yetkisiz" not in yanit, f"{ad}: {yanit[:200]}")


def w31(o):
    o.tetikle("31", "Her 5 Dakikada (Nabız)")
    o.tetikle("31", "Elle Test Et (Nabız)")
    k = o.kayit("yerelai", "/v1/olay")
    var(len(k) == 2 and all(x["imza"]["gecerli"] for x in k), k)
    var(k[0]["govde"] == {"proje": "n8n", "tur": "nabiz", "aralik_sn": 600}, k[0]["govde"])
    o.ayar(yerelai_kod=503)
    o.sil("hatalar.json")
    o.tetikle("31", "Elle Test Et (Nabız)", hata_beklenir=True)
    o.ayar(yerelai_kod=200)


def yayin(o):
    """Gerçek zamanlayıcı ayarlarıyla hepsi yayınlanabiliyor mu, 05 kendiliğinden yanıt veriyor mu?"""
    import json
    o.dur()
    for no in sorted(o.kimlik):
        if no == "04":
            continue
        asil = json.load(open(f"/ca/{no}.json", encoding="utf-8"))
        w = o.panel("GET", f"/workflows/{o.kimlik[no]}")
        zaman = {d["name"]: d["parameters"] for d in asil["nodes"] if d["type"].endswith("scheduleTrigger")}
        for d in w["nodes"]:
            d["parameters"] = zaman.get(d["name"], d["parameters"])
        y = o.panel("PATCH", f"/workflows/{o.kimlik[no]}", {"nodes": w["nodes"], "connections": w["connections"], "settings": w["settings"], "versionId": w["versionId"]})
        o.panel("POST", f"/workflows/{o.kimlik[no]}/activate", {"versionId": y["versionId"]})
    o.temiz()
    o.denetim("/mesaj", {"metinler": ["Zamanlayıcıdan görev"]})
    for _ in range(140):
        if any("Zamanlayıcıdan" in m for m in o.telegram()):
            break
        time.sleep(0.5)
    else:
        raise AssertionError("05 bir dakika içinde kendiliğinden çalışmadı")
    for no in ("05", "09", "17", "18", "27"):
        o.panel("POST", f"/workflows/{o.kimlik[no]}/deactivate", {})
    o.bitir()


# Üç ortam yan yana çalışır; senaryolar yalnız kendi bölümündekilerle dosya paylaşır.
ANA = [
    ("03", "Görev takibi", w03), ("08", "Takvim özeti", w08), ("09", "Not ve hatırlatma", w09),
    ("10", "Günaydın brifingi", w10), ("11", "Hata nöbetçisi", w11), ("12", "Yerel AI sohbet", w12),
    ("14", "RSS haber özeti", w14), ("16", "Sayfa takibi", w16), ("17", "Servis nöbetçisi", w17),
    ("18", "GitHub nöbetçisi", w18), ("19", "Kod kasası", w19), ("21", "Webhook yakalayıcı", w21),
    ("22", "Alışkanlık", w22), ("23", "Bütçe", w23), ("24", "Abonelik", w24),
    ("25", "Önemli tarihler", w25), ("26", "Haftalık rapor", w26), ("27", "Hata analisti", w27),
    ("28", "İş kuyruğu", w28), ("05", "Telegram botu: kendi komutları", w05_yerel), ("05", "Telegram botu: diğer akışlara ilettikleri", w05_iletiler),
    ("05", "Telegram botu: fiş fotoğrafı", w05_fis),
]
KESINTI = [
    ("01", "Önemli mail bildirimi", w01), ("02", "Günlük mail özeti", w02), ("04", "Yerel AI özet", w04),
    ("06", "Fiyat takibi", w06), ("07", "Fatura ve harcama", w07), ("13", "Link özetleyici", w13),
    ("20", "Araç kutusu", w20), ("09–27", "Telegram kesintisinde bildirim kaybolmuyor", kesinti), ("01–31", "Gerçek zamanlayıcılarla yayın", yayin),
]
YEDEK = [("15", "Yedekleme", w15), ("29", "Fiş fotoğrafı", w29), ("30", "MCP kapısı", w30), ("31", "Nabız", w31)]
BOLUMLER = {"ana": ANA, "kesinti": KESINTI, "yedek": YEDEK}


# ── Telegram ayarı boşken ──
def m_bildirim(o):
    g = datetime.now()
    yarin = g + timedelta(days=1)
    o.ayar(takvim=[{"id": "1", "status": "confirmed", "summary": "Diş", "start": {"date": g.strftime("%Y-%m-%d")}, "end": {"date": g.strftime("%Y-%m-%d")}}])
    hatalar = []

    def dene(no, tetik, *parcalar):
        try:
            o.temiz()
            o.tetikle(no, tetik)
            mail(o, *parcalar)
            var(not o.telegram(), "Telegram'a istek gitti")
        except Exception as e:  # noqa: BLE001
            hatalar.append(f"{no}: {str(e)[:220]}")

    dene("08", "Her Sabah 07:45", "Diş")
    o.yaz("notlar.json", {"notlar": [{"id": 1, "metin": "Mail notu", "hatirlat": "2026-01-01T00:00:00.000Z", "durum": "acik"}]})
    dene("09", "Her 5 Dakikada", "Mail notu")
    dene("10", "Her Sabah 07:30", "Günaydın")
    o.yaz("rss-kaynaklar.json", {"kaynaklar": [{"ad": "Deneme", "url": "https://site.test/rss.xml"}]})
    o.tetikle("14", "Her Sabah 08:15")
    o.ayar(haberler=[["h9", "Mail haberi"], ["h2", "İkinci haber"], ["h1", "Birinci haber"]])
    dene("14", "Her Sabah 08:15", "Mail haberi")
    o.yaz("sayfa-takibi.json", {"sayfalar": [{"ad": "Duyurular", "url": "https://site.test/duyurular", "secici": "#d"}]})
    o.tetikle("16", "6 Saatte Bir")
    o.ayar(duyuru="Mail duyurusu")
    dene("16", "6 Saatte Bir", "Mail duyurusu")
    o.yaz("servisler.json", {"servisler": [{"ad": "Web", "url": "https://site.test/servis", "yontem": "GET", "beklenenKod": 200, "esik": 2}]})
    o.ayar(servis_kod=500)
    o.tetikle("17", "Her 5 Dakikada (Servis)")
    dene("17", "Her 5 Dakikada (Servis)", "Web")
    o.tetikle("18", "Her 15 Dakikada (GitHub)")
    o.ayar(servis_kod=200, github={"review-requested": [pr(9, "Mail PR")]})
    dene("18", "Her 15 Dakikada (GitHub)", "Mail PR")
    o.yaz("aliskanliklar.json", {"aliskanliklar": [{"id": 1, "ad": "Mail alışkanlığı", "gunler": [], "olusturulma": "2026-12-01T00:00:00.000Z"}], "sonHatirlatma": None})
    dene("22", "Her Akşam 21:00 (Alışkanlık)", "Mail alışkanlığı")
    o.yaz("butce.json", {"aylikLimit": 100, "kategoriler": [], "uyarilar": {"ay": None, "gonderilen": []}})
    o.yaz("harcamalar.json", {"harcamalar": [{"tarih": g.strftime("%Y-%m-%dT09:00:00.000Z"), "kimden": "x", "konu": "y", "tutar": 95}]})
    dene("23", "Her Akşam 20:00 (Bütçe)", "95")
    o.yaz("abonelikler.json", {"abonelikler": [{"id": 1, "ad": "Mail aboneliği", "tutar": 10, "paraBirimi": "TL", "periyot": "aylik", "gun": yarin.day, "ay": None, "onceden": 3, "aktif": True, "sonHatirlatilan": None}]})
    dene("24", "Her Sabah 09:30 (Abonelik)", "Mail aboneliği")
    o.sil("tarihler.json")
    o.cagir("POST", "tarih", {"metin": f"ekle {yarin:%d.%m} Mail tarihi"})
    dene("25", "Her Sabah 08:30 (Tarih)", "Mail tarihi")
    dene("26", "Her Pazar 20:00 (Rapor)", "")
    o.ayar(takvim=[], github={}, duyuru="Birinci duyuru", haberler=[["h1", "Birinci haber"]])
    var(not hatalar, " | ".join(hatalar))


def m_hata(o):
    o.yaz("gorevler.json", "{bozuk")
    o.cagir("POST", "gorev", {"baslik": "x"}, kod=None, hata_beklenir=True)
    o.dur()
    mail(o, "Görev Takibi")
    o.sil("gorevler.json")


def m_olay(o):
    o.cagir("POST", "olay", {"proje": "mail-app", "mesaj": "RangeError: mail"}, ANAHTAR)
    mail(o, "mail-app")


TELEGRAMSIZ = [("08–26", "Bildirimler mail olarak gidiyor", m_bildirim), ("11", "Hata nöbetçisi mail", m_hata), ("27", "Hata analisti mail", m_olay)]
