#!/usr/bin/env python3
"""Otopilot — Telegram'dan bir GitHub deposu seçersiniz; o deponun açık
issue'larını Claude Code sırayla yapar, PR açar, CI yeşilse merge eder ve
sıradaki issue'ya geçer. Siz yalnızca depoyu seçersiniz.

Telegram:
    /oto              → depo düğmeleri (birine dokunun, başlasın)
    /oto web-app      → o depoda doğrudan başlat
    /otodurum         → ne yapıyor, kota, son işler
    /otodur           → durdur (çalışan oturum kesilir)
    /otoekle Başlık   → seçili depoya yeni issue (2. satırdan itibaren açıklama)

Mesajları n8n'deki Telegram botu (workflow 05) alır ve
local-files/otopilot-komutlar.json dosyasına yazar. Bu betik o dosyayı izler,
durumunu local-files/otopilot-durum.json'a yazar ve Telegram'a kendisi cevap
verir. Yalnızca Python standart kütüphanesi gerekir; bilgisayarda `git`,
`gh` (gh auth login) ve `claude` (giriş yapılmış) kurulu olmalı.

    python3 araclar/otopilot.py --kur        # kontrol + açılışta kendiliğinden başlayan servis
    python3 araclar/otopilot.py --kontrol    # yalnızca eksikleri listele
    python3 araclar/otopilot.py              # elle çalıştır (Ctrl+C ile durur)
    python3 araclar/otopilot.py --depo ben/web-app   # Telegram'sız: bu depoda başla
    python3 araclar/otopilot.py --kaldir     # servisi kaldır

Hangi issue'lar? Depoda `oto` etiketli açık issue varsa yalnızca onlar,
yoksa yalnızca SİZİN açtığınız açık issue'lar; en eskiden başlayarak.
(Herkese açık depoda yabancının yazdığı issue Claude'a bilgisayarınızda komut
çalıştırtabilir; `oto` etiketini ise yalnızca yazma yetkisi olanlar koyabilir.) Yapılamayan issue'ya
`oto-basarisiz` etiketi ve nedenini anlatan bir yorum eklenir, atlanır
(etiketi kaldırırsanız tekrar denenir).

Claude kullanım limiti (oturum limiti) koruması:
  • aynı anda tek Claude oturumu (workflow 28'in çalıştırıcısıyla ortak kilit),
  • her issue ayrı ve kısa bir oturum (tur ve süre sınırlı, bağlam birikmez),
  • oturumların sabit yükü küçük: MCP yüklenmez, yalnızca gereken araçlar;
    istenirse (OTO_OZET=1) depo bir kez özetlenir (CLAUDE.local.md),
  • 5 saatlik pencerede ve günde en fazla N oturum (OTO_PENCERE_MAX, OTO_GUNLUK_MAX),
  • limit dolarsa sıfırlanma saatine kadar bekler, aynı issue'dan sürer.

Ayarlar .env'deki OTO_* değişkenleridir (.env.example'da açıklamalı).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

KOK = Path(__file__).resolve().parent.parent
YEREL = KOK / "local-files"
KOMUT_DOSYASI = YEREL / "otopilot-komutlar.json"
DURUM_DOSYASI = YEREL / "otopilot-durum.json"
GUNLUK = YEREL / "otopilot.log"
KILIT = YEREL / ".otopilot.lock"
# workflow 28'in çalıştırıcısı (claude-kuyrugu.py) da aynı kilidi kullanır.
CLAUDE_KILIDI = YEREL / ".claude-oturum.lock"

KOMUT_OMRU = 30 * 60        # bundan eski Telegram komutları yok sayılır (sn)
PENCERE = 5 * 3600          # Claude'un oturum limiti penceresi (sn)
BOS_BAKIS = 120             # iş yokken yeni issue'ya bakma aralığı (sn)
CI_ARALIK = 20              # PR kontrollerine bakma aralığı (sn)
CI_YOK_SURESI = 90          # bu sürede hiç kontrol görünmezse depoda CI yok sayılır (sn)

# Claude Code'un kullanım limiti mesajları (sürüme göre değişebilir).
LIMIT = re.compile(r"usage limit|limit reached|hit your (?:usage |session |weekly )?limit|session limit|"
                   r"rate.?limit|too many requests|\b429\b|out of (?:extra )?usage", re.I)
GECICI = re.compile(r"overloaded|\b529\b|internal server error|\b50[23]\b|ECONNRESET|ETIMEDOUT", re.I)
KALICI = re.compile(r"credit balance is too low|invalid api key|please run /login|not logged in|authentication", re.I)

# Kısıtlı yetki (varsayılan): dosya düzenleme + yaygın derleme/test araçları.
# Listede olmayan her şey (curl, sudo, rm -rf …) -p modunda kendiliğinden reddedilir.
IZINLI = [
    "Read", "Edit", "Write", "MultiEdit", "Glob", "Grep", "LS", "NotebookEdit", "TodoWrite",
    "WebFetch", "WebSearch",
    *[f"Bash({k} *)" for k in (
        "git", "npm", "npx", "pnpm", "yarn", "bun", "node", "tsc", "deno",
        "python", "python3", "pip", "pip3", "pytest", "uv", "poetry", "ruff", "mypy",
        "dotnet", "go", "cargo", "rustc", "make", "cmake", "mvn", "gradle", "./gradlew",
        "flutter", "dart", "php", "composer", "ruby", "bundle", "rake", "swift", "xcodebuild",
        "ls", "cat", "head", "tail", "wc", "find", "grep", "rg", "sed", "awk", "sort", "uniq",
        "diff", "jq", "echo", "pwd", "mkdir", "touch", "cp", "mv", "test", "which",
    )],
]
# Oturuma yüklenecek araçlar: tanımları her oturumda bağlama girer, gereksizleri yüklenmez.
# Web araçları kalır: Claude bilmediği bir kütüphanenin belgesine bakabilsin.
# Alt ajan (Task/Agent) yok: her biri ayrı bağlam açar, kotayı hızla tüketir.
ARACLAR = "Read,Edit,Write,Glob,Grep,Bash,TodoWrite,NotebookEdit,WebFetch,WebSearch"
OZET_DOSYASI = "CLAUDE.local.md"  # Claude Code her oturumda kendiliğinden okur
OZET_YENILE = 10                   # ana dala bu kadar commit girince özet yenilenir
PROGRESS_DOSYASI = "PROGRESS.md"   # hedef depoda varsa oturumun tek giriş noktası (özet hazırlanmaz)

YASAK = ["Bash(git push *)", "Bash(git remote *)", "Bash(git config *)", "Bash(gh *)"]


class Hata(Exception):
    pass


class Iptal(Exception):
    """Kullanıcı /otodur dedi ya da başka depo seçti."""


# ── küçük yardımcılar ────────────────────────────────────────────────────────

def simdi() -> datetime:
    return datetime.now().astimezone()


def iso(t: datetime) -> str:
    return t.isoformat(timespec="seconds")


def tarih_oku(s) -> Optional[datetime]:
    try:
        t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return t if t.tzinfo else t.astimezone()
    except (TypeError, ValueError):
        return None


def kisalt(s, n: int) -> str:
    s = str(s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def saat(t: datetime) -> str:
    return t.strftime("%H:%M") if t.date() == simdi().date() else t.strftime("%d.%m %H:%M")


def sure_yaz(sn: float) -> str:
    dk = int(sn // 60)
    return f"{dk} dk" if dk < 60 else f"{dk // 60} sa {dk % 60} dk"


def env_dosyasi_oku(yol: Path) -> dict:
    """KEY=VALUE satırları; tırnaklar atılır. Ortam değişkenleri önceliklidir."""
    d = {}
    try:
        for satir in yol.read_text(encoding="utf-8").splitlines():
            satir = satir.strip()
            if not satir or satir.startswith("#") or "=" not in satir:
                continue
            k, v = satir.split("=", 1)
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                v = v[1:-1]
            d[k.strip()] = v
    except OSError:
        pass
    return d


def gunluge_yaz(metin: str) -> None:
    satir = f"{simdi().strftime('%Y-%m-%d %H:%M:%S')} {metin}"
    print(satir, flush=True)
    try:
        if GUNLUK.exists() and GUNLUK.stat().st_size > 2_000_000:
            GUNLUK.replace(GUNLUK.with_suffix(".log.1"))
        with GUNLUK.open("a", encoding="utf-8") as f:
            f.write(satir + "\n")
    except OSError:
        pass


def kilit_al(yol: Path):
    """Süreç kapanınca kendiliğinden bırakılan dosya kilidi. Alınamazsa None."""
    yol.parent.mkdir(parents=True, exist_ok=True)
    f = open(yol, "a+")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


def calistir(komut: list, cwd=None, zaman=600, kontrol=True, girdi: Optional[str] = None) -> str:
    try:
        p = subprocess.run(komut, cwd=cwd, input=girdi, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=zaman)
    except FileNotFoundError:
        raise Hata(f"`{komut[0]}` bulunamadı (kurulu mu?)")
    except subprocess.TimeoutExpired:
        raise Hata(f"`{' '.join(komut[:3])}` {zaman} sn'de bitmedi")
    if kontrol and p.returncode != 0:
        raise Hata(f"`{' '.join(str(x) for x in komut[:4])}` hata verdi: {(p.stderr or p.stdout).strip()[-800:]}")
    return p.stdout


def gh_json(args: list, cwd=None):
    cikti = calistir(["gh", *args], cwd=cwd, zaman=120)
    return json.loads(cikti or "null")


def git(args: list, cwd, kontrol=True, zaman=600) -> str:
    return calistir(["git", *args], cwd=cwd, kontrol=kontrol, zaman=zaman)


# ── saf mantık (testlerde doğrudan denenir) ──────────────────────────────────

GUNLER = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def sifirlanma_zamani(metin: str, an: Optional[datetime] = None) -> Optional[datetime]:
    """Limit mesajındaki sıfırlanma anı: "…|1760985600", "resets 3pm",
    "resets at 15:30", "resets Mon 9am". Bulamazsa None."""
    an = an or simdi()
    m = re.search(r"\|\s*(\d{10})\b", metin)
    if m:
        return datetime.fromtimestamp(int(m.group(1))).astimezone()
    m = re.search(r"resets?\s+(?:at\s+|on\s+)?(?:(mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?,?\s+)?"
                  r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", metin, re.I)
    if not m:
        return None
    s, dk = int(m.group(2)), int(m.group(3) or 0)
    ogle = (m.group(4) or "").lower()
    if ogle == "pm" and s < 12:
        s += 12
    if ogle == "am" and s == 12:
        s = 0
    if s > 23 or dk > 59:
        return None
    t = an.replace(hour=s, minute=dk, second=0, microsecond=0)
    if m.group(1):
        ileri = (GUNLER.index(m.group(1).lower()[:3]) - t.weekday()) % 7
        t += timedelta(days=ileri)
    if t <= an:
        t += timedelta(days=7 if m.group(1) else 1)
    return t


def _etiketli(x: dict, ad: str) -> bool:
    return any(str(e.get("name", "")).lower() == ad for e in x.get("labels") or [])


def uygun_issuelar(isler: list, ben: str):
    """(sıradakiler, atlanan_yabanci_sayisi). `oto` etiketli varsa yalnızca onlar,
    yoksa yalnızca SİZİN açtıklarınız; başarısızlar atlanır; en eski önce.

    Güvenlik: herkese açık depoda yabancının yazdığı issue Claude'a komut
    çalıştırtabilir. `oto` etiketini ise yalnızca yazma yetkisi olanlar koyabilir."""
    adaylar = [x for x in isler if not _etiketli(x, "oto-basarisiz")]
    if any(_etiketli(x, "oto") for x in isler):
        uygun = [x for x in adaylar if _etiketli(x, "oto")]
    else:
        uygun = [x for x in adaylar if ben and str((x.get("author") or {}).get("login", "")).lower() == ben.lower()]
    uygun.sort(key=lambda x: (str(x.get("createdAt", "")), int(x.get("number", 0))))
    return uygun, len(adaylar) - len(uygun)


def issue_sec(isler: list, ben: str) -> Optional[dict]:
    uygun, _ = uygun_issuelar(isler, ben)
    return uygun[0] if uygun else None


def kota_durumu(oturumlar: list, pencere_max: int, gunluk_max: int, an: Optional[datetime] = None):
    """(serbest_mi, ne_zaman_serbest, pencerede, bugun)"""
    an = an or simdi()
    zamanlar = sorted(t for t in (tarih_oku(x) for x in oturumlar) if t)
    pencerede = [t for t in zamanlar if (an - t).total_seconds() < PENCERE]
    bugun = [t for t in zamanlar if t.astimezone(an.tzinfo).date() == an.date()]
    if pencere_max and len(pencerede) >= pencere_max:
        return False, pencerede[len(pencerede) - pencere_max] + timedelta(seconds=PENCERE + 60), len(pencerede), len(bugun)
    if gunluk_max and len(bugun) >= gunluk_max:
        yarin = (an + timedelta(days=1)).replace(hour=0, minute=5, second=0, microsecond=0)
        return False, yarin, len(pencerede), len(bugun)
    return True, None, len(pencerede), len(bugun)


def ci_degerlendir(kontroller: list):
    """statusCheckRollup → ('bekliyor' | 'gecti' | 'kaldi', kalan_adlar)"""
    bekleyen, kalan = False, []
    for c in kontroller or []:
        ad = c.get("name") or c.get("context") or "kontrol"
        if "state" in c and "status" not in c:          # StatusContext (eski commit status)
            st = str(c.get("state") or "").upper()
            if st in ("PENDING", "EXPECTED", ""):
                bekleyen = True
            elif st in ("FAILURE", "ERROR"):
                kalan.append(ad)
        else:                                            # CheckRun
            if str(c.get("status") or "").upper() != "COMPLETED":
                bekleyen = True
            elif str(c.get("conclusion") or "").upper() in ("FAILURE", "TIMED_OUT", "CANCELLED",
                                                           "ACTION_REQUIRED", "STARTUP_FAILURE"):
                kalan.append(ad)
    if kalan:
        return "kaldi", kalan
    return ("bekliyor" if bekleyen else "gecti"), []


def claude_sonucu(cikis_kodu: int, stdout: str, stderr: str) -> dict:
    """`claude -p --output-format json` çıktısını yorumlar."""
    try:
        c = json.loads(stdout)
    except ValueError:
        c = None
    if not isinstance(c, dict):
        hata = (stderr or stdout or "").strip()[-1500:]
        return {"basarili": False, "ozet": f"claude çıkış kodu {cikis_kodu}: {hata}",
                "limit": bool(LIMIT.search(hata)), "gecici": bool(GECICI.search(hata)),
                "kalici": bool(KALICI.search(hata)), "ham": hata}
    ozet = str(c.get("result") or c.get("subtype") or "").strip()
    hatali = cikis_kodu != 0 or bool(c.get("is_error")) or str(c.get("subtype", "success")) != "success"
    ham = ozet + " " + (stderr or "")
    return {
        "basarili": not hatali,
        # Başı korunur: depo özeti ve PR açıklaması uzun olabilir; kısaltma kullanıldığı yerde yapılır.
        "ozet": ozet[:12000],
        "limit": hatali and bool(LIMIT.search(ham)),
        "gecici": hatali and bool(GECICI.search(ham)),
        "kalici": hatali and bool(KALICI.search(ham)),
        "tur_bitti": c.get("subtype") == "error_max_turns",
        "maliyet": float(c.get("total_cost_usd") or 0),
        "tur": int(c.get("num_turns") or 0),
        "ham": ham,
    }


def dal_adi(no: int, baslik: str) -> str:
    tr = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    slug = re.sub(r"[^a-z0-9]+", "-", str(baslik).translate(tr).lower()).strip("-")[:40].strip("-")
    return f"oto/{no}-{slug}" if slug else f"oto/{no}"


GUVENILIR = ("OWNER", "MEMBER", "COLLABORATOR")


def progress_var(klasor) -> bool:
    return bool(klasor) and (Path(klasor) / PROGRESS_DOSYASI).is_file()


def progress_notu(klasor) -> str:
    """Hedef depoda PROGRESS.md varsa oturuma onu tek giriş noktası olarak okutan not; yoksa ''.
    Token tasarrufu: oturum README gibi uzun belgeleri ya da tüm depoyu baştan taramaz."""
    if not progress_var(klasor):
        return ""
    return (f"Bu depoda {PROGRESS_DOSYASI} var: tek giriş noktası odur. İşe başlamadan önce onu oku ve "
            "oradaki kurallara uy. Başka belgeyi (README vb.) yalnızca orada adı geçiyorsa ya da iş gerektiriyorsa "
            "aç; tüm depoyu baştan tarama.")


def issue_istemi(d: dict, ben: str = "", progress: bool = False) -> str:
    # Yalnızca depo sahibi / üyeleri / katkıcılarının yorumları (yabancı yorum = komut enjeksiyonu riski).
    yorumlar = [y for y in (d.get("comments") or [])
                if str(y.get("authorAssociation", "")).upper() in GUVENILIR
                or (ben and str((y.get("author") or {}).get("login", "")).lower() == ben.lower())][-10:]
    satirlar = [
        f"GitHub issue #{d['number']}: {d.get('title', '')}",
        str(d.get("url") or ""),
        "",
        kisalt(d.get("body") or "(açıklama yok)", 6000),
    ]
    if yorumlar:
        satirlar += ["", "Yorumlar:"]
        for y in yorumlar:
            yazan = (y.get("author") or {}).get("login", "?")
            satirlar.append(f"- @{yazan}: {kisalt(y.get('body'), 800)}")
    yon = (f"Önce {PROGRESS_DOSYASI}'yi oku: bu depoda tek giriş noktası odur (durum, kurallar, doğrulama komutu). "
           "Başka belgeyi (README vb.) yalnızca orada adı geçiyorsa ya da iş gerektiriyorsa aç; tüm depoyu baştan "
           "tarama." if progress else
           f"Yönünü bulmak için {OZET_DOSYASI} dosyasındaki depo özetini kullan; tüm depoyu baştan taramana gerek yok.")
    satirlar += [
        "",
        "---",
        "Bu issue'yu bu depoda çöz. Gözetimsiz çalışıyorsun; soru soramazsın.",
        "1. Yalnızca issue'nun istediğini yap. İlgisiz yeniden düzenleme, biçim değişikliği ya da bağımlılık güncellemesi yapma.",
        f"2. {yon} "
        "Ama değiştireceğin dosyaları ve depodaki benzer örnekleri mutlaka oku, onların kalıbını izle. Belgeyle kod "
        "çelişirse kod geçerlidir. CLAUDE.md, CONTRIBUTING ve depo skill'leri varsa kurallarına uy.",
        "3. Projenin test, lint ya da derleme komutu varsa çalıştır; değişikliğin bunları bozmasın. Uygunsa test ekle.",
        "4. Bitince değişiklikleri commit et (git add + git commit). git push yapma, PR açma, dal değiştirme: bunları çalıştırıcı yapar.",
        "5. Issue belirsiz, imkânsız ya da zaten yapılmışsa HİÇBİR dosyayı değiştirme; son mesajının ilk satırına \"YAPILAMADI: <kısa neden>\" yaz.",
        "6. Son mesajın, ne yaptığını anlatan en fazla 5 satırlık Türkçe özet olsun.",
    ]
    return "\n".join(satirlar)


def ozet_istemi() -> str:
    return "\n".join([
        "Bu depoyu incele ve sonraki çalışma oturumlarının depoyu baştan keşfetmesine gerek kalmasın diye",
        "kısa bir DEPO ÖZETİ yaz. Hiçbir dosyayı değiştirme. Yalnızca özeti döndür, başka açıklama ekleme.",
        "En fazla 60 satır, Markdown, şu başlıklarla:",
        "## Amaç — 1-2 cümle",
        "## Yapı — önemli klasörler ve ne içerdikleri",
        "## Önemli dosyalar — giriş noktaları, yapılandırma, ortak modüller",
        "## Komutlar — kurulum, derleme, test, lint (tam ve çalışır hâlde)",
        "## Kurallar — kod stili, adlandırma, test yazma biçimi, dikkat edilecek tuzaklar",
        "CLAUDE.md'de zaten yazanları tekrarlama.",
        "Yalnızca kodda doğruladığın şeyleri yaz; bir kuralın istisnası varsa belirt (ör. hangi adlarda Türkçe karakter var).",
        "Zamanla değişen bilgileri yazma (test sayısı, sürüm, 'şu an' durumu).",
        "Depodaki sorunları, hataları ya da yapılacak işleri listeleme: bu bir kural belgesi, yapılacaklar listesi değil.",
    ])


def ci_istemi(no: int, kalanlar: list, log: str) -> str:
    return "\n".join([
        f"Issue #{no} için açılan PR'ın CI kontrolleri başarısız oldu: {', '.join(kalanlar)}.",
        "Hata kaydının son kısmı:",
        "```",
        log or "(kayıt alınamadı; kontrolleri yerelde çalıştırarak hatayı bul)",
        "```",
        "Hatayı bul ve düzelt; testi atlama, devre dışı bırakma ya da silme. Değişiklikleri commit et "
        "(push yapma). Düzeltemezsen son mesajının ilk satırına \"YAPILAMADI: <neden>\" yaz. "
        "Son mesajın en fazla 3 satırlık Türkçe özet olsun.",
    ])


def yapilamadi_mi(ozet: str) -> Optional[str]:
    for satir in str(ozet).strip().splitlines()[:3]:
        m = re.search(r"YAPILAMADI\s*:?\s*(.*)", satir)
        if m:
            return m.group(1).strip() or "neden belirtilmedi"
    return None


# ── ayarlar ──────────────────────────────────────────────────────────────────

class Ayar:
    def __init__(self):
        e = {**env_dosyasi_oku(KOK / ".env"), **os.environ}
        sayi = lambda k, v: int(str(e.get(k) or v).strip() or v)
        self.token = str(e.get("TELEGRAM_BOT_TOKEN") or "").strip()
        self.chat = str(e.get("TELEGRAM_CHAT_ID") or "").strip()
        self.tg_api = str(e.get("OTO_TG_API") or "https://api.telegram.org").rstrip("/")
        self.klasor = Path(str(e.get("OTO_KLASOR") or "~/oto-repolar")).expanduser()
        self.mod = "commit" if str(e.get("OTO_MOD") or "").strip().lower() == "commit" else "pr"
        self.pencere_max = sayi("OTO_PENCERE_MAX", 8)
        self.gunluk_max = sayi("OTO_GUNLUK_MAX", 25)
        self.max_tur = sayi("OTO_MAX_TUR", 60)
        self.zaman_asimi = sayi("OTO_ZAMAN_ASIMI", 40)
        self.ci_bekle = sayi("OTO_CI_BEKLE", 30)
        self.ci_duzelt = sayi("OTO_CI_DUZELT", 1)
        self.model = str(e.get("OTO_MODEL") or "opus").strip()
        self.efor = str(e.get("OTO_EFOR") or "high").strip()
        # Depo özeti varsayılan kapalı: gerçek Opus ölçümünde (2+2 oturum) kazanç gürültü
        # içinde kaldı, özetin kendisi ise bir oturum tutuyor. Büyük depolarda açılabilir.
        self.ozet = str(e.get("OTO_OZET") or "0").strip() == "1"
        self.mcp = str(e.get("OTO_MCP") or "").strip() == "1"
        self.butce = str(e.get("OTO_MAX_BUTCE") or "").strip()
        self.tam_yetki = str(e.get("OTO_TAM_YETKI") or "").strip() == "1"
        self.admin_merge = str(e.get("OTO_ADMIN_MERGE") or "").strip() == "1"
        self.repolar = [r.strip() for r in str(e.get("OTO_REPOLAR") or "").split(",") if r.strip()]


# ── otopilot ─────────────────────────────────────────────────────────────────

class Otopilot:
    def __init__(self, ayar: Ayar):
        self.ayar = ayar
        self.durum = self._durum_oku()
        self.iptal_istendi = False
        self.calisiyor = True
        self._son_nabiz = 0.0
        self._sonraki_bakis = 0.0
        self._komut_hatasi = ""
        self._ben = ""

    def ben(self) -> str:
        """gh'nin giriş yaptığı GitHub kullanıcısı."""
        if not self._ben:
            self._ben = calistir(["gh", "api", "user", "--jq", ".login"], zaman=60).strip()
        return self._ben

    # durum dosyası — yalnızca bu süreç yazar; n8n (workflow 05) okur
    def _durum_oku(self) -> dict:
        try:
            d = json.loads(DURUM_DOSYASI.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def kaydet(self) -> None:
        self.durum["nabiz"] = iso(simdi())
        self.durum["pid"] = os.getpid()
        YEREL.mkdir(parents=True, exist_ok=True)
        gecici = DURUM_DOSYASI.with_suffix(".json.tmp")
        gecici.write_text(json.dumps(self.durum, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(gecici, DURUM_DOSYASI)
        self._son_nabiz = time.time()

    def nabiz(self) -> None:
        if time.time() - self._son_nabiz > 30:
            self.kaydet()

    # Telegram — yalnızca GÖNDERİR; mesajları workflow 05 alır
    def _tg(self, yontem: str, govde: dict) -> Optional[dict]:
        if not self.ayar.token:
            return None
        istek = urllib.request.Request(
            f"{self.ayar.tg_api}/bot{self.ayar.token}/{yontem}",
            data=json.dumps(govde).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(istek, timeout=20) as r:
                return json.loads(r.read().decode("utf-8") or "{}")
        except (urllib.error.URLError, OSError, ValueError) as e:
            gunluge_yaz(f"Telegram'a gönderilemedi ({yontem}): {e}")
            return None

    def tg(self, metin: str, klavye: Optional[list] = None) -> None:
        gunluge_yaz("→ " + metin.replace("\n", " ⏎ ")[:300])
        chat = self.ayar.chat or self.durum.get("chat")
        if not chat:
            return
        govde = {"chat_id": chat, "text": metin[:4000], "disable_web_page_preview": True}
        if klavye:
            govde["reply_markup"] = {"inline_keyboard": klavye}
        self._tg("sendMessage", govde)

    # ── komutlar (workflow 05'in yazdığı dosyadan) ──
    def komutlari_isle(self) -> None:
        try:
            veri = json.loads(KOMUT_DOSYASI.read_text(encoding="utf-8"))
            self._komut_hatasi = ""
        except FileNotFoundError:
            return
        except (OSError, ValueError) as e:
            if str(e) != self._komut_hatasi:
                gunluge_yaz(f"otopilot-komutlar.json okunamadı: {e}")
                self._komut_hatasi = str(e)
            return
        son = int(self.durum.get("son_komut") or 0)
        yeniler = sorted((k for k in (veri.get("komutlar") or []) if int(k.get("id") or 0) > son),
                         key=lambda k: int(k["id"]))
        for k in yeniler:
            self.durum["son_komut"] = int(k["id"])
            if k.get("chat_id"):
                self.durum["chat"] = k["chat_id"]
            zaman = tarih_oku(k.get("zaman"))
            if zaman and (simdi() - zaman).total_seconds() > KOMUT_OMRU:
                gunluge_yaz(f"eski komut atlandı: {k.get('komut')} {k.get('arg', '')}")
                continue
            gunluge_yaz(f"← {k.get('komut')} {k.get('arg', '')}")
            try:
                self.komutu_uygula(k)
            except Hata as e:
                self.tg(f"⚠️ {e}")
            except Exception as e:  # komut hatası döngüyü durdurmasın
                gunluge_yaz(traceback.format_exc())
                self.tg(f"⚠️ Komut işlenemedi: {e}")
        if yeniler:
            self.kaydet()

    def komutu_uygula(self, k: dict) -> None:
        komut, arg = k.get("komut"), str(k.get("arg") or "").strip()
        if k.get("callback_id"):
            self._tg("answerCallbackQuery", {"callback_query_id": k["callback_id"]})
        if komut == "menu":
            if arg:
                self.depo_sec(self.depo_coz(arg))
            else:
                self.menu_gonder()
        elif komut == "sec":
            if arg == "dur":
                self.durdur()
                return
            secim = self.durum.get("secim") or {}
            parca = arg.split(":")
            if len(parca) != 2 or parca[1] != str(secim.get("no")):
                raise Hata("Bu menü eski. /oto yazıp yeniden seçin.")
            try:
                self.depo_sec(secim["repolar"][int(parca[0])])
            except (IndexError, ValueError, KeyError):
                raise Hata("Seçim anlaşılamadı. /oto yazıp yeniden seçin.")
        elif komut == "dur":
            self.durdur()
        elif komut == "durum":
            self.tg(self.durum_metni(), self._dur_dugmesi())
        elif komut == "ekle":
            self.issue_ekle(arg)

    def repo_listesi(self) -> list:
        liste = gh_json(["repo", "list", "--limit", "100", "--no-archived", "--json", "nameWithOwner,pushedAt"])
        liste.sort(key=lambda r: str(r.get("pushedAt") or ""), reverse=True)
        adlar = list(self.ayar.repolar)
        for r in liste:
            if r["nameWithOwner"] not in adlar:
                adlar.append(r["nameWithOwner"])
        return adlar

    def depo_coz(self, ad: str) -> str:
        ad = ad.strip().strip("/")
        ad = re.sub(r"^https?://github\.com/", "", ad).removesuffix(".git")
        adlar = self.repo_listesi()
        for r in adlar:
            if r.lower() == ad.lower():
                return r
        eslesen = [r for r in adlar if r.split("/")[-1].lower() == ad.lower()]
        if len(eslesen) == 1:
            return eslesen[0]
        if "/" in ad:
            return gh_json(["repo", "view", ad, "--json", "nameWithOwner"])["nameWithOwner"]
        raise Hata(f"'{ad}' adında depo bulunamadı. /oto yazıp listeden seçin.")

    def menu_gonder(self) -> None:
        adlar = self.repo_listesi()[:12]
        if not adlar:
            raise Hata("GitHub'da depo bulunamadı (gh auth status ile hesabı kontrol edin).")
        no = int((self.durum.get("secim") or {}).get("no") or 0) + 1
        self.durum["secim"] = {"no": no, "repolar": adlar}
        klavye = [[{"text": r, "callback_data": f"oto:{i}:{no}"}] for i, r in enumerate(adlar)]
        aktif = self.durum.get("aktif")
        if aktif:
            klavye.append([{"text": "⏹ Durdur", "callback_data": "oto:dur"}])
        self.tg(("Şu an: " + aktif + "\n" if aktif else "") +
                "🤖 Hangi depoda çalışayım? Açık issue'ları sırayla yapıp merge edeceğim.", klavye)

    def depo_sec(self, repo: str) -> None:
        onceki = self.durum.get("aktif")
        if self.durum.get("calisan") and onceki != repo:
            self.iptal_istendi = True
        self.durum.update({"aktif": repo, "duraklatildi": None, "ardisik_hata": 0, "bos_bildirildi": False})
        self._sonraki_bakis = 0
        self.kaydet()
        teslim = "PR açıp CI geçince merge" if self.ayar.mod == "pr" else "doğrudan ana dala commit"
        etiket = " (sizin açtıklarınız; depoda \"oto\" etiketli issue varsa yalnızca onlar)"
        self.tg(f"▶️ Otopilot: {repo}\nAçık issue'lar en eskiden başlayarak tek tek yapılacak{etiket}; "
                f"her biri için {teslim}.\n/otodurum · /otodur · /otoekle Başlık")

    def durdur(self) -> None:
        aktif = self.durum.get("aktif")
        if self.durum.get("calisan"):
            self.iptal_istendi = True
        self.durum.update({"aktif": None, "duraklatildi": None})
        self.kaydet()
        self.tg(f"⏹ Otopilot durdu{' (' + aktif + ')' if aktif else ''}. Yeniden başlatmak için /oto")

    def issue_ekle(self, metin: str) -> None:
        repo = self.durum.get("aktif")
        if not repo:
            raise Hata("Önce /oto ile bir depo seçin; issue o depoya eklenir.")
        if not metin:
            raise Hata("Kullanım: /otoekle Başlık\n(2. satırdan itibaren açıklama)")
        satirlar = metin.splitlines()
        baslik, govde = satirlar[0].strip(), "\n".join(satirlar[1:]).strip()
        komut = ["issue", "create", "-R", repo, "--title", baslik, "--body", govde or baslik]
        acik = gh_json(["issue", "list", "-R", repo, "--state", "open", "--label", "oto",
                        "--limit", "1", "--json", "number"])
        if acik:  # depo "yalnızca oto etiketliler" kipinde: yenisi de etiketlensin
            komut += ["--label", "oto"]
        url = calistir(["gh", *komut], zaman=60).strip().splitlines()[-1]
        self.durum["bos_bildirildi"] = False
        self._sonraki_bakis = 0
        self.tg(f"📝 Eklendi ve sıraya girdi: {url}")

    def _dur_dugmesi(self):
        return [[{"text": "⏹ Durdur", "callback_data": "oto:dur"}]] if self.durum.get("aktif") else None

    def durum_metni(self) -> str:
        d = self.durum
        satirlar = ["🤖 Otopilot", "Depo: " + (d.get("aktif") or "seçili değil (/oto)")]
        c = d.get("calisan")
        limit = tarih_oku(d.get("limit_bitis"))
        if c:
            gecen = (simdi() - (tarih_oku(c.get("baslama")) or simdi())).total_seconds()
            satirlar.append(f"▶️ #{c['no']} {kisalt(c.get('baslik'), 60)} — {c.get('asama', '')} ({sure_yaz(gecen)})")
        elif d.get("duraklatildi"):
            satirlar.append("⛔ Duraklatıldı: " + d["duraklatildi"])
        elif limit and limit > simdi():
            satirlar.append(f"⏸ Claude limiti dolu, {saat(limit)}'de devam")
        elif d.get("aktif") and d.get("bos_bildirildi"):
            satirlar.append("💤 Açık issue yok; yenisi açılınca kendiliğinden başlar")
        _, ne_zaman, pencerede, bugun = kota_durumu(d.get("oturumlar") or [], self.ayar.pencere_max, self.ayar.gunluk_max)
        satirlar.append(f"Kota: son 5 saatte {pencerede}/{self.ayar.pencere_max} oturum · bugün {bugun}/{self.ayar.gunluk_max}"
                        + (f" (dolu, {saat(ne_zaman)}'de açılır)" if ne_zaman else ""))
        son = (d.get("gecmis") or [])[-5:]
        if son:
            satirlar.append("Son işler:")
            for g in reversed(son):
                satirlar.append(f"{'✅' if g.get('basarili') else '❌'} {g.get('repo', '').split('/')[-1]}#{g.get('no')} "
                                f"{kisalt(g.get('baslik'), 45)}" + (f" → {g['sonuc']}" if g.get("sonuc") else ""))
        return "\n".join(satirlar)

    # ── bekleme: her birkaç saniyede komutlara bakar, iptalde Iptal fırlatır ──
    def kontrol_noktasi(self) -> None:
        self.komutlari_isle()
        self.nabiz()
        if self.iptal_istendi:
            raise Iptal()

    def bekle(self, saniye: float) -> None:
        bitis = time.time() + saniye
        while time.time() < bitis:
            time.sleep(min(3, max(0.0, bitis - time.time())))
            self.kontrol_noktasi()

    def asama(self, metin: str) -> None:
        if self.durum.get("calisan"):
            self.durum["calisan"]["asama"] = metin
            self.kaydet()

    # ── ana döngü ──
    def dongu(self, tek: bool = False) -> None:
        if self.durum.get("calisan"):  # önceki çalışma yarıda kesildiyse
            self.durum["calisan"] = None
        self.kaydet()
        aktif = self.durum.get("aktif")
        self.tg("🤖 Otopilot açıldı." + (f" {aktif} üzerinde devam ediyorum." if aktif else " Depo seçmek için /oto"))
        while self.calisiyor:
            self.iptal_istendi = False
            self.komutlari_isle()
            self.nabiz()
            repo = self.durum.get("aktif")
            if not repo or self.durum.get("duraklatildi") or time.time() < self._sonraki_bakis:
                time.sleep(3)
                continue
            limit = tarih_oku(self.durum.get("limit_bitis"))
            if limit:
                if limit > simdi():
                    time.sleep(3)
                    continue
                self.durum["limit_bitis"] = None
                self.tg("▶️ Claude limiti açıldı, kaldığım yerden devam ediyorum.")
            serbest, ne_zaman, pencerede, bugun = kota_durumu(
                self.durum.get("oturumlar") or [], self.ayar.pencere_max, self.ayar.gunluk_max)
            if not serbest:
                if self.durum.get("kota_bildirildi") != iso(ne_zaman):
                    self.durum["kota_bildirildi"] = iso(ne_zaman)
                    self.tg(f"⏸ Kendi koyduğum kota doldu (5 saatte {pencerede}/{self.ayar.pencere_max}, "
                            f"bugün {bugun}/{self.ayar.gunluk_max} oturum). {saat(ne_zaman)}'de devam.")
                    self.kaydet()
                time.sleep(3)
                continue
            try:
                isler = gh_json(["issue", "list", "-R", repo, "--state", "open", "--limit", "200",
                                 "--json", "number,title,labels,createdAt,author"])
                uygun, yabanci = uygun_issuelar(isler, self.ben())
            except Hata as e:
                gunluge_yaz(f"issue listesi alınamadı: {e}")
                self._sonraki_bakis = time.time() + BOS_BAKIS
                continue
            issue = uygun[0] if uygun else None
            if not issue:
                if not self.durum.get("bos_bildirildi"):
                    self.durum["bos_bildirildi"] = True
                    self.kaydet()
                    self.tg(f"🏁 {repo}: yapılacak açık issue kalmadı. Yeni issue açılınca kendiliğinden "
                            f"başlarım (/otoekle Başlık)." +
                            (f"\nBaşkalarının açtığı {yabanci} issue güvenlik için atlandı; yapılmasını "
                             f"istediklerinize \"oto\" etiketi koyun." if yabanci else ""))
                if tek:
                    return
                self._sonraki_bakis = time.time() + BOS_BAKIS
                continue
            self.durum["bos_bildirildi"] = False
            try:
                self.isle(repo, issue)
            except Iptal:
                gunluge_yaz("iş iptal edildi")
            except Exception as e:
                gunluge_yaz(traceback.format_exc())
                self.tg(f"💥 #{issue['number']} işlenirken beklenmeyen hata: {kisalt(e, 500)}")
                self.ardisik_hata()
                self._sonraki_bakis = time.time() + 60
            finally:
                self.durum["calisan"] = None
                self.kaydet()
            if tek:
                return

    def ardisik_hata(self) -> None:
        self.durum["ardisik_hata"] = int(self.durum.get("ardisik_hata") or 0) + 1
        if self.durum["ardisik_hata"] >= 3:
            self.durum["duraklatildi"] = "üst üste 3 iş başarısız oldu"
            self.tg("⛔ Üst üste 3 iş başarısız oldu, otopilot duraklatıldı. Sorunu giderince /oto ile "
                    "depoyu yeniden seçin. Kayıt: local-files/otopilot.log")
        self.kaydet()

    def gecmise_yaz(self, repo, no, baslik, basarili, sonuc="") -> None:
        g = self.durum.setdefault("gecmis", [])
        g.append({"repo": repo, "no": no, "baslik": baslik, "basarili": basarili, "sonuc": sonuc, "zaman": iso(simdi())})
        del g[:-30]

    # ── bir issue ──
    def isle(self, repo: str, issue: dict) -> None:
        no, baslik = int(issue["number"]), str(issue.get("title") or "")
        d = gh_json(["issue", "view", str(no), "-R", repo, "--json", "number,title,body,comments,url"])
        self.durum["calisan"] = {"repo": repo, "no": no, "baslik": baslik, "baslama": iso(simdi()), "asama": "hazırlanıyor"}
        self.kaydet()
        klasor, ana = self.depo_hazirla(repo)
        if not self.ozet_hazirla(repo, klasor, ana):
            self.depoyu_temizle(klasor, ana)
            return
        dal = dal_adi(no, baslik)
        git(["checkout", "-q", "-B", dal, f"origin/{ana}"], klasor)
        self.tg(f"🛠 {repo.split('/')[-1]}#{no} başladı: {kisalt(baslik, 80)}")
        bas = time.time()
        self.asama("Claude çalışıyor")
        s = self.claude(issue_istemi(d, self.ben(), progress=progress_var(klasor)), klasor)
        if s is None:   # limit / geçici hata — issue sırada kalır
            self.depoyu_temizle(klasor, ana)
            return
        neden = None if s["basarili"] else ("tur sınırı doldu" if s.get("tur_bitti") else kisalt(s["ozet"], 300))
        neden = neden or yapilamadi_mi(s["ozet"])
        if not neden and not self.degisiklikleri_kaydet(klasor, ana, f"{baslik} (#{no})"):
            neden = "Claude hiçbir değişiklik yapmadı"
        if neden:
            self.basarisiz(repo, no, baslik, neden, s["ozet"])
            self.depoyu_temizle(klasor, ana)
            return
        ozet = s["ozet"]
        maliyet, tur = s.get("maliyet", 0), s.get("tur", 0)
        if self.ayar.mod == "commit":
            sonuc = self.dogrudan_gonder(repo, klasor, ana, no, baslik, ozet)
        else:
            sonuc = self.pr_ile_gonder(repo, klasor, ana, dal, no, baslik, ozet)
            if sonuc is None:
                self.depoyu_temizle(klasor, ana)
                return
            sonuc, ek = sonuc
            maliyet += ek.get("maliyet", 0)
            tur += ek.get("tur", 0)
        self.issue_kapandi_mi(repo, no, sonuc)
        self.durum["ardisik_hata"] = 0
        self.gecmise_yaz(repo, no, baslik, True, sonuc)
        self.kaydet()
        self.tg(f"✅ {repo.split('/')[-1]}#{no} {kisalt(baslik, 70)}\n{sonuc} · {sure_yaz(time.time() - bas)} · "
                f"{tur} tur · ${maliyet:.2f}\n\n{kisalt(ozet, 700)}")
        self.depoyu_temizle(klasor, ana)

    def depo_hazirla(self, repo: str):
        klasor = self.ayar.klasor / repo
        if not (klasor / ".git").exists():
            klasor.parent.mkdir(parents=True, exist_ok=True)
            self.asama("depo klonlanıyor")
            calistir(["gh", "repo", "clone", repo, str(klasor), "--", "-q"], zaman=1800)
        ana = (gh_json(["repo", "view", repo, "--json", "defaultBranchRef"]).get("defaultBranchRef") or {}).get("name")
        if not ana:
            raise Hata(f"{repo} deposunun ana dalı yok (boş depo mu?)")
        git(["fetch", "-q", "origin", "--prune"], klasor)
        self.depoyu_temizle(klasor, ana)
        return klasor, ana

    def ozet_hazirla(self, repo: str, klasor: Path, ana: str) -> bool:
        """Depo özeti (CLAUDE.local.md) yoksa ya da eskidiyse bir oturumda hazırlatır.
        Yalnızca otopilotun klonunda durur, commit edilmez. Limitte False."""
        if not self.ayar.ozet or progress_var(klasor):   # PROGRESS.md varsa özet oturumu gereksiz
            return True
        dosya = klasor / OZET_DOSYASI
        haric = klasor / ".git" / "info" / "exclude"
        haric.parent.mkdir(parents=True, exist_ok=True)
        satirlar = haric.read_text(encoding="utf-8").splitlines() if haric.exists() else []
        if f"/{OZET_DOSYASI}" not in satirlar:   # git add -A ve git clean dokunmasın
            haric.write_text("\n".join(satirlar + [f"/{OZET_DOSYASI}"]) + "\n", encoding="utf-8")
        kayit = (self.durum.get("ozetler") or {}).get(repo) or {}
        if dosya.exists() and kayit.get("sha"):
            yeni = git(["rev-list", "--count", f"{kayit['sha']}..origin/{ana}"], klasor, kontrol=False).strip()
            if yeni.isdigit() and int(yeni) < OZET_YENILE:
                return True
        self.asama("depo özeti hazırlanıyor")
        s = self.claude(ozet_istemi(), klasor)
        if s is None:
            return False
        self.depoyu_temizle(klasor, ana)  # özet oturumu bir şeyi değiştirdiyse geri al
        if not s["basarili"] or len(s["ozet"]) < 40:
            gunluge_yaz("depo özeti hazırlanamadı, özetsiz devam: " + kisalt(s["ozet"], 200))
            return True
        dosya.write_text("# Depo özeti (otopilot)\n\nOtomatik üretildi; eksik ya da eski olabilir. Kodla çelişirse "
                         "kod geçerlidir.\n\n" + s["ozet"][:6000] + "\n", encoding="utf-8")
        self.durum.setdefault("ozetler", {})[repo] = {
            "sha": git(["rev-parse", f"origin/{ana}"], klasor).strip(), "zaman": iso(simdi())}
        self.kaydet()
        self.tg(f"🗺 {repo.split('/')[-1]}: depo özeti hazırlandı; sonraki oturumlar depoyu baştan keşfetmeyecek.")
        return True

    def depoyu_temizle(self, klasor: Path, ana: str) -> None:
        """Ana dala dön; yarım kalan her şeyi at (node_modules gibi yok sayılanlar kalır)."""
        git(["reset", "-q", "--hard"], klasor, kontrol=False)
        git(["checkout", "-q", "-f", "-B", ana, f"origin/{ana}"], klasor, kontrol=False)
        git(["clean", "-fdq"], klasor, kontrol=False)

    def degisiklikleri_kaydet(self, klasor: Path, ana: str, mesaj: str) -> bool:
        """Claude'un commit etmeyi unuttuklarını da commit eder; ana dalın önünde commit var mı?"""
        if git(["status", "--porcelain"], klasor).strip():
            git(["add", "-A"], klasor)
            git(["commit", "-q", "-m", mesaj], klasor)
        return int(git(["rev-list", "--count", f"origin/{ana}..HEAD"], klasor).strip() or 0) > 0

    # ── Claude oturumu ──
    def claude_komutu(self) -> list:
        claude = shutil.which("claude")
        if not claude:
            raise Hata("Bu bilgisayarda `claude` komutu yok (Claude Code kurulu mu?)")
        k = [claude, "-p", "--output-format", "json", "--max-turns", str(self.ayar.max_tur),
             # Sabit yükü küçült: yalnızca gereken araçların tanımı yüklenir. Depo skill'leri ve
             # CLAUDE.md kalır (proje kuralları). MCP sunucuları OTO_MCP=1 değilse yüklenmez.
             "--tools", ARACLAR]
        if not self.ayar.mcp:
            k += ["--strict-mcp-config"]
        if self.ayar.model:
            k += ["--model", self.ayar.model]
        if self.ayar.efor:
            k += ["--effort", self.ayar.efor]
        if self.ayar.butce:
            k += ["--max-budget-usd", self.ayar.butce]
        if self.ayar.tam_yetki:
            k += ["--dangerously-skip-permissions"]
        else:
            k += ["--permission-mode", "acceptEdits", "--allowedTools", *IZINLI, "--disallowedTools", *YASAK]
        return k

    def claude(self, istem: str, klasor: Path) -> Optional[dict]:
        """Bir Claude oturumu. Limit ya da geçici hatada None (bekleme ayarlanır)."""
        kilit = None
        uyarildi = False
        while not kilit:
            kilit = kilit_al(CLAUDE_KILIDI)
            if not kilit:
                if not uyarildi:
                    self.asama("başka bir Claude oturumunun bitmesi bekleniyor")
                    uyarildi = True
                self.bekle(10)
        try:
            self.durum.setdefault("oturumlar", []).append(iso(simdi()))
            esik = simdi() - timedelta(days=2)
            self.durum["oturumlar"] = [x for x in self.durum["oturumlar"] if (tarih_oku(x) or esik) > esik]
            self.kaydet()
            with tempfile.TemporaryDirectory(prefix="otopilot-") as td:
                giris, cikis, hata = (Path(td) / ad for ad in ("girdi.txt", "cikti.json", "hata.txt"))
                giris.write_text(istem, encoding="utf-8")
                with giris.open("rb") as gi, cikis.open("wb") as co, hata.open("wb") as he:
                    ek = {"start_new_session": True} if os.name != "nt" else {}
                    p = subprocess.Popen(self.claude_komutu(), cwd=str(klasor), stdin=gi, stdout=co, stderr=he, **ek)
                    bitis = time.time() + self.ayar.zaman_asimi * 60
                    try:
                        while p.poll() is None:
                            if time.time() > bitis:
                                surec_oldur(p)
                                return {"basarili": False, "ozet": f"{self.ayar.zaman_asimi} dakikada bitmedi, durduruldu."}
                            self.bekle(3)
                    except BaseException:
                        surec_oldur(p)
                        raise
                s = claude_sonucu(p.returncode, cikis.read_text("utf-8", "replace"), hata.read_text("utf-8", "replace"))
        finally:
            kilit.close()
        if s.get("kalici"):
            self.durum["duraklatildi"] = "Claude oturumu açılamıyor: " + kisalt(s["ozet"], 200)
            self.kaydet()
            self.tg("⛔ Claude Code çalışmıyor (giriş/kredi sorunu):\n" + kisalt(s["ozet"], 500) +
                    "\nBilgisayarda bir kez claude yazıp giriş yapın, sonra /oto ile sürdürün.")
            return None
        if s.get("limit"):
            t = sifirlanma_zamani(s["ham"])
            t = (t + timedelta(minutes=3)) if t else simdi() + timedelta(minutes=30)
            self.durum["limit_bitis"] = iso(t)
            self.kaydet()
            self.tg(f"⏸ Claude kullanım limiti doldu. {saat(t)}'de aynı issue'dan devam edeceğim.")
            return None
        if s.get("gecici"):
            gunluge_yaz("geçici hata, 5 dk sonra tekrar: " + kisalt(s["ozet"], 300))
            self._sonraki_bakis = time.time() + 300
            return None
        return s

    # ── teslim ──
    def dogrudan_gonder(self, repo, klasor, ana, no, baslik, ozet) -> str:
        self.asama("ana dala gönderiliyor")
        git(["reset", "-q", "--soft", f"origin/{ana}"], klasor)
        git(["commit", "-q", "-m", f"{baslik} (#{no})\n\nCloses #{no}\n\n{kisalt(ozet, 2000)}"], klasor)
        for deneme in range(3):
            try:
                git(["push", "-q", "origin", f"HEAD:{ana}"], klasor)
                break
            except Hata:
                if deneme == 2:
                    raise
                git(["pull", "-q", "--rebase", "origin", ana], klasor)
        sha = git(["rev-parse", "--short", "HEAD"], klasor).strip()
        return f"{ana} dalına commit {sha}"

    def pr_ile_gonder(self, repo, klasor, ana, dal, no, baslik, ozet):
        """(sonuç_metni, ek_maliyet) ya da None (başarısız/limit)."""
        ek = {"maliyet": 0.0, "tur": 0}
        self.asama("PR açılıyor")
        git(["push", "-q", "-f", "-u", "origin", dal], klasor)
        mevcut = gh_json(["pr", "list", "-R", repo, "--head", dal, "--state", "open", "--json", "number,url"])
        if mevcut:
            pr, url = str(mevcut[0]["number"]), mevcut[0]["url"]
        else:
            govde = f"Closes #{no}\n\n{kisalt(ozet, 3000)}\n\n---\n🤖 Otopilot (Claude Code) tarafından hazırlandı."
            url = calistir(["gh", "pr", "create", "-R", repo, "--base", ana, "--head", dal,
                            "--title", f"{baslik} (#{no})", "--body", govde], cwd=klasor, zaman=120).strip().splitlines()[-1]
            pr = url.rstrip("/").split("/")[-1]
        duzeltme = 0
        while True:
            self.asama(f"PR #{pr} CI bekleniyor")
            ci, kalanlar = self.ci_bekle(repo, pr)
            if ci in ("gecti", "yok"):
                break
            if ci == "kaldi" and duzeltme < self.ayar.ci_duzelt:
                duzeltme += 1
                self.asama(f"PR #{pr} CI düzeltiliyor")
                s = self.claude(ci_istemi(no, kalanlar, self.ci_logu(repo, dal)), klasor)
                if s is None:
                    return None   # limit: issue sırada kalır, PR dalı sonra üzerine yazılır
                ek["maliyet"] += s.get("maliyet", 0)
                ek["tur"] += s.get("tur", 0)
                if s["basarili"] and not yapilamadi_mi(s["ozet"]) and \
                        self.degisiklikleri_kaydet(klasor, ana, f"CI düzeltmesi (#{no})"):
                    git(["push", "-q", "-f", "origin", dal], klasor)
                    continue
            neden = (f"CI kontrolleri geçmedi: {', '.join(kalanlar)}" if ci == "kaldi"
                     else f"CI {self.ayar.ci_bekle} dakikada bitmedi")
            self.basarisiz(repo, no, baslik, f"{neden} — PR açık bırakıldı: {url}", "")
            return None
        self.asama(f"PR #{pr} merge ediliyor")
        komut = ["gh", "pr", "merge", pr, "-R", repo, "--squash", "--delete-branch"]
        try:
            calistir(komut, cwd=klasor, zaman=120)
        except Hata as e:
            if not self.ayar.admin_merge:
                ipucu = (" (Dal koruması onay istiyorsa .env'e OTO_ADMIN_MERGE=1 yazın.)"
                         if re.search(r"review|protect|policy|approv", str(e), re.I) else "")
                self.basarisiz(repo, no, baslik, f"PR merge edilemedi: {kisalt(e, 300)}{ipucu} — {url}", "")
                return None
            calistir(komut + ["--admin"], cwd=klasor, zaman=120)
        return f"PR #{pr} merge edildi", ek

    def ci_bekle(self, repo: str, pr: str):
        bas = time.time()
        while True:
            self.bekle(CI_ARALIK)
            v = gh_json(["pr", "view", pr, "-R", repo, "--json", "statusCheckRollup"])
            kontroller = v.get("statusCheckRollup") or []
            if not kontroller:
                if time.time() - bas > CI_YOK_SURESI:
                    return "yok", []
                continue
            sonuc, kalanlar = ci_degerlendir(kontroller)
            if sonuc != "bekliyor":
                return sonuc, kalanlar
            if time.time() - bas > self.ayar.ci_bekle * 60:
                return "zaman", []

    def ci_logu(self, repo: str, dal: str) -> str:
        try:
            calismalar = gh_json(["run", "list", "-R", repo, "--branch", dal, "--limit", "10",
                                  "--json", "databaseId,conclusion"])
            for c in calismalar:
                if c.get("conclusion") == "failure":
                    log = calistir(["gh", "run", "view", str(c["databaseId"]), "-R", repo, "--log-failed"],
                                   zaman=120, kontrol=False)
                    return log[-8000:]
        except Hata as e:
            gunluge_yaz(f"CI kaydı alınamadı: {e}")
        return ""

    def issue_kapandi_mi(self, repo: str, no: int, sonuc: str) -> None:
        try:
            durum = gh_json(["issue", "view", str(no), "-R", repo, "--json", "state"]).get("state")
            if durum == "OPEN":
                calistir(["gh", "issue", "close", str(no), "-R", repo, "--comment",
                          f"🤖 Otopilot: {sonuc}."], zaman=60)
        except Hata as e:
            gunluge_yaz(f"issue kapatılamadı: {e}")

    def basarisiz(self, repo, no, baslik, neden, ozet) -> None:
        etiket = "oto-basarisiz"
        try:
            calistir(["gh", "label", "create", etiket, "-R", repo, "--color", "B60205", "--force",
                      "--description", "Otopilot yapamadı; tekrar denemesi için bu etiketi kaldırın"], zaman=60)
            calistir(["gh", "issue", "edit", str(no), "-R", repo, "--add-label", etiket], zaman=60)
            yorum = (f"🤖 Otopilot bu issue'yu tamamlayamadı: {neden}\n\n"
                     + (f"Claude'un son mesajı:\n\n> " + kisalt(ozet, 1500).replace("\n", "\n> ") + "\n\n" if ozet else "")
                     + f"Tekrar denemesi için `{etiket}` etiketini kaldırın.")
            calistir(["gh", "issue", "comment", str(no), "-R", repo, "--body", yorum], zaman=60)
        except Hata as e:
            gunluge_yaz(f"başarısız etiketi eklenemedi: {e}")
        self.gecmise_yaz(repo, no, baslik, False, kisalt(neden, 80))
        self.tg(f"❌ {repo.split('/')[-1]}#{no} {kisalt(baslik, 70)}\n{kisalt(neden, 600)}\n"
                f"Issue'ya \"{etiket}\" etiketi kondu; sıradakine geçiyorum.")
        self.ardisik_hata()


def surec_oldur(p: subprocess.Popen) -> None:
    if p.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            os.killpg(p.pid, signal.SIGTERM)
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
    except (OSError, ProcessLookupError):
        p.kill()
    p.wait()


# ── kurulum ──────────────────────────────────────────────────────────────────

def kontrol(ayar: Ayar) -> bool:
    tamam = True

    def satir(ok, metin, cozum=""):
        nonlocal tamam
        tamam = tamam and ok
        print(("  ✓ " if ok else "  ✗ ") + metin + ("" if ok or not cozum else f"\n      → {cozum}"))

    print("Otopilot kontrolü")
    satir(sys.version_info >= (3, 9), f"Python {sys.version.split()[0]}", "Python 3.9 ya da üstü gerekli")
    satir(bool(shutil.which("git")), "git", "https://git-scm.com/downloads")
    eposta = subprocess.run(["git", "config", "--global", "user.email"], capture_output=True, text=True).stdout.strip() \
        if shutil.which("git") else ""
    satir(bool(eposta), f"git kimliği {eposta}", 'git config --global user.name "Ad" && git config --global user.email "e@posta"')
    gh = shutil.which("gh")
    satir(bool(gh), "gh (GitHub CLI)", "https://cli.github.com → kurduktan sonra: gh auth login")
    if gh:
        p = subprocess.run(["gh", "auth", "status"], capture_output=True, text=True)
        satir(p.returncode == 0, "gh girişi yapılmış", "gh auth login")
    satir(bool(shutil.which("claude")), "claude (Claude Code)",
          "https://docs.claude.com/claude-code → kurduktan sonra bir kez `claude` yazıp giriş yapın")
    satir(bool(ayar.token), "TELEGRAM_BOT_TOKEN (.env)", "README §7.1: @BotFather'dan token alıp .env'e yazın")
    satir(bool(ayar.chat), "TELEGRAM_CHAT_ID (.env)", "Botunuza /start yazın, verdiği ID'yi .env'e yazın")
    satir(YEREL.is_dir(), "local-files klasörü", "Bu betiği n8n-local deposunun içinden çalıştırın")
    print(f"  · teslim: {'PR + merge' if ayar.mod == 'pr' else 'doğrudan commit'} · kota: 5 saatte {ayar.pencere_max}, "
          f"günde {ayar.gunluk_max} oturum · klonlar: {ayar.klasor}")
    print("  · n8n'de workflow 05 (Telegram botu) yayında olmalı; /oto komutlarını o iletir.")
    return tamam


SERVIS_ADI = "com.n8nlocal.otopilot"


def servis_kur() -> None:
    betik = str(Path(__file__).resolve())
    yol = os.pathsep.join(dict.fromkeys(
        [str(Path(shutil.which(x)).parent) for x in ("claude", "gh", "git", "node") if shutil.which(x)]
        + os.environ.get("PATH", "").split(os.pathsep)))
    if sys.platform == "darwin":
        plist = Path.home() / "Library/LaunchAgents" / f"{SERVIS_ADI}.plist"
        plist.parent.mkdir(parents=True, exist_ok=True)
        esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;")
        plist.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{SERVIS_ADI}</string>
  <key>ProgramArguments</key><array><string>{esc(sys.executable)}</string><string>{esc(betik)}</string></array>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>{esc(yol)}</string>
    <key>PYTHONUNBUFFERED</key><string>1</string></dict>
  <key>WorkingDirectory</key><string>{esc(str(KOK))}</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>StandardOutPath</key><string>{esc(str(YEREL / 'otopilot-servis.log'))}</string>
  <key>StandardErrorPath</key><string>{esc(str(YEREL / 'otopilot-servis.log'))}</string>
</dict></plist>
""", encoding="utf-8")
        subprocess.run(["launchctl", "unload", str(plist)], capture_output=True)
        subprocess.run(["launchctl", "load", "-w", str(plist)], check=True)
        print(f"✓ Servis kuruldu ve başlatıldı (launchd: {plist}). Mac açıldığında kendiliğinden başlar.")
    elif sys.platform.startswith("linux"):
        birim = Path.home() / ".config/systemd/user/otopilot.service"
        birim.parent.mkdir(parents=True, exist_ok=True)
        birim.write_text(f"""[Unit]
Description=n8n-local otopilot (Claude Code issue döngüsü)
After=network-online.target

[Service]
ExecStart="{sys.executable}" "{betik}"
WorkingDirectory={KOK}
Environment="PATH={yol}" "PYTHONUNBUFFERED=1"
Restart=always
RestartSec=30

[Install]
WantedBy=default.target
""", encoding="utf-8")
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
        subprocess.run(["systemctl", "--user", "enable", "--now", "otopilot.service"], check=True)
        subprocess.run(["systemctl", "--user", "restart", "otopilot.service"], check=True)
        print("✓ Servis kuruldu ve başlatıldı (systemd --user otopilot). Oturum kapalıyken de çalışsın "
              "isterseniz bir kez: loginctl enable-linger $USER")
    elif os.name == "nt":
        pyw = Path(sys.executable).with_name("pythonw.exe")
        calistirici = str(pyw if pyw.exists() else Path(sys.executable))
        subprocess.run(["schtasks", "/Create", "/F", "/SC", "ONLOGON", "/RL", "LIMITED", "/TN", "n8n-otopilot",
                        "/TR", f'"{calistirici}" "{betik}"'], check=True)
        subprocess.run(["schtasks", "/Run", "/TN", "n8n-otopilot"], check=True)
        print("✓ Görev Zamanlayıcı'ya eklendi ve başlatıldı (n8n-otopilot). Windows'a girişte kendiliğinden başlar.")
    else:
        raise SystemExit("Bu işletim sistemi için servis kurulumu yok; `python3 araclar/otopilot.py` ile elle çalıştırın.")


def servis_kaldir() -> None:
    if sys.platform == "darwin":
        plist = Path.home() / "Library/LaunchAgents" / f"{SERVIS_ADI}.plist"
        subprocess.run(["launchctl", "unload", "-w", str(plist)], capture_output=True)
        plist.unlink(missing_ok=True)
    elif sys.platform.startswith("linux"):
        subprocess.run(["systemctl", "--user", "disable", "--now", "otopilot.service"], capture_output=True)
        (Path.home() / ".config/systemd/user/otopilot.service").unlink(missing_ok=True)
    elif os.name == "nt":
        subprocess.run(["schtasks", "/End", "/TN", "n8n-otopilot"], capture_output=True)
        subprocess.run(["schtasks", "/Delete", "/F", "/TN", "n8n-otopilot"], capture_output=True)
    print("✓ Otopilot servisi kaldırıldı.")


def main() -> int:
    ap = argparse.ArgumentParser(description="Telegram'dan seçilen deponun issue'larını Claude Code ile sırayla yapar")
    ap.add_argument("--kur", action="store_true", help="kontrol et, açılışta başlayan servis olarak kur ve başlat")
    ap.add_argument("--kaldir", action="store_true", help="servisi kaldır")
    ap.add_argument("--kontrol", action="store_true", help="yalnızca gereksinimleri kontrol et")
    ap.add_argument("--depo", help="Telegram'sız başlat: bu depoda çalış (ör. ben/web-app)")
    ap.add_argument("--tek", action="store_true", help="tek bir issue yap ve çık (deneme için)")
    args = ap.parse_args()
    ayar = Ayar()
    if args.kaldir:
        servis_kaldir()
        return 0
    if args.kontrol or args.kur:
        ok = kontrol(ayar)
        if not args.kur:
            return 0 if ok else 1
        if not ok:
            print("\nÖnce ✗ olanları giderin, sonra yeniden: python3 araclar/otopilot.py --kur")
            return 1
        subprocess.run(["gh", "auth", "setup-git"], capture_output=True)  # git push gh'nin girişini kullansın
        servis_kur()
        print("Telegram'da botunuza /oto yazın ve depoyu seçin. Kayıt: local-files/otopilot.log")
        return 0

    kilit = kilit_al(KILIT)
    if not kilit:
        print("Otopilot zaten çalışıyor (local-files/.otopilot.lock).")
        return 0
    o = Otopilot(ayar)
    if args.depo:
        o.durum.update({"aktif": o.depo_coz(args.depo), "duraklatildi": None, "ardisik_hata": 0})
    o.dongu(tek=args.tek)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
