#!/usr/bin/env python3
"""İş kuyruğundaki (workflow 28) işleri Claude Code ile MADDE MADDE çalıştırır.

Büyük bir iş tek oturumda verilince bağlam büyür ve token biter. Burada her
madde, ilgili proje klasöründe YENİ ve kısa bir `claude -p` oturumunda yalnızca
kendi kartıyla (o madde + önceki maddelerin kısa özetleri) çalışır. Sonuç
(özet, maliyet, tur sayısı) n8n'e bildirilir, Telegram'a düşer ve sıradaki
maddeye geçilir. Kullanım limiti dolarsa madde geri sıraya konur; `--surekli`
ile çalıştırıcı bekler ve kaldığı yerden devam eder.

Yalnızca Python standart kütüphanesi gerekir. Claude Code kurulu ve giriş
yapılmış olmalı (`claude` komutu çalışmalı).

Örnekler:
    python3 araclar/claude-kuyrugu.py --liste
    python3 araclar/claude-kuyrugu.py --kok ~/projeler            # plan modu
    python3 araclar/claude-kuyrugu.py --kok ~/projeler --yaz      # değişiklik yapar
    python3 araclar/claude-kuyrugu.py --kok ~/projeler --yaz --surekli   # limitte bekle, devam et

projeler.json:  {"web-app": "/Users/ben/kod/web-app", "api": "D:/kod/api"}
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional


def istek(n8n: str, anahtar: str, govde: dict) -> dict:
    """POST /webhook/kuyruk and return the JSON answer."""
    req = urllib.request.Request(
        n8n.rstrip("/") + "/webhook/kuyruk",
        data=json.dumps(govde).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "claude-kuyrugu/1",
                 **({"x-webhook-anahtari": anahtar} if anahtar else {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        govde_metni = e.read().decode("utf-8", "replace")[:300]
        if e.code == 404:
            raise SystemExit("n8n'de /webhook/kuyruk yok: workflow 28 içe aktarılıp Active yapıldı mı?")
        if e.code == 401:
            raise SystemExit("Yetkisiz: --anahtar (ya da WEBHOOK_ANAHTARI) .env'deki ile aynı olmalı.")
        raise SystemExit(f"n8n HTTP {e.code}: {govde_metni}")
    except urllib.error.URLError as e:
        raise SystemExit(f"n8n'e ulaşılamadı ({n8n}): {e.reason}. n8n çalışıyor mu?")


def klasor_bul(proje: str, args) -> Optional[Path]:
    if args.projeler:
        harita = json.loads(Path(args.projeler).expanduser().read_text(encoding="utf-8"))
        if proje in harita:
            return Path(harita[proje]).expanduser()
    if proje and args.kok:
        aday = Path(args.kok).expanduser() / proje
        if aday.is_dir():
            return aday
    if not proje and args.varsayilan:
        return Path(args.varsayilan).expanduser()
    return None


# Otopilot (araclar/otopilot.py) ile ortak kilit: aynı anda tek Claude oturumu
# çalışsın, kullanım limiti iki yerden birden tüketilmesin.
CLAUDE_KILIDI = Path(__file__).resolve().parent.parent / "local-files" / ".claude-oturum.lock"


def claude_kilidi_al():
    """Kilit boşalana dek bekler; süreç kapanınca kilit kendiliğinden bırakılır."""
    CLAUDE_KILIDI.parent.mkdir(parents=True, exist_ok=True)
    uyarildi = False
    while True:
        f = open(CLAUDE_KILIDI, "a+")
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
            if not uyarildi:
                print("  … başka bir Claude oturumu (otopilot) çalışıyor, bitmesi bekleniyor")
                uyarildi = True
            time.sleep(15)


# Claude Code'un kullanım/oran limiti mesajları (sürüme göre değişebilir).
LIMIT = re.compile(r"usage limit|limit reached|rate.?limit|hit your (usage )?limit|too many requests|quota|overloaded|\b429\b", re.I)


def claude_calistir(kart: str, klasor: Path, args) -> dict:
    claude = shutil.which("claude")
    if not claude:
        return {"basarili": False, "ozet": "Bu bilgisayarda `claude` komutu bulunamadı (Claude Code kurulu mu?)."}
    komut = [claude, "-p", "--output-format", "json", "--max-turns", str(args.max_tur),
             "--permission-mode", "acceptEdits" if args.yaz else "plan"]
    if args.model:
        komut += ["--model", args.model]
    # Kart stdin'den verilir: Windows'ta .cmd betiğine çok satırlı argüman geçirmek güvenilir değil.
    kilit = claude_kilidi_al()
    try:
        p = subprocess.run(komut, input=kart, cwd=str(klasor), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=args.zaman_asimi * 60)
    except subprocess.TimeoutExpired:
        return {"basarili": False, "ozet": f"{args.zaman_asimi} dakikada bitmedi, durduruldu."}
    finally:
        kilit.close()
    try:
        cikti = json.loads(p.stdout)
    except ValueError:
        hata = (p.stderr or p.stdout or "").strip()[-1500:]
        return {"basarili": False, "limit": bool(LIMIT.search(hata)), "ozet": f"claude çıkış kodu {p.returncode}: {hata}"}
    ozet = str(cikti.get("result") or cikti.get("subtype") or "").strip()
    hatali = p.returncode != 0 or bool(cikti.get("is_error"))
    if hatali and LIMIT.search(ozet + " " + (p.stderr or "")):
        return {"basarili": False, "limit": True, "ozet": ozet[-500:]}
    if not args.yaz:
        ozet = "(plan modu — dosyalara dokunulmadı)\n" + ozet
    return {
        "basarili": not hatali,
        "ozet": ozet[-4000:],
        "maliyet": cikti.get("total_cost_usd") or 0,
        "tur": cikti.get("num_turns") or 0,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="n8n iş kuyruğundaki kartları Claude Code ile çalıştırır")
    ap.add_argument("--n8n", default=os.environ.get("N8N_ADRESI", "http://localhost:5678"))
    ap.add_argument("--anahtar", default=os.environ.get("WEBHOOK_ANAHTARI", ""),
                    help="n8n .env içindeki WEBHOOK_ANAHTARI (boşsa ortam değişkeni)")
    ap.add_argument("--kok", help="Projelerin bulunduğu klasör: <kok>/<proje adı>")
    ap.add_argument("--projeler", help="Proje adı → klasör eşlemesi (JSON dosyası)")
    ap.add_argument("--varsayilan", help="Projesi belirtilmemiş işler için klasör")
    ap.add_argument("--proje", default="", help="Yalnızca bu projenin işlerini al")
    ap.add_argument("--yaz", action="store_true",
                    help="Claude dosyaları değiştirebilsin (acceptEdits). Yoksa plan modu: yalnızca okur ve plan yazar")
    ap.add_argument("--max-tur", type=int, default=30, help="Bir işte en fazla kaç tur (varsayılan 30)")
    ap.add_argument("--model", default="", help="Claude modeli, ör. sonnet (boşsa Claude Code varsayılanı)")
    ap.add_argument("--zaman-asimi", type=int, default=45, help="Bir iş için dakika sınırı (varsayılan 45)")
    ap.add_argument("--surekli", type=int, nargs="?", const=300, default=0, metavar="SANIYE",
                    help="Kuyruk boşalınca çıkma; SANIYE'de bir (varsayılan 300) tekrar bak")
    ap.add_argument("--limit-bekle", type=int, default=1800, metavar="SANIYE",
                    help="--surekli ile: kullanım limiti dolunca kaç saniye beklensin (varsayılan 1800)")
    ap.add_argument("--liste", action="store_true", help="Yalnızca kuyruğu göster")
    args = ap.parse_args()

    if args.liste:
        for x in istek(args.n8n, args.anahtar, {"islem": "liste"}).get("isler", []):
            print(f"#{x['id']:<4} {x['durum']:<10} {x.get('ilerleme') or '':<5} {x.get('proje') or '-':<14} {x.get('baslik', '')}")
        return 0

    if args.yaz:
        print("⚠️  --yaz: Claude proje klasörlerindeki dosyaları değiştirebilir. Değişiklikleri git ile gözden geçirin.")
    islenen = 0
    while True:
        cevap = istek(args.n8n, args.anahtar, {"islem": "al", "proje": args.proje})
        is_ = cevap.get("is")
        if not is_:
            if not args.surekli:
                print(f"Kuyruk boş. İşlenen: {islenen}")
                return 0
            time.sleep(args.surekli)
            continue
        print(f"▶ #{is_['id']} [{is_.get('proje') or '-'}] {is_.get('baslik', '')}")
        klasor = klasor_bul(is_.get("proje") or "", args)
        if not klasor or not klasor.is_dir():
            sonuc = {"basarili": False, "ozet": f"Proje klasörü bulunamadı: '{is_.get('proje')}'. "
                                                 "Çalıştırıcıya --kok, --projeler ya da --varsayilan verin."}
        else:
            sonuc = claude_calistir(is_["kart"], klasor, args)
        istek(args.n8n, args.anahtar, {"islem": "sonuc", "id": is_["id"], "madde": is_.get("madde", 0), **sonuc})
        if sonuc.get("limit"):
            print("  ⏸ Kullanım limiti doldu; madde geri sıraya kondu.")
            if not args.surekli:
                print(f"Daha sonra yeniden çalıştırın (işlenen: {islenen}). --surekli ile kendisi bekler.")
                return 0
            time.sleep(args.limit_bekle)
            continue
        son_satir = (sonuc["ozet"].strip().splitlines() or [""])[-1]
        print(("  ✓ " if sonuc["basarili"] else "  ✗ ") + son_satir[:200])
        islenen += 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
