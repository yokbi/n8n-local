#!/usr/bin/env python3
"""İş kuyruğundaki (workflow 28) maddeleri TÜRÜNE göre seçilen ajanla, tek tek çalıştırır.

Her madde yeni ve kısa bir oturumda yalnızca kendi kartıyla çalışır. Ajanı iş
türü seçer (araclar/ajanlar.json → yonlendirme):

    ozet       → litellm:yerel-hizli → litellm:gemini-hizli
    kucuk-kod  → opencode (nvidia-kod) → codex → antigravity (test + inceleme)
    kod        → claude → codex → antigravity                (test + inceleme)
    plan       → claude (plan modu) → antigravity
    arastirma  → antigravity → claude (plan modu)
    magaza     → litellm:yerel-hizli → litellm:gemini-hizli  (yalnızca taslak, onay sizde)

Limite takılan ajan local-files/ajan-durum.json'a yazılır ve süre dolana dek
atlanır; zincirin hepsi limitteyse madde geri sıraya girer.

--yaz ile kod maddeleri (kucuk-kod, kod):
  • proje klasörü temiz bir git deposu olmalı (değilse hiçbir dosyaya dokunulmaz),
  • iş oto/is-<id> dalında yapılır, her madde yerel commit olur, PUSH YAPILMAZ,
  • projenin testi (projeler.json → "test") çalışır; kalırsa çıktı aynı ajana bir
    kez geri verilir; yine kalırsa kucuk-kod → kod yükseltilir, o da olmazsa
    madde sizin incelemenize düşer,
  • testler geçince yalnızca değişiklik (diff) başka bir ajana inceletilir
    (onay / duzelt / reddet). Telegram'dan /pr <id> yazınca dal push edilir
    ve taslak PR açılır; merge her zaman sizde.

Yalnızca Python standart kütüphanesi gerekir.

Örnekler:
    python3 araclar/ajan-kuyrugu.py --liste
    python3 araclar/ajan-kuyrugu.py --kok ~/projeler                 # plan modu, dosyaya dokunmaz
    python3 araclar/ajan-kuyrugu.py --kok ~/projeler --yaz           # oto/is-<id> dalında yazar
    python3 araclar/ajan-kuyrugu.py --projeler projeler.json --yaz --surekli

projeler.json:  {"web-app": "/Users/ben/kod/web-app",
                 "api": {"yol": "D:/kod/api", "test": "npm test"}}
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Optional

ARACLAR = Path(__file__).resolve().parent
if str(ARACLAR) not in sys.path:
    sys.path.insert(0, str(ARACLAR))

import ajanlar as aj  # noqa: E402
import otopilot as op  # noqa: E402

KOD_TURLERI = ("kucuk-kod", "kod")


# ── n8n ──────────────────────────────────────────────────────────────────────

class N8nHatasi(Exception):
    def __init__(self, mesaj: str, kod: Optional[int] = None):
        super().__init__(mesaj)
        self.kod = kod


def _post(n8n: str, anahtar: str, govde: dict) -> dict:
    req = urllib.request.Request(
        n8n.rstrip("/") + "/webhook/kuyruk",
        data=json.dumps(govde).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "ajan-kuyrugu/1",
                 **({"x-webhook-anahtari": anahtar} if anahtar else {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        govde_metni = e.read().decode("utf-8", "replace")[:300]
        if e.code == 404:
            raise N8nHatasi("n8n'de /webhook/kuyruk yok: workflow 28 içe aktarılıp Active yapıldı mı?", 404)
        if e.code == 401:
            raise N8nHatasi("Yetkisiz: --anahtar (ya da WEBHOOK_ANAHTARI) .env'deki ile aynı olmalı.", 401)
        raise N8nHatasi(f"n8n HTTP {e.code}: {govde_metni}", e.code)
    except urllib.error.URLError as e:
        raise N8nHatasi(f"n8n'e ulaşılamadı ({n8n}): {e.reason}. n8n çalışıyor mu?")


def istek(n8n: str, anahtar: str, govde: dict) -> dict:
    """POST /webhook/kuyruk; hata olursa açıklamayla çıkar (eski davranış)."""
    try:
        return _post(n8n, anahtar, govde)
    except N8nHatasi as e:
        raise SystemExit(str(e))


# ── proje klasörü ────────────────────────────────────────────────────────────

def proje_bul(proje: str, args):
    """(klasör, test komutu). projeler.json değeri yol ya da {"yol": …, "test": …}."""
    if args.projeler:
        harita = json.loads(Path(args.projeler).expanduser().read_text(encoding="utf-8"))
        if proje in harita:
            v = harita[proje]
            if isinstance(v, dict):
                yol, test = v.get("yol"), (str(v.get("test") or "").strip() or None)
            else:
                yol, test = v, None
            if yol:
                return Path(str(yol)).expanduser(), test
    if proje and args.kok:
        aday = Path(args.kok).expanduser() / proje
        if aday.is_dir():
            return aday, None
    if not proje and args.varsayilan:
        return Path(args.varsayilan).expanduser(), None
    return None, None


# ── git ──────────────────────────────────────────────────────────────────────

def git(args: list, cwd, kontrol: bool = True, zaman: int = 600) -> str:
    return op.calistir(["git", *args], cwd=str(cwd), kontrol=kontrol, zaman=zaman)


def git_kimligi(klasor) -> list:
    """Kullanıcı git kimliği tanımlamadıysa commit yine atılabilsin."""
    ad = git(["config", "user.name"], klasor, kontrol=False).strip()
    eposta = git(["config", "user.email"], klasor, kontrol=False).strip()
    return [] if ad and eposta else ["-c", "user.name=ajan-kuyrugu", "-c", "user.email=ajan-kuyrugu@localhost"]


def commit_et(klasor, mesaj: str) -> bool:
    if not git(["status", "--porcelain"], klasor).strip():
        return False
    git(["add", "-A"], klasor)
    git([*git_kimligi(klasor), "commit", "-q", "-m", mesaj], klasor)
    return True


def geri_al(klasor, sha: str) -> None:
    """Yalnızca oto/is-<id> dalında, madde başındaki temiz hale döner."""
    git(["reset", "-q", "--hard", sha], klasor, kontrol=False)
    git(["clean", "-fdq"], klasor, kontrol=False)


def son_bayt(metin: str, n: int) -> str:
    b = str(metin or "").encode("utf-8")
    return b[-n:].decode("utf-8", "ignore") if len(b) > n else str(metin or "")


def diff_hazirla(stat: str, diff: str, max_bayt: int):
    """(gönderilecek diff, kismi). İstatistik + diff max_bayt'ı aşarsa yalnızca
    sığan ilk dosyalar gönderilir ve "kısmi inceleme" diye işaretlenir."""
    stat_b = len(stat.encode("utf-8"))
    if stat_b + len(diff.encode("utf-8")) <= max_bayt:
        return diff, False
    butce = max(1024, max_bayt - stat_b - 300)
    secilen, kullanilan, atlanan = [], 0, 0
    for parca in re.split(r"(?m)^(?=diff --git )", diff):
        if not parca:
            continue
        pb = len(parca.encode("utf-8"))
        if kullanilan + pb <= butce:
            secilen.append(parca)
            kullanilan += pb
        elif not secilen:
            secilen.append(parca.encode("utf-8")[:butce].decode("utf-8", "ignore") + "\n… (bu dosyanın devamı kesildi)\n")
            kullanilan = butce
        else:
            atlanan += 1
    if atlanan:
        secilen.append(f"\n… ({atlanan} dosyanın değişikliği sığmadığı için gönderilmedi; istatistiğe bakın)\n")
    return "".join(secilen), True


KARARLAR = ("onay", "duzelt", "reddet")


def karar_coz(metin: str) -> Optional[dict]:
    """İnceleyenin cevabındaki katı JSON. Okunamazsa None (onay SAYILMAZ)."""
    metin = str(metin or "")
    coz = json.JSONDecoder()
    for i, ch in enumerate(metin):
        if ch != "{":
            continue
        try:
            v, _ = coz.raw_decode(metin, i)
        except ValueError:
            continue
        if isinstance(v, dict) and "karar" in v:
            karar = aj.kucult(str(v.get("karar") or "")).strip()
            if karar not in KARARLAR:
                return None
            notlar = v.get("notlar")
            notlar = [str(x) for x in notlar] if isinstance(notlar, list) else ([str(notlar)] if notlar else [])
            return {"karar": karar, "ozet": op.kisalt(v.get("ozet") or "", 1000), "notlar": notlar[:30]}
    return None


# ── çalıştırıcı ──────────────────────────────────────────────────────────────

class Toplam:
    def __init__(self):
        self.maliyet, self.tur_sayisi = 0.0, 0

    def ekle(self, s: dict) -> dict:
        self.maliyet += float(s.get("maliyet") or 0)
        self.tur_sayisi += int(s.get("tur_sayisi") or 0)
        return s


class Calistirici:
    def __init__(self, args):
        self.args = args
        self.kayit = aj.Kayit()
        self.durum = aj.Durum()
        self.isler_yolu = aj.yerel() / "ajan-isler.json"
        self.isler = aj.json_oku(self.isler_yolu, {})
        # eski mod (claude-kuyrugu.py): yalnızca Claude; git/test/inceleme ancak --inceleme ile
        self.boru_hatti = not args.eski or args.inceleme
        self.komutlar_acik = not args.eski
        self.limit_bekleme = float(args.limit_bekle)
        self.durum.kurulum_tazele(self.kayit)

    # ── yardımcılar ──
    def isleri_kaydet(self) -> None:
        aj.json_yaz(self.isler_yolu, self.isler)

    def calistir(self, zincir, kart, klasor, mod, *, max_tur=None, sistem="", haric=()) -> dict:
        a = self.args
        return aj.zincirle_calistir(
            self.kayit, self.durum, zincir, kart, klasor, mod,
            max_tur=max_tur or a.max_tur, modeller={"claude": a.model} if a.model else {},
            zaman_asimi_dk=a.zaman_asimi, limit_bekle=a.limit_bekle, sistem=sistem,
            kota_uygula=not a.eski, limit_hafizasi=not a.eski, haric=haric)

    def n8n(self, govde: dict) -> dict:
        return istek(self.args.n8n, self.args.anahtar, govde)

    def bekle(self, saniye: float) -> None:
        """Beklerken /pr komutlarına da bakılır."""
        bitis = time.time() + saniye
        while True:
            kalan = bitis - time.time()
            if kalan <= 0:
                return
            time.sleep(min(30.0, kalan))
            self.komutlari_isle()

    # ── ana döngü ──
    def calis(self) -> int:
        a = self.args
        if a.yaz:
            if a.eski and not a.inceleme:
                print("⚠️  --yaz: Claude proje klasörlerindeki dosyaları değiştirebilir. Değişiklikleri git ile gözden geçirin.")
            else:
                print("⚠️  --yaz: kod maddeleri oto/is-<id> dalında yazılır ve yerel commit edilir; push yapılmaz "
                      "(PR için Telegram'dan /pr <id>).")
        islenen = 0
        while True:
            self.komutlari_isle()
            is_ = self.n8n({"islem": "al", "proje": a.proje}).get("is")
            if not is_:
                if not a.surekli:
                    print(f"Kuyruk boş. İşlenen: {islenen}")
                    return 0
                self.bekle(a.surekli)
                continue
            tur = aj.tur_coz(is_)
            print(f"▶ #{is_['id']} [{is_.get('proje') or '-'}]" + ("" if a.eski else f" ({tur})") +
                  f" {is_.get('baslik', '')}", flush=True)
            try:
                sonuc = self.madde_isle(is_)
            except op.Hata as e:
                sonuc = {"basarili": False, "ozet": f"Beklenmeyen hata: {e}", "tur": tur, "ajan": "",
                         "yedege_gecildi": False, "kullanici_incelemesi": False}
            self.n8n({"islem": "sonuc", "id": is_["id"], "madde": is_.get("madde", 0), **sonuc})
            if sonuc.get("limit"):
                print("  ⏸ Kullanım limiti doldu; madde geri sıraya kondu.")
                if not a.surekli:
                    print(f"Daha sonra yeniden çalıştırın (işlenen: {islenen}). --surekli ile kendisi bekler.")
                    return 0
                self.bekle(self.limit_bekleme)
                continue
            son_satir = (str(sonuc.get("ozet") or "").strip().splitlines() or [""])[-1]
            isaret = "  👀 " if sonuc.get("kullanici_incelemesi") else ("  ✓ " if sonuc["basarili"] else "  ✗ ")
            ajan = "" if a.eski or not sonuc.get("ajan") else \
                f"[{sonuc['ajan']}{' · yedek' if sonuc.get('yedege_gecildi') else ''}] "
            print(isaret + ajan + son_satir[:200], flush=True)
            islenen += 1

    # ── bir madde ──
    def madde_isle(self, is_: dict) -> dict:
        a = self.args
        tur = aj.tur_coz(is_)
        ayar = self.kayit.tur_ayari(tur)
        zincir = [a.ajan] if a.ajan else self.kayit.zincir(tur)
        taban = {"tur": tur, "ajan": "", "yedege_gecildi": False, "kullanici_incelemesi": False}
        klasor_gerek = any(not z.startswith("litellm:") for z in zincir)
        klasor, test = proje_bul(is_.get("proje") or "", a)
        if klasor_gerek and (not klasor or not klasor.is_dir()):
            return {**taban, "basarili": False, "ozet": f"Proje klasörü bulunamadı: '{is_.get('proje')}'. "
                                                        "Çalıştırıcıya --kok, --projeler ya da --varsayilan verin."}
        yazar = a.yaz if a.eski else (a.yaz and bool(ayar.get("yazar")))
        kilit = aj.klasor_kilidi_al(klasor) if klasor_gerek else None
        try:
            if yazar and self.boru_hatti:
                return {**taban, **self.yazma_akisi(is_, tur, ayar, zincir, klasor, test)}
            hedef = klasor if klasor_gerek else None
            s = self.calistir(zincir, kart_hazirla(is_, hedef), hedef,
                              "yaz" if yazar else "plan", sistem=ayar.get("sistem") or "")
        finally:
            if kilit:
                kilit.close()
        cikti = {**taban, **self.disari(s)}
        if s.get("limit"):
            return cikti
        plan_notu = (not a.yaz) if a.eski else (bool(ayar.get("yazar")) and not a.yaz)
        if plan_notu and s.get("ajan") and not s.get("ciktisiz"):
            cikti["ozet"] = "(plan modu — dosyalara dokunulmadı)\n" + cikti["ozet"]
        if ayar.get("taslak") and s.get("basarili"):
            cikti["ozet"] = "📝 TASLAK — otomatik hiçbir işlem yapılmadı; onayınızı bekliyor.\n\n" + cikti["ozet"]
            cikti["kullanici_incelemesi"] = True
        return cikti

    def disari(self, s: dict, toplam: Optional[Toplam] = None) -> dict:
        """Ajan sonucunu n8n'e gidecek alanlara çevirir."""
        if s.get("limit"):
            ne_zaman = s.get("ne_zaman")
            if isinstance(ne_zaman, datetime):
                self.limit_bekleme = max(60.0, (ne_zaman - op.simdi()).total_seconds())
            else:
                self.limit_bekleme = float(self.args.limit_bekle)
            return {"basarili": False, "limit": True, "ozet": str(s.get("ozet") or "")[-500:],
                    "ajan": s.get("ajan") or "", "yedege_gecildi": bool(s.get("yedege_gecildi"))}
        maliyet = toplam.maliyet if toplam else float(s.get("maliyet") or 0)
        tur_sayisi = toplam.tur_sayisi if toplam else int(s.get("tur_sayisi") or 0)
        return {"basarili": bool(s.get("basarili")), "ozet": str(s.get("ozet") or "")[-4000:],
                "maliyet": round(maliyet, 4), "tur_sayisi": tur_sayisi,
                "ajan": s.get("ajan") or "", "yedege_gecildi": bool(s.get("yedege_gecildi"))}

    # ── yazma modu: git dalı → ajan → test → inceleme ──
    def yazma_akisi(self, is_, tur, ayar, zincir, klasor: Path, test) -> dict:
        id_ = str(is_["id"])
        dal = f"oto/is-{id_}"
        hata = lambda m: {"basarili": False, "ozet": m}  # noqa: E731
        if git(["rev-parse", "--is-inside-work-tree"], klasor, kontrol=False).strip() != "true":
            return hata(f"{klasor} bir git deposu değil. --yaz ile ajanlar yalnızca git ile izlenen klasörde "
                        "çalışır (değişiklik ayrı dalda tutulur, geri alınabilir). Hiçbir dosyaya dokunulmadı.")
        if not git(["rev-parse", "--verify", "-q", "HEAD"], klasor, kontrol=False).strip():
            return hata(f"{klasor} deposunda henüz hiç commit yok; önce bir ilk commit atın. Hiçbir dosyaya dokunulmadı.")
        kirli = git(["status", "--porcelain"], klasor).strip()
        if kirli:
            satirlar = kirli.splitlines()
            return hata(f"{klasor} çalışma alanı temiz değil (commit edilmemiş değişiklik var):\n" +
                        "\n".join(satirlar[:8]) + (f"\n… (+{len(satirlar) - 8})" if len(satirlar) > 8 else "") +
                        f"\nDeğişiklikleri commit edin ya da saklayın (git stash), sonra /isdevam {id_}. "
                        "Hiçbir dosyaya dokunulmadı.")
        dal_adi = git(["symbolic-ref", "-q", "--short", "HEAD"], klasor, kontrol=False).strip()
        geri = dal_adi or git(["rev-parse", "HEAD"], klasor).strip()
        kayit = self.isler.get(id_)
        if kayit and Path(kayit.get("klasor") or "") != klasor:
            kayit = None
        if git(["rev-parse", "--verify", "-q", "refs/heads/" + dal], klasor, kontrol=False).strip():
            if geri != dal:
                git(["checkout", "-q", dal], klasor)
            taban = (kayit or {}).get("taban") or (
                git(["merge-base", geri, dal], klasor).strip() if geri != dal else git(["rev-parse", "HEAD"], klasor).strip())
        else:
            taban = git(["rev-parse", "HEAD"], klasor).strip()
            git(["checkout", "-q", "-b", dal], klasor)
            if kayit:  # dal silinmiş: yeni taban
                kayit["taban"] = taban
        if not kayit:
            kayit = {"klasor": str(klasor), "dal": dal, "taban": taban, "proje": is_.get("proje") or "",
                     "geri": dal_adi if dal_adi and dal_adi != dal else "",
                     "baslik": str(is_.get("baslik") or "").split(" · ")[0], "maddeler": {}}
            self.isler[id_] = kayit
            self.isleri_kaydet()
        bas = git(["rev-parse", "HEAD"], klasor).strip()
        try:
            sonuc = self._yaz_test_incele(is_, tur, ayar, zincir, klasor, test, kayit, bas)
        except op.Hata as e:
            geri_al(klasor, bas)
            sonuc = hata(f"git hatası, madde geri alındı: {e}")
        finally:
            if geri != dal:
                git(["checkout", "-q", geri], klasor, kontrol=False)
        sonuc["dal"] = dal
        if not sonuc.get("limit"):
            kayit.setdefault("maddeler", {})[str(is_.get("madde", 0))] = {
                "baslik": op.kisalt(is_.get("baslik"), 160), "ajan": sonuc.get("ajan") or "",
                "ozet": op.kisalt(sonuc.get("ozet"), 800), "basarili": bool(sonuc.get("basarili")),
                "inceleme": sonuc.get("inceleme"), "test": sonuc.get("test")}
            self.isleri_kaydet()
        return sonuc

    def _yaz_test_incele(self, is_, tur, ayar, zincir, klasor, test, kayit, bas) -> dict:
        a = self.args
        kart = kart_hazirla(is_, klasor)
        mesaj = f"İş #{is_['id']} madde {is_.get('madde', 0)}: {op.kisalt(is_.get('baslik'), 60)}"
        toplam = Toplam()
        s = toplam.ekle(self.calistir(zincir, kart, klasor, "yaz"))
        if s.get("limit") or not s.get("basarili"):
            geri_al(klasor, bas)
            return {**self.disari(s, toplam), **({} if s.get("limit") else {"tur": tur})}
        yazan, yazanlar = s["ajan"], [s["ajan"]]
        cikti = {"ajan": yazan, "yedege_gecildi": bool(s.get("yedege_gecildi")), "tur": tur}
        commit_et(klasor, f"{mesaj} ({yazan})")
        ozet, ekler = s.get("ozet") or "", []

        def bitir(basarili, kullanici=False, **ek):
            metin = ozet + ("\n\n" + "\n".join(ekler) if ekler else "")
            return {**cikti, "basarili": basarili, "ozet": metin[-4000:], "maliyet": round(toplam.maliyet, 4),
                    "tur_sayisi": toplam.tur_sayisi, "kullanici_incelemesi": kullanici, **ek}

        if int(git(["rev-list", "--count", f"{bas}..HEAD"], klasor).strip() or 0) == 0:
            ekler.append("(Hiçbir dosya değişmedi; test ve inceleme gerekmedi.)")
            return bitir(True, test={"durum": "yok", "ozet": "değişiklik yok"})

        # 1) testler
        t = self.test_et(test, klasor)
        if t["durum"] == "kaldi":
            print("  ✗ testler kaldı; çıktı aynı ajana bir kez geri veriliyor", flush=True)
            s2 = toplam.ekle(self.calistir([yazan], kart + test_notu(test, t), klasor, "yaz"))
            commit_et(klasor, f"{mesaj} (test düzeltmesi, {yazan})")
            t = self.test_et(test, klasor) if s2.get("basarili") else t
            if t["durum"] == "kaldi" and ayar.get("yukselt") and not a.ajan:
                yeni = ayar["yukselt"]
                print(f"  ⬆️ testler iki kez kaldı: {tur} → {yeni}", flush=True)
                ekler.append(f"⬆️ Testler iki kez kaldı; {tur} → {yeni} yükseltildi.")
                cikti["tur"] = yeni
                s3 = toplam.ekle(self.calistir(self.kayit.zincir(yeni), kart + yukseltme_notu(yazan, test, t),
                                               klasor, "yaz", haric=()))
                if s3.get("basarili"):
                    yazan = s3["ajan"]
                    yazanlar.append(yazan)
                    cikti["ajan"] = yazan
                    ozet = s3.get("ozet") or ozet
                    commit_et(klasor, f"{mesaj} (yükseltme, {yazan})")
                    t = self.test_et(test, klasor)
                else:
                    ekler.append(f"Yükseltilen ajan çalışamadı: {op.kisalt(s3.get('ozet'), 300)}")
            if t["durum"] == "kaldi":
                ekler.append(f"⚠️ Testler kaldı ({t['ozet']}); değişiklik {kayit['dal']} dalında, kararınızı bekliyor.")
                return bitir(False, True, test=test_alani(t))

        # 2) inceleme (yalnızca diff)
        r = self.incele(is_, klasor, kayit["taban"], yazanlar, toplam)
        if r["karar"] == "duzelt":
            print("  ✎ inceleme düzeltme istedi; notlar yazan ajana bir kez veriliyor", flush=True)
            s4 = toplam.ekle(self.calistir([yazan], kart + duzelt_notu(r), klasor, "yaz"))
            commit_et(klasor, f"{mesaj} (inceleme düzeltmesi, {yazan})")
            if not s4.get("basarili"):
                ekler.append(f"Düzeltme turu çalışamadı: {op.kisalt(s4.get('ozet'), 300)}")
            else:
                t = self.test_et(test, klasor)
                if t["durum"] == "kaldi":
                    ekler.append(f"⚠️ İnceleme düzeltmesinden sonra testler kaldı ({t['ozet']}); kararınızı bekliyor.")
                    return bitir(False, True, test=test_alani(t), inceleme=r)
                r2 = self.incele(is_, klasor, kayit["taban"], yazanlar, toplam)
                if r2["karar"] == "onay":
                    ekler.append("İnceleme bir düzeltme turundan sonra onayladı.")
                    return bitir(True, test=test_alani(t), inceleme=r2)
                r = r2
            ekler.append(f"⚠️ İnceleme hâlâ onaylamadı ({r['karar']}); otomatik düzeltme hakkı bitti, kararınızı bekliyor.")
            return bitir(False, True, test=test_alani(t), inceleme=r)
        if r["karar"] == "onay":
            return bitir(True, test=test_alani(t), inceleme=r)
        neden = {"reddet": "İnceleme reddetti; dal korundu, kararınızı bekliyor.",
                 "yok": "İnceleyecek ajan bulunamadı; inceleme atlanmadı, kararınızı bekliyor.",
                 }.get(r["karar"], "İnceleme çıktısı okunamadı (onay sayılmadı); kararınızı bekliyor.")
        ekler.append("⚠️ " + neden)
        return bitir(False, True, test=test_alani(t), inceleme=r)

    def test_et(self, komut: Optional[str], klasor: Path) -> dict:
        if not komut:
            return {"durum": "yok", "ozet": "Test komutu tanımlı değil (projeler.json → \"test\").", "cikti": ""}
        print(f"  🧪 {komut}", flush=True)
        try:
            p = subprocess.run(komut, shell=True, cwd=str(klasor), capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=self.args.test_zaman_asimi * 60)
        except subprocess.TimeoutExpired as e:
            cikti = "".join(x.decode("utf-8", "replace") if isinstance(x, bytes) else (x or "")
                            for x in (e.stdout, e.stderr))
            return {"durum": "kaldi", "ozet": f"`{komut}` {self.args.test_zaman_asimi} dakikada bitmedi",
                    "cikti": son_bayt(cikti, 2048)}
        cikti = (p.stdout or "") + (p.stderr or "")
        satir = next((x.strip() for x in reversed(cikti.splitlines()) if x.strip()), "")
        if p.returncode == 0:
            return {"durum": "gecti", "ozet": f"`{komut}` geçti" + (f": {op.kisalt(satir, 160)}" if satir else ""),
                    "cikti": son_bayt(cikti, 2048)}
        return {"durum": "kaldi", "ozet": f"`{komut}` kaldı (çıkış kodu {p.returncode})" +
                (f": {op.kisalt(satir, 160)}" if satir else ""), "cikti": son_bayt(cikti, 2048)}

    def incele(self, is_, klasor, taban, yazanlar, toplam: Toplam) -> dict:
        ayar = self.kayit.inceleme
        stat = git(["diff", "--stat", f"{taban}..HEAD"], klasor).rstrip()
        diff = git(["diff", f"{taban}..HEAD"], klasor)
        govde, kismi = diff_hazirla(stat, diff, int(ayar.get("max_bayt") or 40960))
        kabul = is_.get("kabul")
        if isinstance(kabul, list):
            kabul = "\n".join(f"- {k}" for k in kabul if str(k).strip())
        kabul = str(kabul or "").strip() or "(Ayrıca verilmedi; kartta varsa oradadır.)"
        sablon = (ARACLAR / "inceleme-istemi.md").read_text(encoding="utf-8")
        istem = sablon
        for k, v in (("{{KISMI}}", ("\nNOT: Değişiklik büyük olduğu için yalnızca ilk dosyalar gönderildi (kısmi "
                                    "inceleme). Görmediğin dosyalar hakkında karar verme; ozet'te bunu belirt.\n")
                      if kismi else ""),
                     ("{{KART}}", is_["kart"]), ("{{KABUL}}", kabul), ("{{STAT}}", stat), ("{{DIFF}}", govde)):
            istem = istem.replace(k, v)
        zincir = list(ayar.get("zincir") or ["claude", "codex", "antigravity"])
        print(f"  🔎 inceleme ({', '.join(z for z in zincir if z not in yazanlar)})" + (" · kısmi" if kismi else ""),
              flush=True)
        s = toplam.ekle(self.calistir(zincir, istem, klasor, "plan", max_tur=int(ayar.get("max_tur") or 8),
                                      haric=tuple(yazanlar)))
        if not s.get("ajan"):
            return {"karar": "yok", "ozet": "İnceleyecek ajan yok: " + op.kisalt(s.get("ozet"), 400),
                    "notlar": [], "inceleyen": "", "kismi": kismi}
        k = karar_coz(s.get("metin") or s.get("ozet")) if s.get("basarili") else None
        if not k:
            return {"karar": "okunamadi", "ozet": f"İnceleme çıktısı okunamadı ({s['ajan']}): " +
                    op.kisalt(s.get("ozet"), 300), "notlar": [], "inceleyen": s["ajan"], "kismi": kismi}
        return {**k, "inceleyen": s["ajan"], "kismi": kismi}

    # ── n8n komutları: /pr ──
    def komutlari_isle(self) -> None:
        if not self.komutlar_acik:
            return
        try:
            cevap = _post(self.args.n8n, self.args.anahtar, {"islem": "komutlar"})
        except N8nHatasi as e:
            if e.kod in (400, 404):
                print("ℹ️  n8n 'komutlar' işlemini tanımıyor (workflow 28 eski olabilir); /pr bu çalıştırmada kapalı.")
                self.komutlar_acik = False
            return
        for k in cevap.get("komutlar") or []:
            if not isinstance(k, dict) or k.get("tip") != "pr":
                continue  # "incele" kararları n8n'in kendi durumunda; burada iş yok
            sonuc = self.pr_ac(k.get("id"))
            try:
                _post(self.args.n8n, self.args.anahtar, {"islem": "pr_sonuc", "id": k.get("id"), **sonuc})
            except N8nHatasi as e:
                print(f"  ⚠️ PR sonucu n8n'e bildirilemedi: {e}")

    def pr_ac(self, id_) -> dict:
        k = self.isler.get(str(id_))
        if not k:
            return {"hata": f"İş #{id_} için bu bilgisayarda dal kaydı yok (iş bu çalıştırıcıda --yaz ile yapılmamış)."}
        klasor, dal = Path(k["klasor"]), k["dal"]
        print(f"🔀 #{id_}: {dal} push ediliyor, taslak PR açılıyor", flush=True)
        try:
            git(["push", "-u", "origin", dal], klasor, zaman=300)
        except op.Hata as e:
            return {"hata": f"git push başarısız: {op.kisalt(e, 500)}"}
        komut = ["gh", "pr", "create", "--draft", "--head", dal,
                 "--title", f"İş #{id_}: {k.get('baslik') or dal}", "--body", pr_govdesi(id_, k)]
        if k.get("geri"):
            komut += ["--base", k["geri"]]
        try:
            cikti = op.calistir(komut, cwd=str(klasor), zaman=120)
        except op.Hata as e:
            return {"hata": f"gh pr create başarısız: {op.kisalt(e, 500)}"}
        url = (cikti.strip().splitlines() or [""])[-1].strip()
        k["pr"] = url
        self.isleri_kaydet()
        print(f"  ✓ taslak PR: {url}")
        return {"url": url}


