#!/usr/bin/env python3
"""Convert hand-prepared synthetic job metadata to the yerelai offline preview contract."""

import json
import sys

MAX_BYTES = 65536
MAX_JOBS = 64
# Work estimates for this rehearsal, not a trained classifier or measured model quality.
KINDS = {
    "ozet": ("chat", 1, 1),
    "kucuk-kod": ("code", 2, 2),
    "kod": ("code", 3, 3),
    "plan": ("chat", 2, 2),
    "arastirma": ("rag", 2, 2),
    "magaza": ("chat", 2, 2),
    "inceleme": ("review", 3, 3),
}
# Synthetic capacity snapshots. The default advertises no available machine.
LOCAL_PRESETS = (
    ("local.fast", 1, ("chat", "rag"), 4096),
    ("local.code", 2, ("chat", "rag", "code", "review"), 8192),
    ("local.deep", 3, ("chat", "rag", "code", "review"), 16384),
)


class Invalid(ValueError):
    """Rejected metadata; error messages must not quote its contents."""


def pairs_to_dict(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise Invalid()
        obj[k] = v
    return obj


def positive(value, ceiling):
    if type(value) is not int or not 1 <= value <= ceiling:
        raise Invalid()
    return value


def scenario(raw, sample_ready=False):
    if len(raw) > MAX_BYTES:
        raise Invalid()
    data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=pairs_to_dict)
    if (type(data) is not dict or set(data) != {"version", "items"} or
            type(data["version"]) is not int or data["version"] != 1 or
            type(data["items"]) is not list or not 1 <= len(data["items"]) <= MAX_JOBS):
        raise Invalid()
    jobs, ids = [], set()
    required = {"no", "tur", "in_bound", "out_bound"}
    for item in data["items"]:
        if (type(item) is not dict or not required <= set(item) <= required | {"privacy"} or
                type(item["tur"]) is not str or item["tur"] not in KINDS):
            raise Invalid()
        no = positive(item["no"], 2**31 - 1)
        if no in ids:
            raise Invalid()
        ids.add(no)
        privacy = item.get("privacy", "unknown")
        # Neither the old workflow nor its payload is an authority to publish.
        if privacy not in ("unknown", "internal", "sensitive"):
            raise Invalid()
        skill, difficulty, quality = KINDS[item["tur"]]
        jobs.append({"id": "n8n-" + str(no), "skill": skill,
                     "difficulty": difficulty, "quality": quality, "privacy": privacy,
                     "in_bound": positive(item["in_bound"], 2**20),
                     "out_bound": positive(item["out_bound"], 2**20)})
    return {"version": 1, "api_cap_micro_usd": 0,
            "providers": [{"id": name, "state": "ready" if sample_ready else "unknown",
                           "tier": tier, "skills": list(skills), "context": context}
                          for name, tier, skills, context in LOCAL_PRESETS],
            "jobs": jobs}


def main(argv):
    if argv in (["--help"], ["-h"]):
        print("Kullanım: rota-onizleme.py [--ornek-hazir] < sentetik-ustveri.json")
        return 0
    if argv not in ([], ["--ornek-hazir"]):
        print("Geçersiz seçenek. Kullanım için --help.", file=sys.stderr)
        return 2
    try:
        output = scenario(sys.stdin.buffer.read(MAX_BYTES + 1), bool(argv))
    except (ValueError, RecursionError, OSError):
        print("Girdi reddedildi: yalnızca v1 sentetik iş üstverisi kabul edilir.", file=sys.stderr)
        return 2
    print(json.dumps(output, ensure_ascii=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
