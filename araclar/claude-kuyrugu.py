#!/usr/bin/env python3
"""İş kuyruğundaki (workflow 28) işleri Claude Code ile MADDE MADDE çalıştırır.

Artık araclar/ajan-kuyrugu.py'nin ince bir sarmalayıcısıdır: aynı bayraklar,
aynı eski davranış — her madde yalnızca Claude'a gider, proje klasöründe yeni
ve kısa bir `claude -p` oturumunda yalnızca kendi kartıyla çalışır; sonuç
n8n'e bildirilir. Kullanım limiti dolarsa madde geri sıraya konur; `--surekli`
ile çalıştırıcı bekler ve kaldığı yerden devam eder. Git dalı, test ve
inceleme yalnızca `--inceleme` verilirse yapılır.

Türe göre ajan seçimi (Codex, Antigravity, OpenCode, LiteLLM), testler ve inceleme
için yeni giriş noktası: python3 araclar/ajan-kuyrugu.py

Yalnızca Python standart kütüphanesi gerekir. Claude Code kurulu ve giriş
yapılmış olmalı (`claude` komutu çalışmalı).

Örnekler:
    python3 araclar/claude-kuyrugu.py --liste
    python3 araclar/claude-kuyrugu.py --kok ~/projeler            # plan modu
    python3 araclar/claude-kuyrugu.py --kok ~/projeler --yaz      # değişiklik yapar
    python3 araclar/claude-kuyrugu.py --kok ~/projeler --yaz --surekli   # limitte bekle, devam et

projeler.json:  {"web-app": "/Users/ben/kod/web-app", "api": "D:/kod/api"}
"""

import importlib.util
import sys
from pathlib import Path


def main(argv=None) -> int:
    yol = Path(__file__).resolve().parent / "ajan-kuyrugu.py"
    spec = importlib.util.spec_from_file_location("ajan_kuyrugu", yol)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul.main(["--eski", *(sys.argv[1:] if argv is None else argv)])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