def kart_hazirla(is_: dict, klasor) -> str:
    """Maddenin kartı; hedef depoda PROGRESS.md varsa başına onu tek giriş noktası olarak okutan not eklenir."""
    kart = str(is_.get("kart") or "")
    notu = op.progress_notu(klasor)
    return f"{notu}\n\n{kart}" if notu else kart


def test_alani(t: dict) -> dict:
    return {"durum": t["durum"], "ozet": t["ozet"]}


def test_notu(komut, t: dict) -> str:
    return ("\n\n## Testler kaldı (otomatik geri bildirim)\n"
            f"Komut: `{komut}`\nÇıktının son kısmı:\n```\n{t['cikti']}\n```\n"
            "Testleri geçirecek şekilde düzelt. Testi atlama, silme ya da devre dışı bırakma. "
            "Bitince en fazla 3 satır özet yaz.")


def yukseltme_notu(onceki: str, komut, t: dict) -> str:
    return ("\n\n## Yükseltildi: önceki deneme başarısız\n"
            f"Bu maddeyi önce {onceki} denedi; değişiklikleri bu dalda duruyor ama testler iki kez kaldı. "
            "Mevcut değişiklikleri incele, gerekirse geri al ya da düzelt.\n"
            f"Komut: `{komut}`\nSon test çıktısı:\n```\n{t['cikti']}\n```")


