#!/usr/bin/env python3
"""Ajan kaydı, iş türü yönlendirmesi ve limit hafızası (yalnızca standart kütüphane).

Ajanlar ve yönlendirme tablosu araclar/ajanlar.json'dadır; burada yalnızca
genel mantık var: komutu şablondan kurmak, çıktıyı yorumlamak, limitteki
ajanı atlayıp zincirde sıradakine geçmek, local-files/ajan-durum.json'u
(n8n'in /ajanlar komutu okur) güncel tutmak.

Ajan türleri:
  cli    — abonelik girişiyle çalışan komut (claude, codex, antigravity = agy, opencode)
  model  — litellm:<takma ad>; model_istemci.chat ile yalnızca metin üretir
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

ARACLAR = Path(__file__).resolve().parent
KOK = ARACLAR.parent
if str(ARACLAR) not in sys.path:
    sys.path.insert(0, str(ARACLAR))

import model_istemci  # noqa: E402
import otopilot as op  # noqa: E402  (ortak yardımcılar: limit saati, kota, kilit)

TURLER = ("ozet", "kucuk-kod", "kod", "plan", "arastirma", "magaza")
VARSAYILAN_TUR = "kod"
GIRIS_GENEL = re.compile(r"please run /login|not logged in|login required|unauthorized|invalid api key", re.I)


# ── yollar (testler AJAN_YEREL ile geçici klasöre yönlendirir) ───────────────

def yerel() -> Path:
    return Path(os.environ.get("AJAN_YEREL") or (KOK / "local-files")).expanduser()


def durum_yolu() -> Path:
    return yerel() / "ajan-durum.json"


def claude_kilidi_yolu() -> Path:
    # Otopilot (araclar/otopilot.py) ile ortak kilit: aynı anda tek Claude oturumu.
    return yerel() / ".claude-oturum.lock"


def ayarlar() -> dict:
    return {**op.env_dosyasi_oku(KOK / ".env"), **os.environ}


def _sayi(e: dict, ad: str, varsayilan: int) -> int:
    try:
        return int(str(e.get(ad) or varsayilan).strip())
    except ValueError:
        return varsayilan


def json_yaz(yol: Path, veri) -> None:
    """Yarım dosya okunmasın diye geçici dosya + yer değiştirme."""
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_name(yol.name + ".tmp")
    gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(gecici, yol)


def json_oku(yol: Path, varsayilan):
    try:
        v = json.loads(yol.read_text(encoding="utf-8"))
        return v if isinstance(v, type(varsayilan)) else varsayilan
    except (OSError, ValueError):
        return varsayilan


# ── kayıt ────────────────────────────────────────────────────────────────────

class Kayit:
    """araclar/ajanlar.json"""

    def __init__(self, yol: Optional[Path] = None):
        self.yol = Path(yol or ARACLAR / "ajanlar.json")
        veri = json.loads(self.yol.read_text(encoding="utf-8"))
        self.ajanlar = veri.get("ajanlar") or {}
        self.yonlendirme = veri.get("yonlendirme") or {}
        self.inceleme = veri.get("inceleme") or {}
        self.varsayilan_tur = veri.get("varsayilan_tur") or VARSAYILAN_TUR

    def tanim(self, ad: str) -> dict:
        if ad.startswith("litellm:"):
            return {**self.ajanlar.get("litellm", {"tip": "model"}), "takma_ad": ad.split(":", 1)[1]}
        if ad not in self.ajanlar:
            raise KeyError(f"ajanlar.json'da '{ad}' adlı ajan yok")
        return self.ajanlar[ad]

    def tur_ayari(self, tur: str) -> dict:
        return self.yonlendirme.get(tur) or self.yonlendirme.get(self.varsayilan_tur) or {}

    def zincir(self, tur: str) -> list:
        return list(self.tur_ayari(tur).get("zincir") or [])

    def tum_adlar(self) -> list:
        adlar = [a for a, t in self.ajanlar.items() if t.get("tip") == "cli"]
        for ayar in self.yonlendirme.values():
            for a in ayar.get("zincir") or []:
                if a not in adlar:
                    adlar.append(a)
        return adlar

    @staticmethod
    def kapali(ad: str) -> bool:
        """.env → AJAN_KAPALI=codex,opencode (ya da litellm / litellm:gemini-hizli)."""
        kapali = {x.strip() for x in str(ayarlar().get("AJAN_KAPALI") or "").split(",") if x.strip()}
        return ad in kapali or ad.split(":", 1)[0] in kapali

    def kurulu(self, ad: str) -> bool:
        if self.kapali(ad):
            return False
        t = self.tanim(ad)
        if t.get("tip") == "model":
            return True
        return bool(shutil.which(t["komut"][0]))


# ── iş türü ──────────────────────────────────────────────────────────────────

def kucult(s: str) -> str:
    return str(s or "").replace("İ", "i").replace("I", "ı").lower()


def tur_kurallari() -> list:
    """local-files/turler.json → [{"tur": "kucuk-kod", "kelimeler": [...]}]"""
    veri = json_oku(yerel() / "turler.json", {})
    return [k for k in (veri.get("kurallar") or []) if isinstance(k, dict)]


def tur_coz(is_: dict) -> str:
    """Maddenin türü. Alan varsa o (geçersizse kod); yoksa anahtar kelime
    kuralları (local-files/turler.json) başlıkta ve kartın ilk satırında aranır;
    tutmazsa kod — emin olunamayan iş güçlü ajana gider."""
    t = is_.get("tur")
    if t not in (None, ""):
        t = kucult(str(t)).strip()
        return t if t in TURLER else VARSAYILAN_TUR
    metin = kucult(str(is_.get("baslik") or "") + "\n" + (str(is_.get("kart") or "").strip().splitlines() or [""])[0])
    for kural in tur_kurallari():
        tur = kucult(kural.get("tur") or "")
        if tur in TURLER and any(kucult(k) and kucult(k) in metin for k in kural.get("kelimeler") or []):
            return tur
    return VARSAYILAN_TUR


# ── limit ve kota hafızası: local-files/ajan-durum.json ─────────────────────

def sifirlanma(metin: str, an: Optional[datetime] = None) -> Optional[datetime]:
    """Limit mesajındaki sıfırlanma anı (Claude biçimleri otopilottan) ya da
    "try again in 2 hours", "retry after 45m" gibi süreler."""
    an = an or op.simdi()
    t = op.sifirlanma_zamani(metin, an)
    if t:
        return t
    m = re.search(r"(?:try again|retry|reset)s?\s+(?:in|after)\s+((?:\d+\s*(?:hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b\s*,?\s*(?:and\s*)?)+)",
                  metin, re.I)
    if not m:
        return None
    sn = 0
    for sayi, birim in re.findall(r"(\d+)\s*([a-z]+)", m.group(1), re.I):
        b = birim.lower()
        sn += int(sayi) * (3600 if b.startswith("h") else 60 if b.startswith("m") else 1)
    return an + timedelta(seconds=sn) if sn else None


class Durum:
    """{ajan: {limit_bitis, son_hata, son_kullanim, kurulu, oturumlar}}"""

    def __init__(self, yol: Optional[Path] = None):
        self.yol = Path(yol or durum_yolu())
        self.veri = json_oku(self.yol, {})

    def kaydet(self) -> None:
        json_yaz(self.yol, self.veri)

    def ajan(self, ad: str) -> dict:
        a = self.veri.get(ad)
        if not isinstance(a, dict):
            a = self.veri[ad] = {"limit_bitis": None, "son_hata": "", "son_kullanim": None}
        return a

    def limitte(self, ad: str, an: Optional[datetime] = None) -> Optional[datetime]:
        """Limit sürüyorsa bitiş anı; süresi dolmuşsa kayıt temizlenir."""
        a = self.ajan(ad)
        t = op.tarih_oku(a.get("limit_bitis")) if a.get("limit_bitis") else None
        if t and t > (an or op.simdi()):
            return t
        if a.get("limit_bitis"):
            a["limit_bitis"] = None
            self.kaydet()
        return None

    def limit_yaz(self, ad: str, bitis: datetime, hata: str) -> None:
        a = self.ajan(ad)
        a["limit_bitis"] = op.iso(bitis)
        a["son_hata"] = op.kisalt(hata, 300)
        self.kaydet()

    def hata_yaz(self, ad: str, hata: str) -> None:
        self.ajan(ad)["son_hata"] = op.kisalt(hata, 300)
        self.kaydet()

    def kullanildi(self, ad: str) -> None:
        self.ajan(ad)["son_kullanim"] = op.iso(op.simdi())
        self.kaydet()

    def oturum_ekle(self, ad: str) -> None:
        a = self.ajan(ad)
        esik = op.simdi() - timedelta(days=2)
        a["oturumlar"] = [x for x in (a.get("oturumlar") or []) if (op.tarih_oku(x) or esik) > esik] + [op.iso(op.simdi())]
        self.kaydet()

    def kota(self, ad: str, an: Optional[datetime] = None):
        """(serbest_mi, ne_zaman). Otopilottaki 5 saatlik pencere / günlük oturum fikri;
        inceleme oturumları da sayılır. Claude için otopilotun oturumları da eklenir."""
        e = ayarlar()
        pencere, gunluk = _sayi(e, "AJAN_PENCERE_MAX", 15), _sayi(e, "AJAN_GUNLUK_MAX", 60)
        oturumlar = list(self.ajan(ad).get("oturumlar") or [])
        if ad == "claude":
            oturumlar += json_oku(yerel() / "otopilot-durum.json", {}).get("oturumlar") or []
        serbest, ne_zaman, _, _ = op.kota_durumu(oturumlar, pencere, gunluk, an)
        return serbest, ne_zaman

    def kurulum_tazele(self, kayit: Kayit) -> None:
        for ad in kayit.tum_adlar():
            try:
                self.ajan(ad)["kurulu"] = kayit.kurulu(ad)
            except KeyError:
                continue
            self.limitte(ad)
        self.kaydet()


# ── tek ajan çalıştırma ─────────────────────────────────────────────────────

def komut_kur(tanim: dict, mod: str, kart: str, max_tur: int = 30, model: str = ""):
    """(argv, stdin_metni). mod: 'plan' | 'yaz'.
    '<mod>_on_ek' (ör. plan_on_ek) karta önden eklenir: kendi plan modu olmayan ajanlar
    (codex'te yalnızca salt okunur kum havuzu var) işi yapmaya çalışmak yerine plan yazsın."""
    on_ek = str(tanim.get(mod + "_on_ek") or "").strip()
    if on_ek:
        kart = on_ek + "\n\n" + kart
    model = model or tanim.get("varsayilan_model") or ""
    yer = {"{max_tur}": str(max_tur), "{model}": model, "{kart}": kart}

    def doldur(liste):
        cikti = []
        for p in liste or []:
            for k, v in yer.items():
                if p == k:
                    p = v
                elif k in p and k != "{kart}":
                    p = p.replace(k, v)
            cikti.append(p)
        return cikti

    yol = shutil.which(tanim["komut"][0]) or tanim["komut"][0]
    argv = [yol] + doldur(tanim["komut"][1:]) + doldur(tanim.get(mod) or [])
    if model and tanim.get("model"):
        argv += doldur(tanim["model"])
    argv += doldur(tanim.get("son") or [])
    if tanim.get("kart", "stdin") == "arg":
        if "{kart}" not in (tanim.get("son") or []) and "{kart}" not in tanim["komut"]:
            argv.append(kart)
        return argv, None
    return argv, kart


def _alan(veri, yol: str):
    for parca in str(yol or "").split("."):
        if not parca:
            continue
        if isinstance(veri, dict):
            veri = veri.get(parca)
        else:
            return None
    return veri


def sonuc_yorumla(ad: str, tanim: dict, kod: int, stdout: str, stderr: str) -> dict:
    """{basarili, ozet, metin, limit, giris, ham, maliyet, tur_sayisi}"""
    limit_re = re.compile(tanim.get("limit") or r"\b429\b|rate.?limit|usage limit", re.I)
    # Giriş sorunu: ajanın kendi kalıbı ya da genel kalıp.
    giris_re = re.compile(f"(?:{tanim['giris']})|(?:{GIRIS_GENEL.pattern})" if tanim.get("giris")
                          else GIRIS_GENEL.pattern, re.I)
    if tanim.get("cikti") == "json":
        try:
            c = json.loads(stdout)
        except ValueError:
            c = None
        if not isinstance(c, dict):
            hata = (stderr or stdout or "").strip()[-1500:]
            return {"basarili": False, "ozet": f"{ad} çıkış kodu {kod}: {hata}", "metin": hata, "ciktisiz": True,
                    "limit": bool(limit_re.search(hata)), "giris": bool(giris_re.search(hata)), "ham": hata,
                    "maliyet": 0.0, "tur_sayisi": 0}
        metin = _alan(c, tanim.get("sonuc_alani") or "result")
        if not metin and tanim.get("yedek_sonuc_alani"):
            metin = _alan(c, tanim["yedek_sonuc_alani"])
        metin = str(metin or "").strip()
        hata_degeri = _alan(c, tanim["hata_alani"]) if tanim.get("hata_alani") else None
        hatali = kod != 0 or bool(hata_degeri)
        if hata_degeri and not isinstance(hata_degeri, bool):
            metin = (metin + "\n" + json.dumps(hata_degeri, ensure_ascii=False) if metin else
                     json.dumps(hata_degeri, ensure_ascii=False)).strip()
        try:
            maliyet = float(_alan(c, tanim.get("maliyet_alani")) or 0) if tanim.get("maliyet_alani") else 0.0
        except (TypeError, ValueError):
            maliyet = 0.0
        try:
            tur_sayisi = int(_alan(c, tanim.get("tur_alani")) or 0) if tanim.get("tur_alani") else 0
        except (TypeError, ValueError):
            tur_sayisi = 0
    else:
        metin = (stdout or "").strip()
        hatali = kod != 0
        if hatali and not metin:
            metin = (stderr or "").strip()[-1500:]
        maliyet, tur_sayisi = 0.0, 0
    ham = metin + " " + (stderr or "")
    return {
        "basarili": not hatali,
        "ozet": (metin[-500:] if hatali and limit_re.search(ham) else metin[-4000:]) or
                (f"{ad} çıkış kodu {kod}" if hatali else ""),
        "metin": metin,
        "limit": hatali and bool(limit_re.search(ham)),
        "giris": hatali and bool(giris_re.search(ham)),
        "ham": ham,
        "maliyet": maliyet,
        "tur_sayisi": tur_sayisi,
    }


def claude_kilidi_al():
    """Kilit boşalana dek bekler; süreç kapanınca kilit kendiliğinden bırakılır."""
    uyarildi = False
    while True:
        kilit = op.kilit_al(claude_kilidi_yolu())
        if kilit:
            return kilit
        if not uyarildi:
            print("  … başka bir Claude oturumu (otopilot) çalışıyor, bitmesi bekleniyor", flush=True)
            uyarildi = True
        time.sleep(15)


def klasor_kilidi_al(klasor: Path):
    """Aynı proje klasöründe iki çalıştırıcı aynı anda çalışmasın."""
    ad = hashlib.sha1(str(Path(klasor).resolve()).encode("utf-8")).hexdigest()[:12]
    uyarildi = False
    while True:
        kilit = op.kilit_al(yerel() / f".ajan-klasor-{ad}.lock")
        if kilit:
            return kilit
        if not uyarildi:
            print(f"  … {klasor} klasöründe başka bir ajan çalışıyor, bitmesi bekleniyor", flush=True)
            uyarildi = True
        time.sleep(5)


def cli_calistir(ad: str, tanim: dict, kart: str, klasor: Path, mod: str, max_tur: int = 30,
                 model: str = "", zaman_asimi_dk: int = 45) -> dict:
    argv, girdi = komut_kur(tanim, mod, kart, max_tur, model)
    kilit = claude_kilidi_al() if tanim.get("kilit") == "claude" else None
    try:
        p = subprocess.run(argv, input=girdi if girdi is not None else "", cwd=str(klasor),
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=zaman_asimi_dk * 60)
    except subprocess.TimeoutExpired:
        return {"basarili": False, "ozet": f"{zaman_asimi_dk} dakikada bitmedi, durduruldu.", "metin": "", "ciktisiz": True,
                "limit": False, "giris": False, "ham": "", "maliyet": 0.0, "tur_sayisi": 0}
    except OSError as e:
        return {"basarili": False, "ozet": f"`{tanim['komut'][0]}` çalıştırılamadı: {e}", "metin": "", "ciktisiz": True,
                "limit": False, "giris": False, "ham": "", "maliyet": 0.0, "tur_sayisi": 0}
    finally:
        if kilit:
            kilit.close()
    return sonuc_yorumla(ad, tanim, p.returncode, p.stdout, p.stderr)


def model_calistir(takma_ad: str, kart: str, sistem: str = "", zaman_asimi_dk: int = 45) -> dict:
    mesajlar = ([{"role": "system", "content": sistem}] if sistem else []) + [{"role": "user", "content": kart}]
    try:
        c = model_istemci.chat(takma_ad, mesajlar, zaman_asimi=zaman_asimi_dk * 60)
    except model_istemci.ModelHatasi as e:
        sonuc = {"basarili": False, "ozet": str(e)[-1500:], "metin": "", "limit": e.limit, "giris": False,
                 "ham": str(e), "maliyet": 0.0, "tur_sayisi": 0}
        if e.limit and e.bekle:
            sonuc["sifirlanma"] = op.simdi() + timedelta(seconds=e.bekle)
        return sonuc
    metin = str(c.get("metin") or "").strip()
    return {"basarili": bool(metin), "ozet": metin[-4000:] or f"{takma_ad} boş cevap verdi.", "metin": metin,
            "limit": False, "giris": False, "ham": "", "maliyet": float(c.get("maliyet") or 0), "tur_sayisi": 0,
            "kaynak": c.get("kaynak")}


# ── zincir: limitteki / kurulu olmayan ajanı atla, sıradakini dene ───────────

def zincirle_calistir(kayit: Kayit, durum: Durum, zincir: list, kart: str, klasor: Optional[Path], mod: str, *,
                      max_tur: int = 30, modeller: Optional[dict] = None, zaman_asimi_dk: int = 45,
                      limit_bekle: int = 1800,
                      sistem: str = "", kota_uygula: bool = True, limit_hafizasi: bool = True, haric=()) -> dict:
    """Zincirdeki ilk kullanılabilir ajanla çalıştırır. Dönüşe 'ajan', 'yedege_gecildi'
    eklenir. Hiçbiri çalışamadıysa: hepsi limitte/kotada → limit=True (madde geri
    sıraya), yoksa basarili=False ve neden. limit_hafizasi=False: kayıtlı limit yok
    sayılır, ajan yine denenir (claude-kuyrugu.py'nin eski davranışı); limit yine yazılır."""
    adaylar = [a for a in zincir if a not in haric]
    atlananlar, limit_var, en_erken, son_limit = [], False, None, ""
    for ad in adaylar:
        try:
            tanim = kayit.tanim(ad)
        except KeyError as e:
            atlananlar.append(str(e))
            continue
        if kayit.kapali(ad):
            atlananlar.append(f"{ad} kapalı (.env → AJAN_KAPALI).")
            continue
        if not kayit.kurulu(ad):
            k = (tanim.get("komut") or [ad])[0]
            atlananlar.append(f"Bu bilgisayarda `{k}` komutu bulunamadı ({tanim.get('ad') or ad} kurulu mu?).")
            continue
        bitis = durum.limitte(ad) if limit_hafizasi else None
        if bitis:
            limit_var, en_erken = True, min(en_erken or bitis, bitis)
            atlananlar.append(f"{ad} limitte ({op.saat(bitis)}'e kadar)")
            continue
        if kota_uygula and tanim.get("kota"):
            serbest, ne_zaman = durum.kota(ad)
            if not serbest:
                limit_var, en_erken = True, min(en_erken or ne_zaman, ne_zaman)
                atlananlar.append(f"{ad} için kendi kotanız doldu ({op.saat(ne_zaman)}'de açılır)")
                continue
        if tanim.get("kota"):
            durum.oturum_ekle(ad)
        if tanim.get("tip") == "model":
            s = model_calistir(tanim["takma_ad"], kart, sistem, zaman_asimi_dk)
        else:
            if klasor is None:
                atlananlar.append(f"{ad} proje klasörü ister")
                continue
            s = cli_calistir(ad, tanim, kart, klasor, mod, max_tur, (modeller or {}).get(ad, ""), zaman_asimi_dk)
        durum.kullanildi(ad)
        if s.get("limit"):
            t = s.get("sifirlanma") or sifirlanma(s.get("ham") or s.get("ozet") or "")
            t = (t + timedelta(minutes=3)) if t and not s.get("sifirlanma") else t
            t = t or op.simdi() + timedelta(seconds=limit_bekle)
            durum.limit_yaz(ad, t, s.get("ozet") or "limit")
            limit_var, en_erken, son_limit = True, min(en_erken or t, t), s.get("ozet") or ""
            atlananlar.append(f"{ad} limite takıldı ({op.saat(t)}'e kadar)")
            if ad != adaylar[-1]:
                print(f"  ⏸ {ad} limitte; zincirde sıradakine geçiliyor", flush=True)
            continue
        if s.get("giris"):
            durum.hata_yaz(ad, s.get("ozet") or "giriş sorunu")
            atlananlar.append(f"{ad} giriş yapılmamış: {op.kisalt(s.get('ozet'), 160)}")
            continue
        if not s["basarili"]:
            durum.hata_yaz(ad, s.get("ozet") or "hata")
        return {**s, "ajan": ad, "yedege_gecildi": bool(adaylar) and ad != adaylar[0], "atlananlar": atlananlar}
    if limit_var:
        return {"basarili": False, "limit": True, "ne_zaman": en_erken, "ajan": "", "yedege_gecildi": False,
                "ozet": (son_limit if len(adaylar) == 1 and son_limit else
                         "Zincirdeki bütün ajanlar limitte: " + "; ".join(atlananlar)), "atlananlar": atlananlar,
                "maliyet": 0.0, "tur_sayisi": 0, "metin": ""}
    return {"basarili": False, "limit": False, "ajan": "", "yedege_gecildi": False,
            "ozet": " ".join(atlananlar) or "Bu tür için tanımlı ajan yok (ajanlar.json → yonlendirme).",
            "atlananlar": atlananlar, "maliyet": 0.0, "tur_sayisi": 0, "metin": ""}
