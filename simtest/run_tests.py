#!/usr/bin/env python3
"""Sweep SF / CR / SNR / CFO through lora_tx.py -> harness and report decode + decryption rates."""
import json, subprocess, sys, pathlib

here = pathlib.Path(__file__).resolve().parent
work = pathlib.Path(sys.argv[1])
work.mkdir(parents=True, exist_ok=True)
harness = here / "harness"


def run(sf, cr, snr, cfo, count=20, preamble=16, seed=1):
    iq, exp = work / "t.iq", work / "t.json"
    subprocess.run([sys.executable, "-I", str(here / "lora_tx.py"), "--sf", str(sf), "--cr", str(cr), "--snr", str(snr),
                    "--cfo", str(cfo), "--count", str(count), "--preamble", str(preamble), "--seed", str(seed),
                    "--iq", str(iq), "--expect", str(exp)], check=True)
    r = subprocess.run([str(harness), str(sf), str(iq)], capture_output=True, text=True, check=True)
    expect = json.load(open(exp))
    got = [json.loads(l) for l in r.stdout.splitlines() if l.strip()]
    want_hex = {e["hex"]: e["text"] for e in expect}
    ok = sum(1 for g in got if g["crc"] and g["hex"] in want_hex)
    txt = sum(1 for g in got if g["decrypted"] and g["hex"] in want_hex and g["text"] == want_hex[g["hex"]])
    bad = sum(1 for g in got if g["crc"] and g["hex"] not in want_hex)
    return ok, txt, bad, len(expect), r.stderr.strip()


cases = []
for sf in (8, 7):
    for cr in (1, 4):
        for snr in (10, 0, -4, -6, -8):
            for cfo in (0, 6100.0, -9300.0):
                cases.append((sf, cr, snr, cfo))
print(f"{'SF':>2} {'CR':>4} {'SNR':>4} {'CFO Hz':>7}  {'CRC ok':>7} {'text ok':>7} {'false':>5}  rx stats")
for sf, cr, snr, cfo in cases:
    ok, txt, bad, n, st = run(sf, cr, snr, cfo)
    print(f"{sf:>2} 4/{cr + 4:<2} {snr:>4} {cfo:>7.0f}  {ok:>3}/{n:<3} {txt:>3}/{n:<3} {bad:>5}  {st}")
