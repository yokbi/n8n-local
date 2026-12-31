"""Bütün workflow'ları gerçek n8n'de, internete kapalı geçici ortamlarda çalıştırır (≈1–1,5 dk).

    python testler/canli_deneme.py              # hepsi
    python testler/canli_deneme.py 05 27        # yalnız bu numaralar
    python testler/canli_deneme.py --birak      # bitince ortamı silme (incelemek için)
    python testler/canli_deneme.py --temizle    # bırakılan ortamı sil

Docker gerekir. .env, local-files ve çalışan n8n'e dokunmaz: kendi kapsayıcılarını, birimlerini ve
dışarı çıkışı olmayan ağlarını kurar, sonunda siler. Bütün dış servisler sahtedir (testler/canli/servisler.py).
Süre kısalsın diye birbirinden bağımsız üç ortam yan yana çalışır; boşta ≈2 GB bellek gerekir.
"""
import json
import os
import pathlib
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

KOK = pathlib.Path(__file__).resolve().parent.parent
N8N = "docker.n8n.io/n8nio/n8n:2.35.3"
PYTHON = "python:3.12-slim"
ALANLAR = ("api.telegram.org api.github.com sentry.io site.test www.googleapis.com gmail.googleapis.com "
           "oauth2.googleapis.com api.open-meteo.com www.tcmb.gov.tr").split()
ORTAM = {
    "N8N_ENCRYPTION_KEY": "yalniz-deneme", "GENERIC_TIMEZONE": "Europe/Istanbul", "TZ": "Europe/Istanbul",
    "N8N_DIAGNOSTICS_ENABLED": "false", "N8N_VERSION_NOTIFICATIONS_ENABLED": "false", "N8N_TEMPLATES_ENABLED": "false",
    "N8N_PERSONALIZATION_ENABLED": "false", "N8N_CONCURRENCY_PRODUCTION_LIMIT": "1",
    "N8N_BLOCK_ENV_ACCESS_IN_NODE": "false", "N8N_RESTRICT_FILE_ACCESS_TO": "/files", "N8N_SECURE_COOKIE": "false",
    "NODE_EXTRA_CA_CERTS": "/ca/ca.pem", "PATH": "/ca/saat:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
    "TELEGRAM_BOT_TOKEN": "1:sahte", "TELEGRAM_CHAT_ID": "4242", "OLLAMA_URL": "http://site.test:11434",
    "OLLAMA_MODEL": "sahte-model", "YERELAI_URL": "http://site.test:8790", "YERELAI_ANAHTARI": "sahte-komut",
    "WEBHOOK_ANAHTARI": "sahte-webhook", "GITHUB_TOKEN": "sahte-github", "GITHUB_KULLANICI": "deneme",
    "SENTRY_TOKEN": "sahte-sentry", "FIS_MODEL": "sahte-goren", "YERELAI_NABIZ_ANAHTARI": "yk1." + "0" * 16 + "." + "s" * 43, "RSS_AI_OZET": "1", "HAVA_SEHIR": "Ankara", "HAVA_ENLEM": "39.9", "HAVA_BOYLAM": "32.8",
}
TELEGRAMSIZ = {"TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": "", "BILDIRIM_MAIL": "ben@site.test"}


def docker(*a, girdi=None, kontrol=True):
    r = subprocess.run(["docker", *a], capture_output=True, input=girdi, env={**os.environ, "MSYS_NO_PATHCONV": "1"})
    cikti = r.stdout.decode("utf-8", "replace")
    if kontrol and r.returncode:
        raise SystemExit(f"docker {a[0]} başarısız: {r.stderr.decode('utf-8', 'replace').strip()[-600:]}")
    return r.returncode, cikti


def saat_sarmalayici():
    """docker-compose.yml'deki n8n_node betiği: deneme, gerçek kurulumla aynı saat düzeltmesini kullanır."""
    _, y = docker("compose", "-f", str(KOK / "docker-compose.yml"), "config", "--no-interpolate", "--format", "json")
    return json.loads(y)["configs"]["n8n_node"]["content"].replace("$$", "$").replace("\r", "").encode()


