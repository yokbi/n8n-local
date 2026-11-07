#!/usr/bin/env python3
"""LiteLLM (OpenAI uyumlu) istemcisi — yalnızca Python standart kütüphanesi.

    from model_istemci import chat
    cevap = chat("yerel-hizli", [{"role": "user", "content": "Bunu özetle: …"}])
    print(cevap["metin"])

Elle denemek:
    python3 araclar/model_istemci.py yerel-hizli "Merhaba, bir cümleyle kendini tanıt"

Adres ve anahtar .env'den (LITELLM_URL, LITELLM_ANAHTARI) ya da ortam
değişkenlerinden okunur. 429 (istek sınırı) alınırsa bir kez bekleyip yeniden
denenir; LiteLLM'e hiç ulaşılamazsa (kapalı) istek doğrudan Ollama'ya
(MODEL_OLLAMA_URL, /api/chat) gider: takma ad yerel bir modele eşlenir.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Optional

KOK = Path(__file__).resolve().parent.parent

VARSAYILAN_LITELLM = "http://127.0.0.1:4000/v1"
VARSAYILAN_OLLAMA = "http://127.0.0.1:11434"

# LiteLLM kapalıyken takma adın düşeceği yerel model (config.yaml'daki zincirin sonu).
OLLAMA_ESLEME = {
    "yerel-hizli": "hizli",
    "gemini-hizli": "hizli",
    "yerel-kod": "kod",
    "nvidia-kod": "kod",
}


class ModelHatasi(Exception):
    def __init__(self, mesaj: str, limit: bool = False, bekle: Optional[float] = None):
        super().__init__(mesaj)
        self.limit = limit
        self.bekle = bekle  # sağlayıcının söylediği bekleme (sn), biliniyorsa


def _env_dosyasi(yol: Path) -> dict:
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


def ayarlar() -> dict:
    """.env + ortam değişkenleri (ortam önceliklidir)."""
    return {**_env_dosyasi(KOK / ".env"), **os.environ}


def ollama_modeli(takma_ad: str, e: Optional[dict] = None) -> str:
    e = ayarlar() if e is None else e
    tur = OLLAMA_ESLEME.get(takma_ad)
    if tur == "kod":
        return str(e.get("YEREL_KOD_MODEL") or "qwen2.5-coder:7b")
    if tur == "hizli":
        return str(e.get("YEREL_HIZLI_MODEL") or e.get("OLLAMA_MODEL") or "qwen2.5:3b")
    return takma_ad  # bilinmeyen ad: doğrudan Ollama model adı sayılır


def _post(url: str, govde: dict, basliklar: dict, zaman_asimi: float):
    req = urllib.request.Request(url, data=json.dumps(govde).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "model-istemci/1",
                                          **basliklar})
    with urllib.request.urlopen(req, timeout=zaman_asimi) as r:
        return json.loads(r.read().decode("utf-8") or "{}"), dict(r.headers)


def _ulasilamadi(e: Exception) -> bool:
    """Sunucu hiç yok (bağlantı reddedildi, ad çözülemedi) — zaman aşımı değil."""
    if isinstance(e, urllib.error.HTTPError):
        return False
    neden = getattr(e, "reason", e)
    if isinstance(neden, (socket.timeout, TimeoutError)):
        return False
    return isinstance(neden, (ConnectionError, socket.gaierror, OSError))


def _bekleme(e: urllib.error.HTTPError) -> Optional[float]:
    try:
        return max(0.0, float(e.headers.get("Retry-After")))
    except (TypeError, ValueError, AttributeError):
        return None


def chat(takma_ad: str, mesajlar: list, *, url: Optional[str] = None, anahtar: Optional[str] = None,
         zaman_asimi: float = 300, sicaklik: Optional[float] = None, max_token: Optional[int] = None,
         ollama_url: Optional[str] = None, ollama_yedek: bool = True,
         uyu: Callable[[float], None] = time.sleep) -> dict:
    """Takma ada sohbet isteği. Dönüş: {metin, model, kaynak ("litellm"|"ollama"), maliyet}.
    Hata: ModelHatasi (limit=True ise 429 tekrar denemede de sürdü)."""
    e = ayarlar()
    url = (url or e.get("LITELLM_URL") or VARSAYILAN_LITELLM).rstrip("/")
    anahtar = e.get("LITELLM_ANAHTARI", "") if anahtar is None else anahtar
    govde = {"model": takma_ad, "messages": mesajlar}
    if sicaklik is not None:
        govde["temperature"] = sicaklik
    if max_token is not None:
        govde["max_tokens"] = max_token
    basliklar = {"Authorization": "Bearer " + anahtar} if anahtar else {}
    for deneme in (1, 2):
        try:
            cevap, h = _post(url + "/chat/completions", govde, basliklar, zaman_asimi)
            break
        except urllib.error.HTTPError as hata:
            metin = hata.read().decode("utf-8", "replace")[:500]
            if hata.code == 429:
                bekle = _bekleme(hata)
                if deneme == 1:
                    uyu(min(bekle if bekle is not None else 2.0, 30.0))
                    continue
                raise ModelHatasi(f"{takma_ad}: istek sınırı (429) — {metin}", limit=True, bekle=bekle)
            if hata.code == 401:
                raise ModelHatasi(f"LiteLLM anahtarı geçersiz (401): LITELLM_ANAHTARI .env'dekiyle aynı olmalı. {metin}")
            raise ModelHatasi(f"LiteLLM HTTP {hata.code} ({takma_ad}): {metin}")
        except (urllib.error.URLError, OSError) as hata:
            if ollama_yedek and _ulasilamadi(hata):
                return _ollama(takma_ad, mesajlar, ollama_url or e.get("MODEL_OLLAMA_URL") or VARSAYILAN_OLLAMA,
                               zaman_asimi, sicaklik, e)
            raise ModelHatasi(f"LiteLLM'e ulaşılamadı ({url}): {getattr(hata, 'reason', hata)}")
    try:
        metin = cevap["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        raise ModelHatasi(f"LiteLLM cevabı anlaşılamadı: {json.dumps(cevap)[:300]}")
    try:
        maliyet = float(h.get("x-litellm-response-cost") or h.get("X-Litellm-Response-Cost") or 0)
    except ValueError:
        maliyet = 0.0
    return {"metin": metin, "model": cevap.get("model") or takma_ad, "kaynak": "litellm", "maliyet": maliyet}


def _ollama(takma_ad, mesajlar, ollama_url, zaman_asimi, sicaklik, e) -> dict:
    model = ollama_modeli(takma_ad, e)
    govde = {"model": model, "messages": mesajlar, "stream": False}
    if sicaklik is not None:
        govde["options"] = {"temperature": sicaklik}
    try:
        cevap, _ = _post(ollama_url.rstrip("/") + "/api/chat", govde, {}, zaman_asimi)
    except urllib.error.HTTPError as hata:
        raise ModelHatasi(f"LiteLLM kapalı; Ollama da HTTP {hata.code} verdi ({model}): "
                          f"{hata.read().decode('utf-8', 'replace')[:300]}")
    except (urllib.error.URLError, OSError) as hata:
        raise ModelHatasi(f"LiteLLM de Ollama da kapalı ({ollama_url}): {getattr(hata, 'reason', hata)}")
    metin = str(((cevap.get("message") or {}).get("content")) or "")
    return {"metin": metin, "model": model, "kaynak": "ollama", "maliyet": 0.0}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2:
        print("Kullanım: python3 araclar/model_istemci.py <takma-ad> \"soru\"\n"
              "Takma adlar: yerel-hizli, yerel-kod, nvidia-kod, gemini-hizli")
        return 2
    try:
        c = chat(argv[0], [{"role": "user", "content": " ".join(argv[1:])}])
    except ModelHatasi as e:
        print(f"Hata: {e}", file=sys.stderr)
        return 1
    print(c["metin"])
    print(f"\n[{c['kaynak']} · {c['model']}]", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
