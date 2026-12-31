#!/usr/bin/env python3
"""Çoklu ajan çalıştırıcısı testleri — gerçek CLI, gerçek ağ ve gerçek n8n GEREKMEZ.

    python3 testler/ajan_testleri.py

Sahte claude / codex / agy (antigravity) / opencode / gh komutları (testler/sahte-ajanlar/)
PATH'in başına konur; LiteLLM yerine testler/sahte_litellm.py, n8n yerine
buradaki sahte /webhook/kuyruk sunucusu çalışır. Git işlemleri geçici
klasördeki gerçek depolarda (uzak depo = yerel bare depo) denenir.
"""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
KOK = Path(__file__).resolve().parent.parent
TESTLER = Path(__file__).resolve().parent
SAHTE_AJANLAR = TESTLER / "sahte-ajanlar"
sys.path.insert(0, str(KOK / "araclar"))
sys.path.insert(0, str(TESTLER))

import ajanlar as aj  # noqa: E402
import model_istemci as mi  # noqa: E402
import otopilot as op  # noqa: E402
from sahte_litellm import SahteModelSunucusu  # noqa: E402

_spec = importlib.util.spec_from_file_location("ajan_kuyrugu", KOK / "araclar" / "ajan-kuyrugu.py")
ak = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ak)

ANAHTAR = "gizli"


