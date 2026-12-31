"""Canlı denemenin sürücüsü: sahte servis kapsayıcısının içinde çalışır, n8n'i kendi API'siyle kullanır.

kur          → panel hesabı, API anahtarı; bütün workflow'ları yükler ve yayınlar
telegramsiz  → Telegram ayarı boşken bildirimin mail olarak gittiğini denetler
dene BÖLÜM   → bölümdeki (ana, kesinti, yedek) her workflow'u gerçek tetikleyicisinden çalıştırır, sonucu denetler
yukle        → açık bırakılan ortamda değişen workflow'ları tazeler
kapsam       → çalışan düğümleri ve durdurmadan geçilen hataları /ca/kapsam.json'a yazar
"""
import glob
import http.client
import json
import os
import pathlib
import sys
import time
import traceback

import senaryolar

DOSYA = pathlib.Path("/files")
DURUM = pathlib.Path("/ca/durum.json")
EPOSTA, PAROLA = "deneme@site.test", "Deneme-" + "1234-abcd"   # yalnız bu geçici ortamın hesabı
ANAHTAR = {"x-webhook-anahtari": "sahte-webhook"}
MCP_ANAHTARI = "sahte-mcp-anahtari"


class Hata(AssertionError):
    pass


def http_(host, port, yontem, yol, govde=None, basliklar=None, sure=90):
    b = http.client.HTTPConnection(host, port, timeout=sure)
    ham = govde if isinstance(govde, (bytes, type(None))) else json.dumps(govde, ensure_ascii=False).encode()
    b.request(yontem, yol, ham, {"Content-Type": "application/json", **(basliklar or {})})
    y = b.getresponse()
    metin = y.read().decode("utf-8", "replace")
    try:
        veri = json.loads(metin)
    except ValueError:
        veri = metin
    return y.status, veri, y