class Yigin:
    """Kendi ağı, sahte servisleri ve n8n'i olan bir ortam."""

    def __init__(self, ad):
        self.ad = "n8n-deneme-" + ad
        self.cikti = []

    def temizle(self):
        docker("rm", "-f", self.ad + "-n8n", self.ad + "-sahte", kontrol=False)
        docker("volume", "rm", "-f", self.ad + "-files", self.ad + "-ca", self.ad + "-veri", kontrol=False)
        docker("network", "rm", self.ad, kontrol=False)

    def kur(self, sarmalayici):
        docker("network", "create", "--internal", self.ad)
        # Yalnız bu ortamın güvendiği, her koşuda yeniden üretilen sertifika.
        betik = (
            "cd /ca && openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=deneme-ca -keyout ca.key -out ca.pem "
            "&& openssl req -newkey rsa:2048 -nodes -subj /CN=site.test -keyout sunucu.key -out s.csr "
            "&& printf 'subjectAltName=" + ",".join("DNS:" + a for a in ALANLAR) + "' > s.ext "
            "&& openssl x509 -req -in s.csr -CA ca.pem -CAkey ca.key -CAcreateserial -days 2 -extfile s.ext -out sunucu.pem "
            "&& chmod 644 ca.pem && mkdir -p saat /files/yedek && cat > saat/node && chmod 755 saat/node "
            "&& chown 1000:1000 /files /files/yedek")
        birim = ["-v", self.ad + "-files:/files", "-v", self.ad + "-ca:/ca"]
        docker("run", "--rm", "-i", "--network", "none", *birim, PYTHON, "sh", "-c", betik, girdi=sarmalayici)
        takma = [x for a in ALANLAR for x in ("--network-alias", a)]
        docker("run", "-d", "--name", self.ad + "-sahte", "--network", self.ad, *takma, *birim, "-e", "TZ=Europe/Istanbul",
               "-e", "PYTHONUTF8=1", "-v", f"{KOK / 'testler' / 'canli'}:/deneme:ro", "-v", f"{KOK / 'workflows'}:/workflows:ro",
               PYTHON, "python", "/deneme/servisler.py")

    def n8n(self, **ek):
        docker("rm", "-f", self.ad + "-n8n", kontrol=False)
        ortam = [x for k, v in {**ORTAM, **ek}.items() for x in ("-e", f"{k}={v}")]
        docker("run", "-d", "--name", self.ad + "-n8n", "--network", self.ad, "--network-alias", "n8n", *ortam,
               "-v", self.ad + "-files:/files", "-v", self.ad + "-ca:/ca:ro", "-v", self.ad + "-veri:/home/node/.n8n", N8N)

    def surucu(self, *a):
        kod, cikti = docker("exec", self.ad + "-sahte", "sh", "-c", 'exec python /deneme/surucu.py "$@" 2>&1', "-", *a, kontrol=False)
        self.cikti.append(cikti)
        return kod

    def oku(self, dosya):
        return docker("exec", self.ad + "-sahte", "cat", dosya, kontrol=False)[1]


def telegramsiz(y, secili):
    y.n8n(**TELEGRAMSIZ)
    sonuc = y.surucu("kur") or y.surucu("telegramsiz", *secili)
    # Workflow 15 panel API anahtarını .env'den okur: kullanıcı gibi, anahtarla yeniden başlatılır.
    y.n8n(N8N_API_KEY=y.oku("/ca/api-anahtari").strip())
    return y.surucu("dene", "yedek", *secili) or sonuc


def ana(y, secili):
    y.n8n()
    return y.surucu("kur") or y.surucu("dene", "ana", *secili)


def kesinti(y, secili):
    y.n8n()
    return y.surucu("kur") or y.surucu("dene", "kesinti", *secili)


def kapsam(yiginlar):
    calisan, yutulan, sayi = {}, {}, 0
    for y in yiginlar:
        y.surucu("kapsam")
        y.cikti.pop()
        try:
            k = json.loads(y.oku("/ca/kapsam.json"))
        except ValueError:
            continue
        sayi += k["sayi"]
        for no, adlar in k["calisan"].items():
            calisan.setdefault(no, set()).update(adlar)
        for no, dugum, hata, adet in k["yutulan"]:
            yutulan[(no, dugum, hata)] = yutulan.get((no, dugum, hata), 0) + adet
    print("\nDurdurmadan geçilen hatalar (çoğu senaryonun bilerek ürettiği kesintilerdir):")
    for (no, dugum, hata), adet in sorted(yutulan.items()):
        print(f"  {no} {dugum}: {hata} ×{adet}")
    toplam, eksik = 0, []
    for f in sorted((KOK / "workflows").glob("*.json")):
        adlar = [d["name"] for d in json.loads(f.read_text(encoding="utf-8"))["nodes"] if "stickyNote" not in d["type"]]
        toplam += len(adlar)
        eksik += [f"  {f.name[:2]} {a}" for a in adlar if a not in calisan.get(f.name[:2], set())]
    print(f"\nKapsam: {toplam - len(eksik)}/{toplam} düğüm, {sayi} çalışma." + (" Hiç çalışmayanlar:" if eksik else ""))
    print("\n".join(eksik))


def main():
    args = sys.argv[1:]
    secili = [a for a in args if a.isdigit()]
    isler = {"a": telegramsiz, "b": ana, "c": kesinti}
    yiginlar = {ad: Yigin(ad) for ad in isler}
    if "--temizle" in args:
        for y in yiginlar.values():
            y.temizle()
        return 0
    bas = time.time()
    sarmalayici = saat_sarmalayici()

    def kos(ad):
        y = yiginlar[ad]
        y.temizle()
        y.kur(sarmalayici)
        kotu = isler[ad](y, secili)
        y.cikti.append(f"  ({y.ad}: {time.time() - bas:.0f} sn)\n")
        return kotu

    try:
        with ThreadPoolExecutor(len(isler)) as havuz:
            isten = {ad: havuz.submit(kos, ad) for ad in isler}
        for ad in isler:
            print("".join(yiginlar[ad].cikti).rstrip())
        sonuc = any(i.result() for i in isten.values())
        if not secili:
            kapsam(yiginlar.values())
        return int(sonuc)
    finally:
        if "--birak" in args:
            print("Ortam bırakıldı. Değişen akışı yeniden denemek: docker exec n8n-deneme-b-sahte python /deneme/surucu.py yukle, "
                  "sonra: … surucu.py dene ana 08. Silmek: python testler/canli_deneme.py --temizle")
        else:
            for y in yiginlar.values():
                y.temizle()
        print(f"Süre: {time.time() - bas:.0f} sn")


if __name__ == "__main__":
    raise SystemExit(main())
