"""Canlı denemenin sahte dış servisleri (yalnız standart kütüphane).

İnternete kapalı Docker ağında, gerçek alan adlarının yerine geçer: Telegram, Ollama, yerelai,
GitHub, Sentry, Gmail, Google Takvim, hava durumu, TCMB, web sayfaları, SMTP ve IMAP.
Gelen her istek kaydedilir; surucu.py kayda 9000 portundan bakar. Gerçek hiçbir yere istek gitmez.
"""
import base64
import email.message
import email.utils
import email.policy
import hashlib
import hmac
import json
import re
import socketserver
import ssl
import threading
import time
from email import message_from_bytes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

KILIT = threading.RLock()
SOHBET = 4242
KAYIT = []      # {servis, yontem, yol, govde}
MESAJLAR = []   # Telegram getUpdates kuyruğu
GELEN = []      # IMAP kutusundaki ham mailler
GIDEN = []      # SMTP ile gönderilenler
IMAP_BAGLANTILARI = set()
NUMARALAR = set()   # nabızda bir kez kullanılan numaralar
AYAR = {
    "ollama": True, "telegram_kod": 200, "ai_metin": "Bu bir sahte model yanıtıdır.", "ai_json": None,
    "fiyat": "1.299,90 TL", "duyuru": "Birinci duyuru", "servis_kod": 200, "sayfa_kod": 200, "yerelai_kod": 200,
    "haberler": [["h1", "Birinci haber"]], "github": {}, "sentry": [], "sentry_kod": 200, "takvim": [], "gmail": [],
    "hava_kod": 200,
}


def rss():
    ogeler = "".join(
        f"<item><guid>{i}</guid><title>{b}</title><link>https://site.test/haber/{i}</link>"
        f"<description>{b} özeti</description><pubDate>Thu, 31 Dec 2026 08:00:00 GMT</pubDate></item>"
        for i, b in AYAR["haberler"])
    return f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Deneme</title>{ogeler}</channel></rss>'


KUR = ('<?xml version="1.0" encoding="UTF-8"?><Tarih_Date Tarih="31.12.2026">'
       '<Currency CrossOrder="0" Kod="USD" CurrencyCode="USD"><Unit>1</Unit><ForexBuying>47.10</ForexBuying>'
       '<ForexSelling>47.20</ForexSelling></Currency><Currency CrossOrder="9" Kod="EUR" CurrencyCode="EUR"><Unit>1</Unit>'
       '<ForexBuying>51.10</ForexBuying><ForexSelling>51.30</ForexSelling></Currency></Tarih_Date>')


FOTO = b"\xff\xd8\xff\xe0" + b"sahte jpeg " * 40 + b"\xff\xd9"