class Ortam:
    """Senaryoların kullandığı yüzey."""

    def __init__(self):
        self.cerez, self.kimlik, self.son, self.hesap = "", {}, 0, {}
        self.dosya = DOSYA
        if DURUM.exists():
            self.__dict__.update(json.loads(DURUM.read_text()))

    def kaydet(self):
        DURUM.write_text(json.dumps({k: self.__dict__[k] for k in ("cerez", "kimlik", "son", "hesap")}))

    # n8n paneli
    def panel(self, yontem, yol, govde=None):
        kod, veri, y = http_("n8n", 5678, yontem, "/rest" + yol, govde, {"Cookie": self.cerez})
        for c in y.headers.get_all("Set-Cookie") or []:
            if c.startswith("n8n-auth="):
                self.cerez = c.split(";")[0]
        if kod >= 400:
            raise Hata(f"n8n {yontem} {yol} → {kod} {str(veri)[:300]}")
        return veri.get("data", veri) if isinstance(veri, dict) else veri

    def hazir_bekle(self):
        for _ in range(180):
            try:
                if http_("n8n", 5678, "GET", "/healthz/readiness", sure=3)[0] == 200 and \
                        http_("n8n", 5678, "GET", "/rest/settings", sure=3)[0] == 200:
                    return
            except OSError:
                pass
            time.sleep(0.5)
        raise Hata("n8n 90 saniyede açılmadı")

    def giris(self):
        self.panel("POST", "/login", {"emailOrLdapLoginId": EPOSTA, "password": PAROLA})

    # sahte servisler
    def denetim(self, yol, govde=None):
        return http_("127.0.0.1", 9000, "POST" if govde is not None else "GET", yol, govde)[1]

    def ayar(self, **k):
        self.denetim("/ayar", k)

    def kayit(self, servis=None, parca=""):
        return [k for k in self.denetim("/kayit")["kayit"] if (not servis or k["servis"] == servis) and parca in k["yol"]]

    def telegram(self):
        return [k["govde"].get("text", "") for k in self.kayit("api.telegram.org", "sendMessage")]

    def mailler(self):
        return self.denetim("/kayit")["giden"]

    # dosyalar
    def oku(self, ad):
        return json.loads((DOSYA / ad).read_text(encoding="utf-8"))

    def yaz(self, ad, veri):
        p = DOSYA / ad
        p.write_text(veri if isinstance(veri, str) else json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
        os.chown(p, 1000, 1000)

    def sil(self, ad):
        (DOSYA / ad).unlink(missing_ok=True)

    # çalıştırma
    def calismalar(self, sinir=100):
        return self.panel("GET", f"/executions?limit={sinir}")["results"]

    def dur(self, sure=60):
        """Başlamış bütün çalışmalar bitene kadar bekler; bu adımda oluşanları döndürür."""
        son, sakin = time.time() + sure, 0
        while time.time() < son:
            acik = [c for c in self.calismalar() if c["status"] in ("running", "new", "waiting")]
            sakin = 0 if acik else sakin + 1
            if sakin >= 2:
                yeni = [c for c in self.calismalar() if int(c["id"]) > self.son]
                self.son = max([self.son] + [int(c["id"]) for c in yeni])
                return yeni
            time.sleep(0.08)
        raise Hata("çalışma bitmedi: " + str([(c["workflowName"], c["status"]) for c in acik]))

    def bitir(self, hata_beklenir=False):
        yeni = self.dur()
        kotu = [c for c in yeni if c["status"] not in ("success",)]
        if kotu and not hata_beklenir:
            raise Hata("; ".join(f"{c['workflowName'][:28]}: {self.neden(c['id'])}" for c in kotu))
        if hata_beklenir and not kotu:
            raise Hata("hata bekleniyordu, çalışma başarılı göründü")
        return yeni

    def calisma(self, kimlik):
        c = self.panel("GET", f"/executions/{kimlik}")
        return coz(c["data"])["resultData"] if isinstance(c.get("data"), str) else {}

    def neden(self, kimlik):
        r = self.calisma(kimlik)
        h = r.get("error") or {}
        return f"{(h.get('node') or {}).get('name') or r.get('lastNodeExecuted')} → {str(h.get('message'))[:200]} {str(h.get('description') or '')[:160]}"

    def tetikle(self, no, dugum, hata_beklenir=False):
        """Workflow'u panelden, seçilen tetikleyiciden başlatır (zamanlayıcı ve elle)."""
        self.panel("POST", f"/workflows/{self.kimlik[no]}/run", {"triggerToStartFrom": {"name": dugum}})
        return self.bitir(hata_beklenir)

    def cagir(self, yontem, yol, govde=None, basliklar=None, kod=200, hata_beklenir=False):
        """Yayındaki webhook'u çağırır."""
        k, veri, y = http_("n8n", 5678, yontem, "/webhook/" + yol, govde, basliklar)
        yeni = self.bitir(hata_beklenir)
        if kod is not None and k != kod:
            raise Hata(f"{yontem} /{yol}: HTTP {kod} bekleniyordu, {k} geldi: {str(veri)[:200]}")
        if not yeni:
            raise Hata(f"{yontem} /{yol}: hiç çalışma oluşmadı ({k} {str(veri)[:120]})")
        return veri

    def bot(self, *metinler, sohbet=4242):
        """Telegram'dan mesaj gelmiş gibi yapar, bot turunu çalıştırır, verilen yanıtları döndürür."""
        self.denetim("/temizle", {})
        self.denetim("/mesaj", {"metinler": list(metinler), "sohbet": sohbet})
        self.tetikle("05", "Her Dakika")
        return self.telegram()

    def mcp(self, yontem=None, veri=None, anahtar=MCP_ANAHTARI, oturum=None, bildirim=False):
        """MCP istemcisi: tek bir JSON-RPC isteği. (HTTP kodu, sonuç, oturum) döndürür."""
        g = {"jsonrpc": "2.0", "method": yontem, "params": veri or {}, **({} if bildirim else {"id": 1})}
        b = {"Accept": "application/json, text/event-stream", "Authorization": "Bearer " + anahtar, **({"Mcp-Session-Id": oturum} if oturum else {})}
        kod, y, ham = http_("n8n", 5678, "POST", "/mcp/yerel-araclar", g, b, sure=40)
        if isinstance(y, str) and "data:" in y:     # yanıt olay akışı olarak da gelebilir
            y = json.loads(next(s[5:] for s in y.splitlines() if s.startswith("data:")))
        return kod, y, ham.headers.get("Mcp-Session-Id") or oturum

    def posta(self, konu, metin, **k):
        once = self.son
        self.denetim("/posta", {"konu": konu, "metin": metin, **k})
        time.sleep(1.2)
        return [c for c in self.bitir() if int(c["id"]) > once]

    def temiz(self):
        self.denetim("/temizle", {})


def coz(metin):
    """n8n'in 'flatted' biçimini açar: metin olan her değer dizideki bir sıraya işaret eder."""
    d, bellek = json.loads(metin), {}

    def ac(i):
        if i in bellek:
            return bellek[i]
        v = d[i]
        if isinstance(v, dict):
            bellek[i] = s = {}
            s.update({k: ac(int(x)) if isinstance(x, str) else x for k, x in v.items()})
        elif isinstance(v, list):
            bellek[i] = s = []
            s.extend(ac(int(x)) if isinstance(x, str) else x for x in v)
        else:
            s = v
        return s
    return ac(0)


# ── kurulum ──
def kur(o):
    o.panel("POST", "/owner/setup", {"email": EPOSTA, "firstName": "Deneme", "lastName": "Hesabı", "password": PAROLA})
    k = o.panel("POST", "/api-keys", {"label": "deneme", "expiresAt": None, "scopes": ["workflow:list", "workflow:read"]})
    pathlib.Path("/ca/api-anahtari").write_text(k["rawApiKey"])


def workflowlar():
    for f in sorted(glob.glob("/workflows/*.json")):
        yield os.path.basename(f)[:2], json.loads(pathlib.Path(f).read_text(encoding="utf-8"))


ILETILER = {"AI Workflow": "12", "Link Workflow": "13", "Servis Workflow": "17", "GitHub Workflow": "18", "Kod Workflow": "19",
            "Araç Workflow": "20", "İstek Workflow": "21", "Alışkanlık Workflow": "22", "Bütçe Workflow": "23", "Abonelik Workflow": "24",
            "Tarih Workflow": "25", "Rapor Workflow": "26", "Olay Workflow": "27", "Kuyruk Workflow": "28", "Fiş Workflow": "29"}


def yukle(o):
    """Kullanıcının panelde yaptığını yapar: içe aktarır, hesapları ve 'İlet' hedeflerini seçer, yayınlar."""
    token = {"access_token": "sahte", "refresh_token": "sahte", "token_type": "Bearer", "expires_in": 999999, "scope": "x"}
    google = {"clientId": "x", "clientSecret": "x", "oauthTokenData": token}
    hesap = o.hesap
    for tur, veri in {
        "smtp": {"user": "ben", "password": "x", "host": "site.test", "port": 2525, "secure": False, "disableStartTls": True},
        "imap": {"user": "ben", "password": "x", "host": "site.test", "port": 1143, "secure": False, "allowUnauthorizedCerts": True},
        "httpBearerAuth": {"token": MCP_ANAHTARI}, "gmailOAuth2": google, "googleCalendarOAuth2Api": google}.items():
        if tur in hesap:
            continue
        hesap[tur] = {"id": o.panel("POST", "/credentials", {"name": tur, "type": tur, "data": veri})["id"], "name": tur}
    turler = {"emailSend": "smtp", "emailReadImap": "imap", "gmail": "gmailOAuth2", "googleCalendar": "googleCalendarOAuth2Api",
              "mcpTrigger": "httpBearerAuth"}
    hepsi = dict(workflowlar())
    for no in sorted(hepsi, key=lambda n: (n != "11", n == "05", n == "27", n)):   # hedefler, kendilerini çağıranlardan önce
        w = hepsi[no]
        for d in w["nodes"]:
            tur = d["type"].split(".")[-1]
            if tur in turler:
                d["credentials"] = {turler[tur]: hesap[turler[tur]]}
            if tur == "executeWorkflow":
                hedef = next(v for k, v in ILETILER.items() if d["name"].startswith(k))
                if hedef in o.kimlik:
                    d["parameters"]["workflowId"] = {"__rl": True, "mode": "id", "value": o.kimlik[hedef]}
                    d.pop("disabled", None)
        # Zamanlayıcılar senaryonun ortasında kendiliğinden çalışmasın; gerçek ayarları sonda yayınlanır.
        yalin = json.loads(json.dumps(w["nodes"]))
        for d in w["nodes"]:
            if d["type"].endswith("scheduleTrigger"):
                d["parameters"] = {"rule": {"interval": [{"field": "cronExpression", "expression": "0 4 29 2 *"}]}}
        ayar = {**(w.get("settings") or {}), "saveDataSuccessExecution": "all", "saveManualExecutions": True}
        if no != "11":
            ayar["errorWorkflow"] = o.kimlik.get("11", "")
        govde = {"name": w["name"], "nodes": w["nodes"], "connections": w["connections"], "settings": ayar}
        if no in o.kimlik:
            surum = o.panel("GET", f"/workflows/{o.kimlik[no]}")["versionId"]
            o.panel("PATCH", f"/workflows/{o.kimlik[no]}", {**govde, "versionId": surum})
        else:
            o.kimlik[no] = o.panel("POST", "/workflows", govde)["id"]
        (pathlib.Path("/ca") / f"{no}.json").write_text(json.dumps({"nodes": yalin}))
    kotu = 0
    for no in sorted(hepsi, key=lambda n: (n == "05", n == "27", n)):
        if not any(d["type"].split(".")[-1] in TETIKLEYEN for d in hepsi[no]["nodes"]):
            continue    # yalnız elle çalıştırılır (04), yayınlanmaz
        try:
            yayinla(o, no)
        except Hata as e:
            kotu += 1
            print(f"  ✗ {no} yayınlanamadı: {str(e)[:500]}", flush=True)
    return kotu


TETIKLEYEN = {"webhook", "scheduleTrigger", "errorTrigger", "executeWorkflowTrigger", "emailReadImap", "mcpTrigger"}


def yayinla(o, no):
    w = o.panel("GET", f"/workflows/{o.kimlik[no]}")
    o.panel("POST", f"/workflows/{o.kimlik[no]}/activate", {"versionId": w["versionId"]})


# ── koşu ──
def kos(o, bolumler, secili):
    kotu = 0
    for no, ad, islev in bolumler:
        if secili and no not in secili:
            continue
        try:
            o.temiz()
            islev(o)
            print(f"  ✓ {no} {ad}", flush=True)
        except Exception as e:  # noqa: BLE001 - her senaryo kendi başına raporlanır
            kotu += 1
            satir = next((s.lineno for s in reversed(traceback.extract_tb(e.__traceback__)) if "senaryolar" in s.filename), "?")
            print(f"  ✗ {no} {ad} (senaryolar.py:{satir})\n      {type(e).__name__}: {str(e)[:600]}", flush=True)
            o.ayar(ollama=True, telegram_kod=200, sayfa_kod=200, servis_kod=200, sentry_kod=200, hava_kod=200, yerelai_kod=200)
            try:
                o.dur()
            except Hata:
                pass
    return kotu


def kapsam(o):
    """Hangi düğümler çalıştı, hangi hatalar çalışmayı durdurmadan geçti: /ca/kapsam.json"""
    calisan, yutulan, sayi = {}, {}, 0
    ters = {v: k for k, v in o.kimlik.items()}
    imlec = ""
    while True:
        liste = o.panel("GET", f"/executions?limit=100{imlec}")["results"]
        for c in liste:
            no = ters.get(c["workflowId"], "?")
            sayi += 1
            for dugum, turlar in (o.calisma(c["id"]).get("runData") or {}).items():
                calisan.setdefault(no, set()).add(dugum)
                ogeler = [x for t in turlar for dal in (t.get("data") or {}).get("main") or [] for x in dal or []]
                for h in [(x.get("json") or {}).get("error") for x in ogeler]:
                    metin = str(h.get("message") if isinstance(h, dict) else h or "")[:110]
                    if metin and "binary file 'data'" not in metin:     # henüz oluşmamış dosya: olağan
                        yutulan[(no, dugum, metin)] = yutulan.get((no, dugum, metin), 0) + 1
        if len(liste) < 100:
            break
        imlec = f"&lastId={liste[-1]['id']}"
    pathlib.Path("/ca/kapsam.json").write_text(json.dumps({
        "sayi": sayi, "calisan": {k: sorted(v) for k, v in calisan.items()}, "yutulan": [[*k, v] for k, v in yutulan.items()]}))


if __name__ == "__main__":
    komut, secili = sys.argv[1], sys.argv[2:]
    ortam = Ortam()
    sonuc = 0
    ortam.hazir_bekle()
    if komut == "kur":
        kur(ortam)
        sonuc = yukle(ortam)
    else:
        ortam.giris()
        if komut == "yukle":            # açık bırakılan ortamda değişen workflow'ları tazeler
            sonuc = yukle(ortam)
        elif komut == "dene":
            sonuc = kos(ortam, senaryolar.BOLUMLER[secili[0]], secili[1:])
        elif komut == "telegramsiz":
            sonuc = kos(ortam, senaryolar.TELEGRAMSIZ, secili)
        elif komut == "kapsam":
            kapsam(ortam)
    ortam.kaydet()
    raise SystemExit(1 if sonuc else 0)
