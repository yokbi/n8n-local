"""Offline contract/CLI tests; synthetic fixtures only."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "araclar" / "rota-onizleme.py"
EXAMPLE = ROOT / "testler" / "ornek-rota-ustverisi.json"


def item(**changes):
    return dict({"no": 1, "tur": "ozet", "in_bound": 400, "out_bound": 100}, **changes)


def invoke(data, *args, raw=False, cwd=None):
    source = data if raw else json.dumps(data).encode()
    return subprocess.run([sys.executable, "-I", str(CLI), *args], input=source,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5, cwd=cwd)


class PreviewTests(unittest.TestCase):
    def reject(self, data, *args, **kwargs):
        r = invoke(data, *args, **kwargs)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, b"")
        self.assertFalse(b"secret_canary" in r.stderr)

    def test_default_contract(self):
        r = invoke(EXAMPLE.read_bytes(), raw=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        result = json.loads(r.stdout)
        self.assertEqual(set(result), {"version", "api_cap_micro_usd", "jobs", "providers"})
        self.assertEqual(result["version"], 1)
        self.assertEqual(result["api_cap_micro_usd"], 0)
        self.assertEqual([p["id"] for p in result["providers"]], ["local.fast", "local.code", "local.deep"])
        self.assertEqual({p["state"] for p in result["providers"]}, {"unknown"})
        self.assertEqual(result["jobs"][0], {"id": "n8n-1", "skill": "chat", "difficulty": 1,
                         "quality": 1, "privacy": "unknown", "in_bound": 400, "out_bound": 100})
        self.assertEqual([j["privacy"] for j in result["jobs"]], ["unknown", "internal", "sensitive"])
        self.assertTrue(all("external_candidate" not in j for j in result["jobs"]))

    def test_sample_is_explicit_and_deterministic(self):
        raw = EXAMPLE.read_bytes()
        one = invoke(raw, "--ornek-hazir", raw=True)
        self.assertEqual(one.returncode, 0)
        self.assertEqual(invoke(raw, "--ornek-hazir", raw=True).stdout, one.stdout)
        data = json.loads(one.stdout)
        self.assertEqual({p["state"] for p in data["providers"]}, {"ready"})
        self.assertEqual([j["skill"] for j in data["jobs"]], ["chat", "code", "review"])

    def test_disallowed_envelope_or_authority(self):
        for extra in ({"api_cap_micro_usd": 9999}, {"providers": []}, {"messages": ["secret_canary"]}):
            with self.subTest(extra=tuple(extra)):
                self.reject(dict({"version": 1, "items": [item()]}, **extra))
        for extra in ({"external_candidate": "codex.native"}, {"message": "secret_canary"},
                      {"privacy": "public"}, {"file": ".env"}, {"id": "secret_canary"}):
            with self.subTest(extra=tuple(extra)):
                self.reject({"version": 1, "items": [item(**extra)]})

    def test_numeric_bounds_and_types(self):
        for change in ({"no": True}, {"no": -1}, {"no": 2**31}, {"in_bound": 0},
                       {"in_bound": 1.0}, {"out_bound": 2**20 + 1}, {"tur": []},
                       {"tur": "secret_canary"}, {"privacy": {"x": 1}}):
            with self.subTest(change=tuple(change)):
                self.reject({"version": 1, "items": [item(**change)]})

    def test_malformed_or_oversized_input(self):
        for raw in (b'{"version":1,"version":1,"items":[]}',
                    b'{"version":1,"items":[{"tur":"secret_canary","tur":"ozet","no":1,"in_bound":1,"out_bound":1}]}',
                    b'null', b'\xff', b'[' * 1300 + b']' * 1300, b' ' * 65537):
            self.reject(raw, raw=True)

    def test_duplicate_ids_cardinality_version_and_missing_field(self):
        for data in ({"version": 1, "items": [item(), item()]}, {"version": 1, "items": []},
                     {"version": 1, "items": [item(no=i+1) for i in range(65)]},
                     {"version": True, "items": [item()]}, {"version": 1, "items": [{"no": 1}]}):
            self.reject(data)

    def test_no_output_file_or_echo_at_invalid_option(self):
        with tempfile.TemporaryDirectory() as temp:
            self.reject(b"", "--secret_canary", raw=True, cwd=temp)
            r = invoke(EXAMPLE.read_bytes(), raw=True, cwd=temp)
            self.assertEqual(r.returncode, 0)
            self.assertEqual(list(Path(temp).iterdir()), [])

    def test_utf8_bom_and_boundaries(self):
        raw = b'\xef\xbb\xbf' + json.dumps({"version": 1, "items":
                    [item(no=2**31-1, in_bound=2**20, out_bound=1, tur="arastirma")]}).encode()
        r = invoke(raw, raw=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["jobs"][0]["skill"], "rag")


if __name__ == "__main__":
    unittest.main()