class Isleyici(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def ver(self, kod, veri, tur=None):
        if isinstance(veri, (dict, list)):
            veri, tur = json.dumps(veri, ensure_ascii=False), tur or "application/json; charset=utf-8"
        govde = veri if isinstance(veri, bytes) else veri.encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", tur or "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(govde)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(govde)

    def do_GET(self):
        ham = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        try:
            govde = json.loads(ham.decode("utf-8")) if ham else {}
        except ValueError:
            govde = ham.decode("utf-8", "replace")
        self.ham = ham
        parca = urlsplit(self.path)
        sorgu = {k: v[-1] for k, v in parse_qs(parca.query).items()}
        ev, kapi = (self.headers.get("Host") or "").split(":")[0], self.server.server_address[1]
        with KILIT:
            if kapi == 9000:
                return self.denetim(parca.path, govde)
            servis = {11434: "ollama", 8790: "yerelai"}.get(kapi, ev)
            KAYIT.append({"servis": servis, "yontem": self.command, "yol": self.path, "govde": govde,
                          "anahtar": self.headers.get("x-komut-anahtari") or self.headers.get("Authorization") or ""})
            isle = {"ollama": self.ollama, "yerelai": self.yerelai, "api.telegram.org": self.telegram,
                    "api.github.com": self.github, "sentry.io": self.sentry, "site.test": self.site,
                    "www.googleapis.com": self.google, "gmail.googleapis.com": self.google,
                    "api.open-meteo.com": self.hava, "www.tcmb.gov.tr": self.kur}.get(servis)
            return isle(parca.path, sorgu, govde) if isle else self.ver(404, {"hata": "bilinmeyen adres " + ev})

    do_POST = do_PUT = do_DELETE = do_HEAD = do_PATCH = do_GET

    # ── denetim (yalnız surucu.py) ──
    def denetim(self, yol, g):
        if yol == "/kayit":
            return self.ver(200, {"kayit": KAYIT, "giden": GIDEN, "imap": len(IMAP_BAGLANTILARI)})
        if yol == "/temizle":
            KAYIT.clear(), GIDEN.clear()
        elif yol == "/ayar":
            AYAR.update(g)
        elif yol == "/mesaj":
            for metin in g["metinler"]:      # metin ya da {"photo": […]} gibi mesaj alanları
                AYAR["mesaj_no"] = kimlik = AYAR.get("mesaj_no", 1000) + 1
                MESAJLAR.append({"update_id": kimlik, "message": {
                    "message_id": kimlik, "date": int(time.time()), **(metin if isinstance(metin, dict) else {"text": metin}),
                    "chat": {"id": g.get("sohbet", SOHBET), "type": "private"},
                    "from": {"id": g.get("sohbet", SOHBET), "is_bot": False, "first_name": "Deneme"}}})
        elif yol == "/posta":
            m = email.message.EmailMessage(policy=email.policy.SMTP)
            m["From"], m["To"], m["Subject"] = g.get("kimden", "Deneme <gonderen@site.test>"), "ben@site.test", g["konu"]
            m["Date"], m["Message-ID"] = email.utils.format_datetime(email.utils.localtime()), f"<{len(GELEN)}@site.test>"
            m.set_content(g["metin"], cte="8bit")
            GELEN.append(m.as_bytes())
            for b in list(IMAP_BAGLANTILARI):
                b.yeni_posta()
        return self.ver(200, {"ok": True})

    # ── servisler ──
    def telegram(self, yol, s, g):
        if yol.endswith("/getUpdates"):
            alt = int(s.get("offset") or 0)
            MESAJLAR[:] = [m for m in MESAJLAR if m["update_id"] >= alt]    # onaylananları Telegram da siler
            return self.ver(200, {"ok": True, "result": MESAJLAR})
        if yol.endswith("/getFile"):
            if s.get("file_id") != "fis-buyuk":
                return self.ver(400, {"ok": False, "description": "Bad Request: invalid file_id"})
            return self.ver(200, {"ok": True, "result": {"file_id": "fis-buyuk", "file_path": "photos/file_1.jpg"}})
        if yol.startswith("/file/"):
            return self.ver(200, FOTO, "image/jpeg") if yol.endswith("/photos/file_1.jpg") else self.ver(404, {"ok": False})
        metin = g.get("text") if isinstance(g, dict) else None
        if AYAR["telegram_kod"] != 200:
            return self.ver(AYAR["telegram_kod"], {"ok": False, "description": "sahte kesinti"})
        # Gerçek API de boş, 4096 karakterden uzun ya da sohbetsiz mesajı reddeder.
        if not str(metin or "").strip() or len(metin) > 4096 or not g.get("chat_id"):
            KAYIT[-1]["reddedildi"] = True
            return self.ver(400, {"ok": False, "description": "Bad Request: message text is empty or too long"})
        return self.ver(200, {"ok": True, "result": {"message_id": 1}})

    def ollama(self, yol, s, g):
        if not AYAR["ollama"]:
            return self.ver(500, {"error": "model yüklenemedi"})
        if g.get("format") and AYAR["ai_json"] is not None:
            metin = json.dumps(AYAR["ai_json"], ensure_ascii=False)
        else:
            metin = AYAR["ai_metin"]
        if yol == "/api/generate":
            return self.ver(200, {"model": g.get("model"), "response": metin, "done": True})
        if yol == "/api/chat":
            return self.ver(200, {"model": g.get("model"), "message": {"role": "assistant", "content": metin}, "done": True})
        return self.ver(404, {"error": "yok"})

    def yerelai(self, yol, s, g):
        if AYAR["yerelai_kod"] != 200:
            return self.ver(AYAR["yerelai_kod"], {"hata": "yetkisiz"})
        if yol == "/v1/olay":       # gerçek yerelai'nin proje_yetki.py denetimiyle aynı kurallar
            b = self.headers
            anahtar = (b.get("Authorization") or "").removeprefix("Bearer ")
            zaman, no = b.get("X-Yerelai-Time") or "", b.get("X-Yerelai-Id") or ""
            imza = hmac.new(anahtar.encode(), f"{zaman}.{no}.".encode() + self.ham, hashlib.sha256).hexdigest()
            gecer = (re.fullmatch(r"yk1\.[0-9a-f]{16}\.[A-Za-z0-9_-]{43}", anahtar) and re.fullmatch(r"\d{1,12}", zaman)
                     and abs(time.time() - int(zaman)) < 300 and re.fullmatch(r"[0-9a-f]{32}", no) and no not in NUMARALAR
                     and imza == b.get("X-Yerelai-Signature"))
            NUMARALAR.add(no)
            KAYIT[-1]["imza"] = {"gecerli": bool(gecer), "zaman": zaman, "no": no, "imza": b.get("X-Yerelai-Signature"), "ham": self.ham.decode()}
            return self.ver(202, {"ok": True, "kabul": 1}) if gecer else self.ver(401, {"ok": False, "hata": "imza"})
        if yol == "/v1/gorev":
            return self.ver(202, {"id": 7, "durum": "bekliyor"})
        return self.ver(200, {"ok": True, "cevap": "yerelai yanıtı", "yanit": "yerelai yanıtı"})

    def github(self, yol, s, g):
        q = unquote(s.get("q", ""))
        for parca, ogeler in AYAR["github"].items():
            if parca in q:
                return self.ver(200, {"total_count": len(ogeler), "incomplete_results": False, "items": ogeler})
        return self.ver(200, {"total_count": 0, "incomplete_results": False, "items": []})

    def sentry(self, yol, s, g):
        return self.ver(AYAR["sentry_kod"], AYAR["sentry"] if AYAR["sentry_kod"] == 200 else {"detail": "hata"})

    def site(self, yol, s, g):
        if yol == "/rss.xml":
            return self.ver(200, rss(), "application/rss+xml; charset=utf-8")
        if yol == "/servis":
            return self.ver(AYAR["servis_kod"], "çalışıyor")
        if AYAR["sayfa_kod"] != 200:
            return self.ver(AYAR["sayfa_kod"], "yok")
        if yol == "/urun":
            return self.ver(200, f'<html><body><h1>Ürün</h1><span class="fiyat">{AYAR["fiyat"]}</span></body></html>')
        if yol == "/duyurular":
            return self.ver(200, f'<html><body><div id="d">{AYAR["duyuru"]}</div></body></html>')
        return self.ver(200, "<html><head><title>Deneme yazısı</title></head><body><article>"
                        + "<p>Bu, özetlenecek uzun bir deneme yazısıdır; içinde Türkçe karakterler (ğüşıöç) de var.</p>" * 12
                        + "</article></body></html>")

    def hava(self, yol, s, g):
        if AYAR["hava_kod"] != 200:
            return self.ver(AYAR["hava_kod"], {"error": True})
        return self.ver(200, {"daily": {"time": ["2026-12-31"], "weather_code": [61], "temperature_2m_max": [9.4],
                                        "temperature_2m_min": [3.1], "precipitation_probability_max": [80]}})

    def kur(self, yol, s, g):
        return self.ver(200, KUR, "application/xml; charset=utf-8")

    def google(self, yol, s, g):
        if "/calendar/" in yol:
            return self.ver(200, {"items": AYAR["takvim"]} if yol.endswith("/events") else {"value": "Europe/Istanbul"})
        if yol.endswith("/messages/send"):
            ham = base64.urlsafe_b64decode(g["raw"] + "=" * (-len(g["raw"]) % 4))
            GIDEN.append(coz(ham, "gmail"))
            return self.ver(200, {"id": "g1", "threadId": "g1", "labelIds": ["SENT"]})
        if yol.endswith("/labels"):
            return self.ver(200, {"labels": [{"id": "INBOX", "name": "INBOX"}]})
        if yol.endswith("/messages"):
            return self.ver(200, {"messages": [{"id": str(i), "threadId": str(i)} for i in range(len(AYAR["gmail"]))],
                                  "resultSizeEstimate": len(AYAR["gmail"])})
        kimden, konu, ozet = AYAR["gmail"][int(yol.rsplit("/", 1)[1])]
        return self.ver(200, {"id": yol[-1], "threadId": yol[-1], "snippet": ozet, "labelIds": ["INBOX"], "payload": {
            "headers": [{"name": "From", "value": kimden}, {"name": "Subject", "value": konu}, {"name": "To", "value": "ben@site.test"}]}})


def coz(ham, yolu):
    m = message_from_bytes(ham, policy=email.policy.default)
    parca = m.get_body(("html", "plain"))
    return {"yolu": yolu, "konu": str(m["Subject"] or ""), "kime": str(m["To"] or ""), "metin": parca.get_content() if parca else ""}


class Smtp(socketserver.StreamRequestHandler):
    def yaz(self, s):
        self.wfile.write((s + "\r\n").encode())

    def handle(self):
        self.yaz("220 sahte ESMTP")
        while satir := self.rfile.readline():
            komut = satir.decode("utf-8", "replace").strip()
            ust = komut.upper()
            if ust.startswith("EHLO"):
                self.yaz("250-sahte\r\n250-8BITMIME\r\n250 AUTH PLAIN LOGIN")
            elif ust.startswith("AUTH LOGIN"):
                for _ in range(2 - (len(komut.split()) - 2)):
                    self.yaz("334 VXNlcm5hbWU6")
                    self.rfile.readline()
                self.yaz("235 tamam")
            elif ust.startswith("AUTH"):
                self.yaz("235 tamam")
            elif ust == "DATA":
                self.yaz("354 gonder")
                ham = b""
                while (s := self.rfile.readline()) not in (b".\r\n", b""):
                    ham += s[1:] if s.startswith(b"..") else s
                with KILIT:
                    GIDEN.append(coz(ham, "smtp"))
                self.yaz("250 alindi")
            elif ust == "QUIT":
                return self.yaz("221 gorusuruz")
            else:
                self.yaz("250 tamam")


class Imap(socketserver.StreamRequestHandler):
    """n8n'in IMAP istemcisine yetecek kadar IMAP4rev1: giriş, seçme, arama, okuma, yeni posta bildirimi."""

    def yaz(self, b):
        with self.yazma:
            self.wfile.write(b if isinstance(b, bytes) else (b + "\r\n").encode())

    def yeni_posta(self):
        try:
            self.yaz(f"* {len(GELEN)} EXISTS")
        except OSError:
            IMAP_BAGLANTILARI.discard(self)

    def handle(self):
        self.yazma, self.gorulen = threading.Lock(), set()
        self.yaz("* OK sahte IMAP4rev1")
        try:
            while satir := self.rfile.readline():
                etiket, _, komut = satir.decode("utf-8", "replace").strip().partition(" ")
                self.komut(etiket, komut)
        except OSError:
            pass
        finally:
            IMAP_BAGLANTILARI.discard(self)

    def komut(self, etiket, komut):
        ust = komut.upper()
        if ust.startswith("CAPABILITY"):
            self.yaz("* CAPABILITY IMAP4rev1")
        elif ust.startswith("LIST"):
            self.yaz('* LIST (\\Noselect) "/" ""')
        elif ust.startswith(("SELECT", "EXAMINE")):
            IMAP_BAGLANTILARI.add(self)
            self.yaz(f"* FLAGS (\\Seen)\r\n* {len(GELEN)} EXISTS\r\n* 0 RECENT\r\n* OK [UIDVALIDITY 1] ok\r\n"
                     f"* OK [UIDNEXT {len(GELEN) + 1}] ok")
        elif ust.startswith("UID SEARCH"):
            alt = re.search(r"UID (\d+):\*", komut[10:])
            uids = [u for u in range(1, len(GELEN) + 1) if u not in self.gorulen and (not alt or u >= int(alt[1]))]
            self.yaz("* SEARCH" + "".join(f" {u}" for u in uids))
        elif ust.startswith("UID FETCH"):
            _, _, kume, istek = komut.split(" ", 3)
            for u in self.uidler(kume):
                self.ver(u, istek)
        elif ust.startswith("UID STORE"):
            self.gorulen.update(self.uidler(komut.split(" ")[2]))
        elif ust.startswith("LOGOUT"):
            self.yaz("* BYE")
        self.yaz(f"{etiket} OK tamam")

    @staticmethod
    def uidler(kume):
        sonuc = []
        for p in kume.split(","):
            a, _, b = p.partition(":")
            sonuc += range(int(a), (len(GELEN) if b == "*" else int(b or a)) + 1)
        return [u for u in sonuc if 1 <= u <= len(GELEN)]

    def ver(self, u, istek):
        ham = GELEN[u - 1]
        bas, _, metin = ham.partition(b"\r\n\r\n")
        parcalar = {"HEADER": bas + b"\r\n\r\n", "TEXT": metin, "1": metin, "": ham}
        yanit = f'* {u} FETCH (UID {u} FLAGS () INTERNALDATE "31-Dec-2026 09:00:00 +0300"'.encode()
        if "BODYSTRUCTURE" in istek.upper():
            yanit += (f' BODYSTRUCTURE ("TEXT" "PLAIN" ("CHARSET" "utf-8") NIL NIL "8BIT" {len(metin)} '
                      f'{metin.count(b"\n")} NIL NIL NIL)').encode()
        for ad in re.findall(r"BODY(?:\.PEEK)?\[([^\]]*)\]", istek):
            veri = parcalar.get(ad.upper(), b"")
            yanit += f" BODY[{ad}] {{{len(veri)}}}\r\n".encode() + veri
        self.yaz(yanit + b")\r\n")


class Sunucu(socketserver.ThreadingTCPServer):
    allow_reuse_address = daemon_threads = True


if __name__ == "__main__":
    ThreadingHTTPServer.daemon_threads = True
    sunucular = [ThreadingHTTPServer(("0.0.0.0", p), Isleyici) for p in (80, 443, 8790, 9000, 11434)]
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain("/ca/sunucu.pem", "/ca/sunucu.key")
    sunucular[1].socket = tls.wrap_socket(sunucular[1].socket, server_side=True)
    sunucular += [Sunucu(("0.0.0.0", 2525), Smtp), Sunucu(("0.0.0.0", 1143), Imap)]
    for s in sunucular:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    print("sahte servisler hazır", flush=True)
    threading.Event().wait()