def duzelt_notu(r: dict) -> str:
    notlar = "\n".join(f"- {n}" for n in r.get("notlar") or []) or "- (not yok)"
    return ("\n\n## İnceleme düzeltme istedi\n"
            f"İnceleyen ({r.get('inceleyen')}): {r.get('ozet')}\n{notlar}\n"
            "Yalnızca bu notları düzelt; kapsamı genişletme. Bitince en fazla 3 satır özet yaz.")


def pr_govdesi(id_, k: dict) -> str:
    satirlar = [f"Bu taslak PR, n8n iş kuyruğundaki **İş #{id_}** için ajan çalıştırıcısı "
                "(`araclar/ajan-kuyrugu.py`) tarafından açıldı. Merge kararı sizde.", "", "## Maddeler"]
    for no, m in sorted((k.get("maddeler") or {}).items(), key=lambda x: int(x[0]) if str(x[0]).isdigit() else 0):
        satirlar += ["", f"### Madde {no} — {m.get('ajan') or '?'}" + ("" if m.get("basarili") else " (incelemenizi bekliyor)"),
                     m.get("ozet") or ""]
        t = m.get("test") or {}
        if t:
            satirlar.append(f"- Test: {t.get('durum')} — {t.get('ozet')}")
        r = m.get("inceleme") or {}
        if r:
            satirlar.append(f"- İnceleme ({r.get('inceleyen') or '-'}): **{r.get('karar')}**"
                            + (" (kısmi)" if r.get("kismi") else "") + f" — {r.get('ozet')}")
            satirlar += [f"  - {n}" for n in (r.get("notlar") or [])[:10]]
    return "\n".join(satirlar)[:60000]


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    eski = "--eski" in argv
    ap = argparse.ArgumentParser(
        description="n8n iş kuyruğundaki kartları Claude Code ile çalıştırır" if eski else
        "n8n iş kuyruğundaki maddeleri türüne göre seçilen ajanla çalıştırır")
    ap.add_argument("--n8n", default=os.environ.get("N8N_ADRESI", "http://localhost:5678"))
    ap.add_argument("--anahtar", default=os.environ.get("WEBHOOK_ANAHTARI", ""),
                    help="n8n .env içindeki WEBHOOK_ANAHTARI (boşsa ortam değişkeni)")
    ap.add_argument("--kok", help="Projelerin bulunduğu klasör: <kok>/<proje adı>")
    ap.add_argument("--projeler", help="Proje adı → klasör eşlemesi (JSON dosyası; değer yol ya da {\"yol\", \"test\"})")
    ap.add_argument("--varsayilan", help="Projesi belirtilmemiş işler için klasör")
    ap.add_argument("--proje", default="", help="Yalnızca bu projenin işlerini al")
    ap.add_argument("--yaz", action="store_true",
                    help="Ajanlar dosyaları değiştirebilsin. Yoksa plan modu: yalnızca okur ve plan yazar")
    ap.add_argument("--max-tur", type=int, default=30, help="Bir işte en fazla kaç tur (varsayılan 30)")
    ap.add_argument("--model", default="", help="Claude modeli, ör. sonnet (boşsa Claude Code varsayılanı)")
    ap.add_argument("--zaman-asimi", type=int, default=45, help="Bir iş için dakika sınırı (varsayılan 45)")
    ap.add_argument("--surekli", type=int, nargs="?", const=300, default=0, metavar="SANIYE",
                    help="Kuyruk boşalınca çıkma; SANIYE'de bir (varsayılan 300) tekrar bak")
    ap.add_argument("--limit-bekle", type=int, default=1800, metavar="SANIYE",
                    help="Kullanım limiti dolunca, sıfırlanma saati okunamazsa kaç saniye beklensin (varsayılan 1800)")
    ap.add_argument("--liste", action="store_true", help="Yalnızca kuyruğu göster")
    ap.add_argument("--ajan", default="", help="Türü yok say, her maddeyi bu ajana ver (ör. claude, codex)")
    ap.add_argument("--test-zaman-asimi", type=int, default=15, metavar="DK",
                    help="Proje testleri için dakika sınırı (varsayılan 15)")
    ap.add_argument("--inceleme", action="store_true",
                    help="claude-kuyrugu.py ile: --yaz'da git dalı, test ve inceleme de yapılsın")
    ap.add_argument("--eski", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.eski:
        args.ajan = "claude"

    if args.liste:
        for x in istek(args.n8n, args.anahtar, {"islem": "liste"}).get("isler", []):
            ek = "" if args.eski else f" {x.get('tur') or '':<9}"
            print(f"#{x['id']:<4} {x['durum']:<10} {x.get('ilerleme') or '':<5}{ek} {x.get('proje') or '-':<14} "
                  f"{x.get('baslik', '')}")
        return 0
    return Calistirici(args).calis()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