def kapali_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class SahteN8n:
    """POST /webhook/kuyruk: al / sonuc / komutlar / pr_sonuc / liste."""

    def __init__(self, isler=None, komutlar_yok=False):
        self.isler = list(isler or [])
        self.sonuclar, self.pr_sonuclari, self.komutlar, self.istekler = [], [], [], []
        self.komutlar_yok = komutlar_yok
        n8n = self

        class Isleyici(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _gonder(self, kod, veri):
                b = json.dumps(veri, ensure_ascii=False).encode("utf-8")
                self.send_response(kod)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_POST(self):
                g = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                n8n.istekler.append(g)
                if self.path != "/webhook/kuyruk":
                    return self._gonder(404, {})
                if self.headers.get("x-webhook-anahtari") != ANAHTAR:
                    return self._gonder(401, {"hata": "yetkisiz"})
                islem = g.get("islem")
                if islem == "al":
                    return self._gonder(200, {"is": n8n.isler.pop(0) if n8n.isler else None})
                if islem == "sonuc":
                    n8n.sonuclar.append(g)
                    return self._gonder(200, {"tamam": True})
                if islem == "komutlar":
                    if n8n.komutlar_yok:
                        return self._gonder(400, {"hata": "bilinmeyen islem"})
                    k, n8n.komutlar = n8n.komutlar, []
                    return self._gonder(200, {"komutlar": k})
                if islem == "pr_sonuc":
                    n8n.pr_sonuclari.append(g)
                    return self._gonder(200, {"tamam": True})
                if islem == "liste":
                    return self._gonder(200, {"isler": [{"id": 7, "durum": "bekliyor", "ilerleme": "0/2",
                                                         "proje": "web", "baslik": "Deneme", "tur": "kod"}]})
                return self._gonder(400, {"hata": "bilinmeyen islem"})

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Isleyici)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def durdur(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def madde(id_=7, no=1, tur="kod", proje="web", metin="README'ye kurulum bölümü ekle", **ek):
    is_ = {"id": id_, "madde": no, "proje": proje, "baslik": f"Deneme işi · {no}/2: {metin}",
           "kart": f"# İş #{id_} · madde {no}/2: {metin}\nProje: {proje}\n\n## Kurallar\n- Yalnızca bu maddeyi yap.",
           **ek}
    if tur is not None:
        is_["tur"] = tur
    return is_


TEST_BETIGI = r'''
import os, sys
kip = os.environ.get("SAHTE_TEST", "gecer")
print("test çıktısı " * 400)
if kip == "gecer" or (kip == "duzeltilince" and os.path.exists("duzeltildi.txt")):
    print("3 passed"); sys.exit(0)
print("FAILED test_ornek: beklenen 2, gelen 3"); sys.exit(1)
'''


@unittest.skipIf(os.name == "nt" or not shutil.which("git"), "testler git ve POSIX ister")
class Temel(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ajan-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.yerel = self.tmp / "local-files"
        self.kayit = self.tmp / "kayit"
        self.yerel.mkdir()
        self.kayit.mkdir()
        self.litellm = SahteModelSunucusu(cevap="kısa özet").baslat()
        self.addCleanup(self.litellm.durdur)
        env = {
            "PATH": f"{SAHTE_AJANLAR}{os.pathsep}{os.environ['PATH']}",
            "AJAN_YEREL": str(self.yerel), "SAHTE_KAYIT": str(self.kayit),
            "AJAN_KAPALI": "", "AJAN_PENCERE_MAX": "15", "AJAN_GUNLUK_MAX": "60",
            "LITELLM_URL": self.litellm.url, "LITELLM_ANAHTARI": "test-anahtar",
            "MODEL_OLLAMA_URL": f"http://127.0.0.1:{kapali_port()}",
            "YEREL_HIZLI_MODEL": "qwen-test:3b", "YEREL_KOD_MODEL": "coder-test:7b",
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
            "SAHTE_TEST": "gecer",
        }
        temizle = [k for k in os.environ if k.startswith("SAHTE_")]
        self.eski_env = {k: os.environ.get(k) for k in list(env) + temizle}
        for k in temizle:
            os.environ.pop(k, None)
        os.environ.update(env)
        self.addCleanup(self.env_geri)
        # proje deposu + yerel "uzak" depo
        self.origin = self.tmp / "origin.git"
        self.proje = self.tmp / "web"
        self.git_(["init", "-q", "--bare", "-b", "main", str(self.origin)], self.tmp)
        self.git_(["init", "-q", "-b", "main", str(self.proje)], self.tmp)
        (self.proje / "README.md").write_text("proje\n")
        for k in (["add", "-A"], ["commit", "-qm", "ilk"], ["remote", "add", "origin", str(self.origin)],
                  ["push", "-q", "origin", "main"]):
            self.git_(k, self.proje)
        (self.tmp / "test_et.py").write_text(TEST_BETIGI)
        self.test_komutu = f'"{sys.executable}" "{self.tmp / "test_et.py"}"'
        self.projeler = self.tmp / "projeler.json"
        self.projeler.write_text(json.dumps({"web": {"yol": str(self.proje), "test": self.test_komutu}}))
        self.n8n = None

    def env_geri(self):
        for k, v in self.eski_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def git_(self, args, cwd):
        return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout

    def ortam(self, **kv):
        for k, v in kv.items():
            os.environ[k] = v

    def calistir(self, isler, *ek, komutlar=None, komutlar_yok=False):
        self.n8n = SahteN8n(isler, komutlar_yok=komutlar_yok)
        self.addCleanup(self.n8n.durdur)
        if komutlar:
            self.n8n.komutlar = list(komutlar)
        cikti = io.StringIO()
        with contextlib.redirect_stdout(cikti):
            kod = ak.main(["--n8n", self.n8n.url, "--anahtar", ANAHTAR, "--projeler", str(self.projeler), *ek])
        self.cikti = cikti.getvalue()
        self.assertEqual(kod, 0, self.cikti)
        return self.n8n.sonuclar

    def cagrilar(self, ad=None):
        yol = self.kayit / "cagrilar.jsonl"
        if not yol.exists():
            return []
        c = [json.loads(s) for s in yol.read_text(encoding="utf-8").splitlines()]
        return [x for x in c if ad is None or x["ad"] == ad]

    def durum(self):
        return json.loads((self.yerel / "ajan-durum.json").read_text())

    def dallar(self, depo):
        return self.git_(["branch", "--format=%(refname:short)"], depo).split()


# ── yönlendirme ──────────────────────────────────────────────────────────────

class Yonlendirme(Temel):
    def test_her_tur_tablodaki_ilk_ajana_gider(self):
        beklenen = {"ozet": "litellm:yerel-hizli", "kucuk-kod": "opencode", "kod": "claude", "plan": "claude",
                    "arastirma": "antigravity", "magaza": "litellm:yerel-hizli"}
        isler = [madde(no=i + 1, tur=t) for i, t in enumerate(beklenen)]
        sonuclar = self.calistir(isler)
        self.assertEqual([s["ajan"] for s in sonuclar], list(beklenen.values()))
        self.assertEqual([s["tur"] for s in sonuclar], list(beklenen))
        self.assertTrue(all(s["yedege_gecildi"] is False for s in sonuclar))
        self.assertEqual([i["govde"]["model"] for i in self.litellm.istekler], ["yerel-hizli", "yerel-hizli"])
        self.assertEqual(self.litellm.istekler[0]["basliklar"].get("Authorization"), "Bearer test-anahtar")
        # plan ve araştırma türleri, kod olmayan türler: hep plan modu
        for c in self.cagrilar():
            self.assertNotIn("acceptEdits", c["argv"])
        plan = [c for c in self.cagrilar("claude")]
        self.assertIn("plan", plan[0]["argv"][plan[0]["argv"].index("--permission-mode") + 1])
        self.assertTrue(sonuclar[2]["ozet"].startswith("(plan modu"), "kod türü --yaz'sız plan modunda çalışır")
        self.assertFalse(sonuclar[3]["ozet"].startswith("(plan modu"), "plan türü zaten plandır, not eklenmez")
        # mağaza: taslak, her zaman kullanıcı onayı
        self.assertTrue(sonuclar[5]["kullanici_incelemesi"])
        self.assertIn("TASLAK", sonuclar[5]["ozet"])
        self.assertFalse(sonuclar[0]["kullanici_incelemesi"])
        oc = self.cagrilar("opencode")[0]
        self.assertEqual(oc["argv"][oc["argv"].index("--model") + 1], "ollama/kodcu:latest")
        self.assertIn("README'ye kurulum", oc["kart"], "opencode kartı stdin'den alır")
        self.assertNotIn("README'ye kurulum", " ".join(oc["argv"]))

    def test_tur_yok_gecersiz_ve_kurallar(self):
        (self.yerel / "turler.json").write_text(json.dumps(
            {"kurallar": [{"tur": "kucuk-kod", "kelimeler": ["README", "yazım hatası"]},
                          {"tur": "ozet", "kelimeler": ["log özeti"]}]}, ensure_ascii=False))
        sonuclar = self.calistir([madde(no=1, tur=None), madde(no=2, tur="uydurma"),
                                  madde(no=3, tur=None, metin="Giriş sayfasını yeniden yaz"),
                                  madde(no=4, tur="", metin="Dünkü log özeti çıkar"),
                                  madde(no=5, tur="KOD", metin="readme")])
        self.assertEqual([s["tur"] for s in sonuclar], ["kucuk-kod", "kod", "kod", "ozet", "kod"])
        self.assertEqual(sonuclar[0]["ajan"], "opencode")
        self.assertEqual(aj.tur_coz({"kart": "x"}), "kod", "eski kayıt: tur yok → kod")


# ── limit hafızası ───────────────────────────────────────────────────────────

class Limitler(Temel):
    def test_ilk_ajan_limitte_sonraki_ve_durum_dosyasi(self):
        sifirlanma = int(time.time()) + 3600
        self.ortam(SAHTE_CLAUDE="limit", SAHTE_LIMIT_MESAJ=f"Claude AI usage limit reached|{sifirlanma}")
        s = self.calistir([madde(tur="kod")])[0]
        self.assertEqual(s["ajan"], "codex")
        self.assertTrue(s["yedege_gecildi"])
        self.assertTrue(s["basarili"])
        d = self.durum()
        self.assertAlmostEqual(op.tarih_oku(d["claude"]["limit_bitis"]).timestamp(), sifirlanma + 180, delta=2)
        self.assertIn("usage limit", d["claude"]["son_hata"])
        self.assertTrue(d["codex"]["son_kullanim"])
        self.assertTrue(d["claude"]["kurulu"])
        # ikinci madde: claude hiç çağrılmadan atlanır
        self.calistir([madde(no=2, tur="kod")])
        self.assertEqual(len(self.cagrilar("claude")), 1)

    def test_limit_suresi_dolunca_ajan_yeniden_kullanilir(self):
        gecmis = op.iso(op.simdi() - timedelta(minutes=5))
        aj.json_yaz(self.yerel / "ajan-durum.json", {"claude": {"limit_bitis": gecmis, "son_hata": "x"}})
        s = self.calistir([madde(tur="kod")])[0]
        self.assertEqual(s["ajan"], "claude")
        self.assertFalse(s["yedege_gecildi"])
        self.assertIsNone(self.durum()["claude"]["limit_bitis"])

    def test_sifirlanma_okunamazsa_limit_bekle(self):
        self.ortam(SAHTE_CLAUDE="limit", SAHTE_LIMIT_MESAJ="usage limit reached")
        self.calistir([madde(tur="plan")], "--limit-bekle", "600")
        bitis = op.tarih_oku(self.durum()["claude"]["limit_bitis"])
        self.assertAlmostEqual(bitis.timestamp(), time.time() + 600, delta=10)

    def test_zincirin_hepsi_limitte_madde_geri_siraya(self):
        self.ortam(SAHTE_CLAUDE="limit", SAHTE_CODEX="limit", SAHTE_ANTIGRAVITY="limit",
                   SAHTE_LIMIT_MESAJ="429 too many requests, try again in 2 hours")
        sonuclar = self.calistir([madde(tur="kod"), madde(no=2, tur="kod")])
        self.assertEqual(len(sonuclar), 1, "limitte çalıştırıcı durur (--surekli yok)")
        self.assertTrue(sonuclar[0]["limit"])
        self.assertFalse(sonuclar[0]["basarili"])
        self.assertIn("geri sıraya", self.cikti)
        bitis = op.tarih_oku(self.durum()["codex"]["limit_bitis"])
        self.assertAlmostEqual(bitis.timestamp(), time.time() + 2 * 3600 + 180, delta=15)

    def test_litellm_429_ozet_geri_siraya(self):
        self.litellm.hata_429_modeller = {"yerel-hizli"}
        s = self.calistir([madde(tur="ozet")])[0]
        self.assertTrue(s["limit"])
        self.assertFalse(s["basarili"])
        self.assertFalse(s["yedege_gecildi"])
        self.assertIn("geri sıraya", self.cikti)
        self.assertTrue(self.durum()["litellm:yerel-hizli"]["limit_bitis"])
        self.assertEqual([i["govde"]["model"] for i in self.litellm.istekler], ["yerel-hizli"] * 2)

    def test_kurulu_olmayan_ve_giris_sorunu_atlanir(self):
        self.ortam(AJAN_KAPALI="opencode", SAHTE_CODEX="girissiz")
        s = self.calistir([madde(tur="kucuk-kod")])[0]
        self.assertEqual(s["ajan"], "antigravity")
        self.assertIn("Please run /login", self.durum()["codex"]["son_hata"])
        self.ortam(AJAN_KAPALI="claude,codex,antigravity")
        s = self.calistir([madde(no=2, tur="kod")])[0]
        self.assertFalse(s["basarili"])
        self.assertNotIn("limit", s)
        self.assertIn("kapalı", s["ozet"])

    def test_kendi_kotasi_dolan_ajan_atlanir(self):
        self.ortam(AJAN_PENCERE_MAX="1")
        aj.json_yaz(self.yerel / "otopilot-durum.json", {"oturumlar": [op.iso(op.simdi())]})
        s = self.calistir([madde(tur="kod")])[0]
        self.assertEqual(s["ajan"], "codex", "otopilotun Claude oturumları da sayılır")
        self.assertEqual(len(self.durum()["codex"]["oturumlar"]), 1)


# ── yazma modu: git, test, inceleme ─────────────────────────────────────────

class YazmaModu(Temel):
    def test_kirli_calisma_alani_reddedilir(self):
        (self.proje / "yarim.txt").write_text("commit edilmemiş\n")
        s = self.calistir([madde(tur="kod")], "--yaz")[0]
        self.assertFalse(s["basarili"])
        self.assertIn("temiz değil", s["ozet"])
        self.assertIn("yarim.txt", s["ozet"])
        self.assertEqual(self.cagrilar(), [], "ajan çalıştırılmamalı")
        self.assertEqual(self.dallar(self.proje), ["main"])
        self.assertEqual((self.proje / "yarim.txt").read_text(), "commit edilmemiş\n")

    def test_git_deposu_degilse_reddedilir(self):
        duz = self.tmp / "duz"
        duz.mkdir()
        self.projeler.write_text(json.dumps({"web": str(duz)}))
        s = self.calistir([madde(tur="kucuk-kod")], "--yaz")[0]
        self.assertIn("git deposu değil", s["ozet"])
        self.assertEqual(self.cagrilar(), [])

    def test_dal_yerel_commit_push_yok_ve_ikinci_madde_ayni_dal(self):
        self.ortam(SAHTE_CLAUDE="yaz", SAHTE_CODEX="onay")
        s = self.calistir([madde(no=1, tur="kod", kabul=["README'de kurulum var"])], "--yaz")[0]
        self.assertTrue(s["basarili"], s)
        self.assertEqual((s["ajan"], s["dal"], s["kullanici_incelemesi"]), ("claude", "oto/is-7", False))
        self.assertEqual(s["test"]["durum"], "gecti")
        self.assertEqual((s["inceleme"]["karar"], s["inceleme"]["inceleyen"], s["inceleme"]["kismi"]),
                         ("onay", "codex", False))
        self.assertAlmostEqual(s["maliyet"], 0.25)
        args = self.cagrilar("claude")[0]["argv"]
        self.assertEqual(args[args.index("--permission-mode") + 1], "acceptEdits")
        self.assertIn("oto/is-7", self.dallar(self.proje))
        self.assertEqual(self.git_(["rev-parse", "--abbrev-ref", "HEAD"], self.proje).strip(), "main",
                         "çalışma kopyası eski dala döner")
        self.assertFalse((self.proje / "claude-1.txt").exists())
        log = self.git_(["log", "--format=%s", "main..oto/is-7"], self.proje).splitlines()
        self.assertEqual(log, ["İş #7 madde 1: Deneme işi · 1/2: README'ye kurulum bölümü ekle (claude)"])
        self.assertEqual(self.git_(["branch", "-r"], self.proje).strip(), "origin/main")
        self.assertNotIn("oto/is-7", self.git_(["branch", "--list"], self.origin), "push yapılmamalı")
        # inceleme yalnızca diff + kart + kabul ölçütleri görür, plan modunda
        inc = self.cagrilar("codex")[0]
        self.assertIn("--sandbox", inc["argv"])
        self.assertEqual(inc["argv"][inc["argv"].index("--sandbox") + 1], "read-only")
        self.assertIn("+++ b/claude-1.txt", inc["kart"])
        self.assertIn("README'de kurulum var", inc["kart"])
        self.assertIn("1 file changed", inc["kart"])
        # ikinci madde aynı dalda, taban değişmez
        s2 = self.calistir([madde(no=2, tur="kod")], "--yaz")[0]
        self.assertTrue(s2["basarili"])
        self.assertEqual(len(self.git_(["log", "--format=%s", "main..oto/is-7"], self.proje).splitlines()), 2)
        self.assertIn("+++ b/claude-1.txt", self.cagrilar("codex")[1]["kart"], "diff dal tabanından")
        isler = json.loads((self.yerel / "ajan-isler.json").read_text())
        self.assertEqual(sorted(isler["7"]["maddeler"]), ["1", "2"])

    def test_degisiklik_yoksa_test_ve_inceleme_yok(self):
        s = self.calistir([madde(tur="kod")], "--yaz")[0]
        self.assertTrue(s["basarili"])
        self.assertIn("Hiçbir dosya değişmedi", s["ozet"])
        self.assertNotIn("inceleme", s)
        self.assertEqual(self.cagrilar("codex"), [])

    def test_ajan_basarisizsa_degisiklik_geri_alinir(self):
        self.ortam(SAHTE_CLAUDE="bozuk")
        s = self.calistir([madde(tur="kod")], "--yaz")[0]
        self.assertFalse(s["basarili"])
        self.assertEqual(self.git_(["status", "--porcelain"], self.proje), "")

    def test_test_iki_kez_kalinca_kod_turune_yukselir(self):
        self.ortam(SAHTE_TEST="duzeltilince", SAHTE_OPENCODE="yaz;yaz", SAHTE_CLAUDE="duzeltir", SAHTE_CODEX="onay")
        s = self.calistir([madde(tur="kucuk-kod")], "--yaz")[0]
        self.assertTrue(s["basarili"], s)
        self.assertEqual((s["tur"], s["ajan"]), ("kod", "claude"))
        self.assertIn("kucuk-kod → kod", s["ozet"])
        oc = self.cagrilar("opencode")
        self.assertEqual(len(oc), 2)
        self.assertIn("Testler kaldı", oc[1]["kart"])
        self.assertIn("FAILED test_ornek", oc[1]["kart"])
        self.assertLessEqual(len(oc[1]["kart"].split("Çıktının son kısmı:")[1].encode()), 2048 + 300,
                             "test çıktısının yalnızca son 2 KB'ı")
        self.assertIn("Yükseltildi", self.cagrilar("claude")[0]["kart"])
        self.assertEqual(s["inceleme"]["inceleyen"], "codex", "yazan ajanlar (opencode, claude) incelemez")
        self.assertEqual(s["test"]["durum"], "gecti")

    def test_yukseltme_de_kalirsa_kullanici_incelemesi(self):
        self.ortam(SAHTE_TEST="kalir", SAHTE_OPENCODE="yaz", SAHTE_CLAUDE="yaz")
        s = self.calistir([madde(tur="kucuk-kod")], "--yaz")[0]
        self.assertFalse(s["basarili"])
        self.assertTrue(s["kullanici_incelemesi"])
        self.assertEqual(s["test"]["durum"], "kaldi")
        self.assertEqual(self.cagrilar("codex"), [], "testi geçmeyen değişiklik incelemeye gitmez")
        self.assertIn("oto/is-7", self.dallar(self.proje))

    def test_kod_turunde_test_kalirsa_yukseltme_yok(self):
        self.ortam(SAHTE_TEST="kalir", SAHTE_CLAUDE="yaz")
        s = self.calistir([madde(tur="kod")], "--yaz")[0]
        self.assertTrue(s["kullanici_incelemesi"])
        self.assertEqual(len(self.cagrilar("claude")), 2, "bir kez geri verilir")
        self.assertEqual(s["tur"], "kod")

    def test_inceleme_duzelt_bir_tur_sonra_onay(self):
        self.ortam(SAHTE_CLAUDE="yaz;yaz", SAHTE_CODEX="duzelt;onay")
        s = self.calistir([madde(tur="kod")], "--yaz")[0]
        self.assertTrue(s["basarili"], s)
        self.assertFalse(s["kullanici_incelemesi"])
        self.assertEqual(s["inceleme"]["karar"], "onay")
        ikinci = self.cagrilar("claude")[1]["kart"]
        self.assertIn("İnceleme düzeltme istedi", ikinci)
        self.assertIn("a.txt:1 — eksik kontrol", ikinci)
        self.assertEqual(len(self.git_(["log", "--format=%s", "main..oto/is-7"], self.proje).splitlines()), 2)

    def test_inceleme_duzelt_iki_kez_kullanici_incelemesi(self):
        self.ortam(SAHTE_CLAUDE="yaz", SAHTE_CODEX="duzelt")
        s = self.calistir([madde(tur="kod")], "--yaz")[0]
        self.assertTrue(s["kullanici_incelemesi"])
        self.assertFalse(s["basarili"])
        self.assertEqual(s["inceleme"]["karar"], "duzelt")
        self.assertEqual(len(self.cagrilar("claude")), 2, "düzeltme hakkı bir kez")

    def test_inceleme_reddet_dal_korunur(self):
        self.ortam(SAHTE_CLAUDE="yaz", SAHTE_CODEX="reddet")
        s = self.calistir([madde(tur="kod")], "--yaz")[0]
        self.assertTrue(s["kullanici_incelemesi"])
        self.assertEqual(s["inceleme"]["karar"], "reddet")
        self.assertEqual(len(self.cagrilar("claude")), 1)
        self.assertIn("claude-1.txt", self.git_(["ls-tree", "-r", "--name-only", "oto/is-7"], self.proje))

    def test_inceleme_bozuk_json_onay_sayilmaz(self):
        self.ortam(SAHTE_CLAUDE="yaz", SAHTE_CODEX="bozuk-karar")
        s = self.calistir([madde(tur="kod")], "--yaz")[0]
        self.assertTrue(s["kullanici_incelemesi"])
        self.assertEqual(s["inceleme"]["karar"], "okunamadi")
        self.assertIn("okunamadı", s["ozet"])

    def test_inceleyen_yazan_olmaz(self):
        self.ortam(SAHTE_CLAUDE="yaz", SAHTE_ANTIGRAVITY="onay", AJAN_KAPALI="codex")
        s = self.calistir([madde(tur="kod")], "--yaz")[0]
        self.assertEqual(s["inceleme"]["inceleyen"], "antigravity", "Claude yazdı, Codex yok → Antigravity")
        # Claude limitte: Codex yazar, inceleme Claude'a gidemez → Antigravity
        self.ortam(AJAN_KAPALI="", SAHTE_CODEX="yaz", SAHTE_LIMIT_MESAJ="usage limit reached|%d" % (time.time() + 3600))
        aj.json_yaz(self.yerel / "ajan-durum.json",
                    {"claude": {"limit_bitis": op.iso(op.simdi() + timedelta(hours=1))}})
        s = self.calistir([madde(id_=8, tur="kod")], "--yaz")[0]
        self.assertEqual((s["ajan"], s["inceleme"]["inceleyen"]), ("codex", "antigravity"))
        self.assertTrue(s["yedege_gecildi"])
        self.assertEqual(s["dal"], "oto/is-8")

    def test_inceleyen_yoksa_atlanmaz(self):
        self.ortam(SAHTE_CLAUDE="yaz", AJAN_KAPALI="codex,antigravity")
        s = self.calistir([madde(tur="kod")], "--yaz")[0]
        self.assertTrue(s["kullanici_incelemesi"])
        self.assertEqual(s["inceleme"]["karar"], "yok")
        self.assertIn("inceleme atlanmadı", s["ozet"])

    def test_buyuk_diff_kismi_inceleme(self):
        self.ortam(SAHTE_CLAUDE="buyuk", SAHTE_CODEX="onay")
        s = self.calistir([madde(tur="kod")], "--yaz")[0]
        self.assertTrue(s["inceleme"]["kismi"])
        kart = self.cagrilar("codex")[0]["kart"]
        self.assertIn("kısmi", kart)
        self.assertIn("buyuk.txt", kart, "istatistikte tüm dosyalar")
        diff = kart.split("```diff", 1)[1]
        self.assertLess(len(diff.encode()), 41 * 1024)
        self.assertNotIn("satır 1099 ", diff, "bütün dosyalar gönderilmez")

    def test_projeler_json_metin_ve_nesne(self):
        self.ortam(SAHTE_CLAUDE="yaz", SAHTE_CODEX="onay")
        self.projeler.write_text(json.dumps({"web": str(self.proje)}))
        s = self.calistir([madde(tur="kod")], "--yaz")[0]
        self.assertTrue(s["basarili"])
        self.assertEqual(s["test"]["durum"], "yok")
        self.projeler.write_text(json.dumps({"web": {"yol": str(self.proje), "test": self.test_komutu}}))
        s = self.calistir([madde(no=2, tur="kod")], "--yaz")[0]
        self.assertEqual(s["test"]["durum"], "gecti")
        self.assertIn("3 passed", s["test"]["ozet"])

    def test_pr_komutu_push_ve_taslak_pr(self):
        self.ortam(SAHTE_CLAUDE="yaz", SAHTE_CODEX="onay")
        self.calistir([madde(tur="kod")], "--yaz")
        self.calistir([], komutlar=[{"tip": "pr", "id": 7}, {"tip": "incele", "id": 7, "madde": 1, "karar": "onay"},
                                    {"tip": "pr", "id": 99}])
        self.assertIn("oto/is-7", self.git_(["branch", "--list"], self.origin), "dal push edildi")
        self.assertNotIn("claude-1.txt", self.git_(["ls-tree", "-r", "--name-only", "main"], self.origin),
                         "merge edilmez")
        gh = [json.loads(x) for x in (self.kayit / "gh.jsonl").read_text().splitlines()]
        self.assertEqual(len(gh), 1)
        a = gh[0]["argv"]
        self.assertEqual(a[:3], ["pr", "create", "--draft"])
        self.assertEqual(a[a.index("--head") + 1], "oto/is-7")
        self.assertEqual(a[a.index("--base") + 1], "main")
        self.assertIn("Deneme işi", a[a.index("--title") + 1])
        govde = a[a.index("--body") + 1]
        self.assertIn("claude-1.txt eklendi", govde)
        self.assertIn("sahte codex: onay", govde)
        self.assertNotIn("merge", " ".join(a[:3]))
        self.assertEqual(self.n8n.pr_sonuclari[0], {"islem": "pr_sonuc", "id": 7,
                                                     "url": "https://github.com/ben/proje/pull/1"})
        self.assertIn("dal kaydı yok", self.n8n.pr_sonuclari[1]["hata"])

    def test_komutlar_bilinmiyorsa_calismaya_devam(self):
        sonuclar = self.calistir([madde(tur="plan")], komutlar_yok=True)
        self.assertEqual(len(sonuclar), 1)
        self.assertIn("komutlar", self.cikti)


# ── eski giriş noktası: claude-kuyrugu.py ───────────────────────────────────

class EskiClaudeKuyrugu(Temel):
    def eski(self, isler, *ek):
        self.n8n = SahteN8n(isler)
        self.addCleanup(self.n8n.durdur)
        p = subprocess.run([sys.executable, str(KOK / "araclar" / "claude-kuyrugu.py"), "--n8n", self.n8n.url,
                            "--anahtar", ANAHTAR, *ek], capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p.stdout, self.n8n.sonuclar

    def test_eski_bayraklar_ve_plan_modu(self):
        out, s = self.eski([madde(tur="ozet")], "--kok", str(self.tmp))
        self.assertEqual(self.cagrilar("claude")[0]["argv"],
                         ["-p", "--output-format", "json", "--max-turns", "30", "--permission-mode", "plan"])
        self.assertEqual(self.litellm.istekler, [], "eski modda tür yok sayılır, yalnızca Claude")
        self.assertEqual(s[0]["ozet"], "(plan modu — dosyalara dokunulmadı)\ntamam: claude bitti")
        self.assertTrue(s[0]["basarili"])
        self.assertEqual((s[0]["maliyet"], s[0]["tur_sayisi"], s[0]["ajan"]), (0.25, 4, "claude"))
        self.assertIn("Kuyruk boş. İşlenen: 1", out)
        self.assertEqual([x["islem"] for x in self.n8n.istekler], ["al", "sonuc", "al"], "komutlar sorulmaz")

    def test_eski_yaz_dogrudan_klasorde_dal_yok(self):
        self.ortam(SAHTE_CLAUDE="yaz")
        projeler = self.tmp / "eski.json"
        projeler.write_text(json.dumps({"web": str(self.proje)}))
        out, s = self.eski([madde()], "--projeler", str(projeler), "--yaz", "--model", "sonnet", "--max-tur", "5")
        self.assertEqual(self.cagrilar("claude")[0]["argv"],
                         ["-p", "--output-format", "json", "--max-turns", "5", "--permission-mode", "acceptEdits",
                          "--model", "sonnet"])
        self.assertIn("Claude proje klasörlerindeki dosyaları değiştirebilir", out)
        self.assertEqual(s[0]["ozet"], "claude-1.txt eklendi.")
        self.assertTrue((self.proje / "claude-1.txt").exists(), "eski davranış: doğrudan klasörde, commit yok")
        self.assertEqual(self.dallar(self.proje), ["main"])
        self.assertEqual(self.cagrilar("codex"), [], "inceleme yok")

    def test_eski_limit_ve_klasor_bulunamadi(self):
        self.ortam(SAHTE_CLAUDE="limit")
        out, s = self.eski([madde(), madde(no=2)], "--kok", str(self.tmp))
        self.assertEqual(len(s), 1)
        self.assertTrue(s[0]["limit"])
        self.assertIn("Kullanım limiti doldu; madde geri sıraya kondu.", out)
        self.assertIn("--surekli ile kendisi bekler", out)
        self.assertEqual(self.cagrilar("codex"), [], "yedek ajana geçilmez")
        self.assertEqual(s[0]["ozet"], "You've hit your usage limit", "Claude'un kendi mesajı")
        self.ortam(SAHTE_CLAUDE="basari")
        _, s = self.eski([madde()], "--kok", str(self.tmp))
        self.assertTrue(s[0]["basarili"], "eski davranış: kayıtlı limit yok sayılır, Claude yine denenir")
        out, s = self.eski([madde(proje="olmayan")], "--kok", str(self.tmp))
        self.assertIn("Proje klasörü bulunamadı: 'olmayan'", s[0]["ozet"])

    def test_eski_liste_ve_claude_yok(self):
        out, _ = self.eski([], "--liste")
        self.assertIn("#7    bekliyor   0/2   web", out)
        os.environ["AJAN_KAPALI"] = "claude"
        _, s = self.eski([madde()], "--kok", str(self.tmp))
        self.assertFalse(s[0]["basarili"])

    def test_eski_inceleme_bayragi_yeni_akisi_acar(self):
        self.ortam(SAHTE_CLAUDE="yaz", SAHTE_CODEX="onay")
        _, s = self.eski([madde(tur="ozet")], "--projeler", str(self.projeler), "--yaz", "--inceleme")
        self.assertEqual((s[0]["ajan"], s[0]["dal"], s[0]["inceleme"]["inceleyen"]), ("claude", "oto/is-7", "codex"))


# ── saf mantık ve model istemcisi ───────────────────────────────────────────

class SafMantik(unittest.TestCase):
    def test_sifirlanma_sureleri(self):
        an = op.simdi()
        self.assertEqual(aj.sifirlanma("Rate limited. Try again in 2 hours 30 minutes", an), an + timedelta(hours=2, minutes=30))
        self.assertEqual(aj.sifirlanma("retry after 45m", an), an + timedelta(minutes=45))
        self.assertEqual(int(aj.sifirlanma("Claude AI usage limit reached|1760985600").timestamp()), 1760985600)
        self.assertIsNone(aj.sifirlanma("quota exceeded"))

    def test_karar_coz(self):
        self.assertEqual(ak.karar_coz('blabla {"x": 1} ```json\n{"karar": "Onay", "ozet": "iyi", "notlar": []}\n```')["karar"], "onay")
        self.assertIsNone(ak.karar_coz('{"karar": "belki"}'))
        self.assertIsNone(ak.karar_coz("onay"))
        self.assertEqual(ak.karar_coz('{"karar":"duzelt","notlar":"a.py:3 — x"}')["notlar"], ["a.py:3 — x"])

    def test_diff_hazirla(self):
        stat = " a | 1 +\n b | 1 +"
        kucuk = "diff --git a/a b/a\n+1\n"
        self.assertEqual(ak.diff_hazirla(stat, kucuk, 40960), (kucuk, False))
        buyuk = "diff --git a/a b/a\n" + "+x\n" * 100 + "diff --git a/b b/b\n" + "+y\n" * 20000
        metin, kismi = ak.diff_hazirla(stat, buyuk, 4096)
        self.assertTrue(kismi)
        self.assertIn("diff --git a/a", metin)
        self.assertNotIn("diff --git a/b", metin)
        self.assertIn("1 dosyanın", metin)
        metin, kismi = ak.diff_hazirla(stat, "diff --git a/b b/b\n" + "+y\n" * 20000, 4096)
        self.assertLess(len(metin.encode()), 4096)

    def test_komut_kur(self):
        k = aj.Kayit()
        argv, girdi = aj.komut_kur(k.tanim("claude"), "plan", "KART", 8, "")
        self.assertEqual(argv[1:], ["-p", "--output-format", "json", "--max-turns", "8", "--permission-mode", "plan"])
        self.assertEqual(girdi, "KART")
        argv, girdi = aj.komut_kur(k.tanim("opencode"), "yaz", "KART")
        # Kart stdin'den: Windows'taki opencode.cmd başlatıcısı çok satırlı argümanı bozar.
        self.assertEqual(argv[1:], ["run", "--agent", "build", "--model", "ollama/kodcu:latest"])
        self.assertEqual(girdi, "KART")
        argv, _ = aj.komut_kur(k.tanim("codex"), "yaz", "KART")
        self.assertEqual(argv[-1], "-")
        self.assertNotIn("--full-auto", argv)
        self.assertEqual(argv[argv.index("-m") + 1], "gpt-6-luna")
        _, girdi = aj.komut_kur(k.tanim("codex"), "yaz", "KART")
        self.assertEqual(girdi, "KART")  # yazma modunda ön ek yok
        _, girdi = aj.komut_kur(k.tanim("codex"), "plan", "KART")
        self.assertTrue(girdi.startswith("PLAN MODU") and girdi.endswith("\n\nKART"))
        _, girdi = aj.komut_kur(k.tanim("claude"), "plan", "KART")
        self.assertEqual(girdi, "KART")  # claude'un kendi plan modu var
        # agy istemi stdin'den okumaz: kart -p'nin değeri olarak en sonda gider.
        argv, girdi = aj.komut_kur(k.tanim("antigravity"), "plan", "KART")
        self.assertEqual(argv[1:], ["--output-format", "json", "--mode", "plan",
                                    "--model", "gemini-4-argon-medium", "-p", "KART"])
        self.assertIsNone(girdi)
        argv, _ = aj.komut_kur(k.tanim("antigravity"), "yaz", "KART")
        self.assertIn("accept-edits", argv)
        self.assertNotIn("gemini", aj.Kayit().ajanlar)
        for ad in ("codex", "antigravity", "opencode"):
            self.assertIn("doğrulandı", k.tanim(ad)["dogrula"])
        self.assertEqual(set(k.yonlendirme), set(aj.TURLER))

    def test_sonuc_yorumla(self):
        k = aj.Kayit()
        t = k.tanim("antigravity")
        # agy 1.5.3'ün gerçek çıktı biçimi
        g = aj.sonuc_yorumla("antigravity", t, 0, json.dumps(
            {"conversation_id": "x", "status": "SUCCESS", "response": "cevap\n", "num_turns": 3}), "")
        self.assertEqual((g["basarili"], g["ozet"], g["tur_sayisi"]), (True, "cevap", 3))
        g = aj.sonuc_yorumla("antigravity", t, 1, json.dumps(
            {"conversation_id": "", "status": "ERROR", "response": "", "error": "Quota exceeded"}), "")
        self.assertTrue(g["limit"])
        self.assertFalse(g["basarili"])
        c = aj.sonuc_yorumla("claude", k.tanim("claude"), 0, json.dumps({"result": "usage limit metni ama başarılı"}), "")
        self.assertFalse(c["limit"])
        c = aj.sonuc_yorumla("codex", k.tanim("codex"), 1, "", "ERROR: You've hit your usage limit. Try again in 3 hours")
        self.assertTrue(c["limit"])


class ModelIstemci(unittest.TestCase):
    def setUp(self):
        self.s = SahteModelSunucusu(cevap="merhaba").baslat()
        self.addCleanup(self.s.durdur)
        self.bekleyisler = []

    def test_ozet_ve_magaza_yerel_hatada_buluta_gecmez(self):
        kayit = aj.Kayit()
        env = {"LITELLM_URL": self.s.url, "LITELLM_ANAHTARI": "test", "AJAN_KAPALI": "",
               "MODEL_OLLAMA_URL": self.s.kok}
        with mock.patch.dict(os.environ, env), tempfile.TemporaryDirectory() as tmp:
            for tur in ("ozet", "magaza"):
                for code in (429, 503):
                    with self.subTest(tur=tur, code=code):
                        self.s.istekler.clear()
                        self.s.hata_429_modeller = {"yerel-hizli"} if code == 429 else set()
                        self.s.hata_503_modeller = {"yerel-hizli"} if code == 503 else set()
                        durum = aj.Durum(Path(tmp) / f"{tur}-{code}.json")
                        sonuc = aj.zincirle_calistir(kayit, durum, kayit.zincir(tur),
                                                   "Sentetik kişisel metin", None, "plan")
                        modeller = [i["govde"]["model"] for i in self.s.istekler]
                        self.assertEqual(modeller, ["yerel-hizli"] * (2 if code == 429 else 1))
                        self.assertFalse(sonuc["basarili"])
                        self.assertFalse(sonuc["yedege_gecildi"])
                        self.assertEqual(sonuc["limit"], code == 429)
                        self.assertEqual(kayit.zincir(tur), ["litellm:yerel-hizli"])

    def test_litellm_yedekleri_yalniz_yerel(self):
        metin = (KOK / "litellm" / "config.yaml").read_text(encoding="utf-8")
        bolum = metin.split("\n  fallbacks:\n", 1)[1]
        yedekler = {}
        for satir in bolum.splitlines():
            if not satir.startswith("    - "):
                break
            ad, liste = satir[6:].split(":", 1)
            yedekler[ad] = json.loads(liste)
        self.assertEqual(yedekler, {"nvidia-kod": ["yerel-kod"], "gemini-hizli": ["yerel-hizli"]})
        self.assertNotRegex(metin, r"(?m)^\s*(default_fallbacks|context_window_fallbacks|content_policy_fallbacks)\s*:")

    def test_429_tek_yeniden_deneme(self):
        self.s.hata_429 = 1
        c = mi.chat("nvidia-kod", [{"role": "user", "content": "x"}], url=self.s.url, anahtar="k",
                    uyu=self.bekleyisler.append)
        self.assertEqual(c["metin"], "[nvidia-kod] merhaba")
        self.assertEqual((c["kaynak"], c["maliyet"]), ("litellm", 0.0012))
        self.assertEqual(len(self.s.istekler), 2)
        self.assertEqual(self.bekleyisler, [0.0], "Retry-After: 0")
        self.assertEqual(self.s.istekler[0]["basliklar"]["Authorization"], "Bearer k")

    def test_429_iki_kez_limit_hatasi(self):
        self.s.hata_429 = 5
        with self.assertRaises(mi.ModelHatasi) as h:
            mi.chat("gemini-hizli", [{"role": "user", "content": "x"}], url=self.s.url, anahtar="k",
                    uyu=self.bekleyisler.append)
        self.assertTrue(h.exception.limit)
        self.assertEqual(len(self.s.istekler), 2)

    def test_litellm_kapaliysa_ollamaya_duser(self):
        eski = {k: os.environ.get(k) for k in ("YEREL_KOD_MODEL", "YEREL_HIZLI_MODEL")}
        os.environ.update({"YEREL_KOD_MODEL": "coder-test:7b", "YEREL_HIZLI_MODEL": "hizli-test:3b"})
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
                                 for k, v in eski.items()])
        kapali = f"http://127.0.0.1:{kapali_port()}/v1"
        c = mi.chat("nvidia-kod", [{"role": "user", "content": "x"}], url=kapali, anahtar="k", ollama_url=self.s.kok)
        self.assertEqual((c["kaynak"], c["model"], c["metin"]), ("ollama", "coder-test:7b", "merhaba"))
        self.assertEqual(self.s.istekler[0]["yol"], "/api/chat")
        self.assertFalse(self.s.istekler[0]["govde"]["stream"])
        c = mi.chat("gemini-hizli", [{"role": "user", "content": "x"}], url=kapali, anahtar="k", ollama_url=self.s.kok)
        self.assertEqual(c["model"], "hizli-test:3b")
        with self.assertRaises(mi.ModelHatasi) as h:
            mi.chat("yerel-hizli", [{"role": "user", "content": "x"}], url=kapali, anahtar="k",
                    ollama_url=f"http://127.0.0.1:{kapali_port()}")
        self.assertIn("Ollama da kapalı", str(h.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
