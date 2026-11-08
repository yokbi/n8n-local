"""Sahte ajan komutlarının ortak davranışı (testler/ajan_testleri.py).

Davranış ortam değişkeniyle seçilir: SAHTE_CLAUDE, SAHTE_CODEX, SAHTE_ANTIGRAVITY,
SAHTE_OPENCODE. (Antigravity'nin komutu `agy`; istemi stdin'den değil -p'nin değerinden alır.) Değer ';' ile ayrılmış bir sıra olabilir: n. çağrı n. kipi
kullanır (liste biterse sonuncusu). Her çağrı SAHTE_KAYIT/cagrilar.jsonl'e yazılır.

Kipler:
  basari       — dosyaya dokunmadan "tamam" der
  yaz          — <ad>-<n>.txt dosyası ekler
  duzeltir     — duzeltildi.txt ekler (sahte test bunu arar)
  buyuk        — 60 KB'lık buyuk.txt ve kucuk.txt ekler
  limit        — kullanım limiti mesajı (SAHTE_LIMIT_MESAJ), çıkış kodu 1
  girissiz     — "Please run /login", çıkış kodu 1
  bozuk        — JSON olmayan çıktı (çıkış kodu 0)
  onay|duzelt|reddet — inceleme kararı (katı JSON, kod çitiyle)
  bozuk-karar  — inceleme cevabı ama JSON değil
"""

import json
import os
import sys


def _cagri_sayisi(kayit, ad):
    try:
        with open(os.path.join(kayit, "cagrilar.jsonl"), encoding="utf-8") as f:
            return sum(1 for s in f if json.loads(s).get("ad") == ad)
    except OSError:
        return 0


def calis(ad):
    argv = sys.argv[1:]
    kart = sys.stdin.read() if not sys.stdin.isatty() else ""
    if ad == "opencode" and argv and not kart.strip():
        kart = argv[-1]  # eski biçim: mesaj argüman olarak
    if ad == "antigravity" and "-p" in argv[:-1]:
        kart = argv[argv.index("-p") + 1]
    kayit = os.environ.get("SAHTE_KAYIT", "")
    n = _cagri_sayisi(kayit, ad) if kayit else 0
    kipler = (os.environ.get("SAHTE_" + ad.upper()) or "basari").split(";")
    kip = kipler[min(n, len(kipler) - 1)].strip()
    if kayit:
        with open(os.path.join(kayit, "cagrilar.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"ad": ad, "argv": argv, "kart": kart, "cwd": os.getcwd(), "kip": kip},
                               ensure_ascii=False) + "\n")

    def cikti(metin, hata=False, kod=0):
        if ad == "claude":
            print(json.dumps({"type": "result", "subtype": "error_during_execution" if hata else "success",
                              "is_error": hata, "result": metin, "total_cost_usd": 0.25, "num_turns": 4}))
        elif ad == "antigravity":
            print(json.dumps({"status": "SUCCESS", "response": metin, "num_turns": 2} if not hata else
                             {"status": "ERROR", "response": "", "error": metin}))
        else:
            print(metin, file=sys.stderr if hata else sys.stdout)
        sys.exit(kod)

    def yaz(dosya, icerik):
        with open(dosya, "w", encoding="utf-8") as f:
            f.write(icerik)

    if kip == "limit":
        cikti(os.environ.get("SAHTE_LIMIT_MESAJ") or "You've hit your usage limit", True, 1)
    if kip == "girissiz":
        cikti("Invalid API key · Please run /login", True, 1)
    if kip == "bozuk":
        print("bu JSON değil {{{")
        sys.exit(0)
    if kip in ("onay", "duzelt", "reddet"):
        notlar = [] if kip == "onay" else ["a.txt:1 — eksik kontrol"]
        cikti("İnceledim.\n```json\n" + json.dumps({"karar": kip, "ozet": f"sahte {ad}: {kip}", "notlar": notlar},
                                                  ensure_ascii=False) + "\n```")
    if kip == "bozuk-karar":
        cikti("Bence gayet iyi görünüyor, onaylıyorum sanırım.")
    if kip == "yaz":
        yaz(f"{ad}-{n + 1}.txt", (kart.strip().splitlines() or [""])[0] + "\n")
        cikti(f"{ad}-{n + 1}.txt eklendi.")
    if kip == "duzeltir":
        yaz("duzeltildi.txt", "ok\n")
        cikti("Testi düzelttim.")
    if kip == "buyuk":
        yaz("buyuk.txt", "".join(f"satır {i} " + "x" * 50 + "\n" for i in range(1100)))
        yaz("kucuk.txt", "küçük\n")
        cikti("Büyük değişiklik.")
    cikti(f"tamam: {ad} bitti")
