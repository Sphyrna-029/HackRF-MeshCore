#!/usr/bin/env python3
"""Checks the firmware TX chain (tx_test, built from the firmware sources) three ways:
1. packet bytes == an independent Python/`cryptography` build of the same MeshCore message
2. symbols == the Python LoRa encoder (lora_tx.py)
3. the 2 MS/s modulator output, mixed down by 500 kHz, filtered and decimated to 125 kS/s,
   decodes in the receiver (harness: lora_core.hpp + meshcore.cpp) to the same text.
"""
import json, pathlib, subprocess, sys
import numpy as np

here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here))
from lora_tx import meshcore_grp_txt, lora_symbols, PUBLIC_KEY  # noqa: E402

work = pathlib.Path(sys.argv[1]); work.mkdir(parents=True, exist_ok=True)
SF, CR = 7, 1
cases = [
    (1764460000, "PortaPack", "hi"),
    (1764460001, "PortaPack", "hello from the HackRF"),
    (1764460002, "Bob", "The quick brown fox jumps over the lazy dog 0123456789"),
    (1764460003, "x", "a" * 150),
    (1764460004, "PortaPack", "edge: exactly sixteen"),
]


def frontend(iq8, tx_cfo_hz, snr_db, rng):
    """HackRF-like receive path: +500 kHz signal at 2 MS/s -> 0 Hz at 125 kS/s, int16."""
    x = iq8[0::2].astype(float) + 1j * iq8[1::2].astype(float)
    n = np.arange(len(x))
    x = x * np.exp(-2j * np.pi * (500e3 - tx_cfo_hz) / 2e6 * n)
    # noise at the given in-band SNR (62.5 kHz) on a 2 MHz-wide channel
    p_sig = np.mean(np.abs(x[np.abs(x) > 0]) ** 2)
    noise_total = p_sig / 10 ** (snr_db / 10) * (2e6 / 62.5e3)
    x = x + np.sqrt(noise_total / 2) * (rng.normal(size=len(x)) + 1j * rng.normal(size=len(x)))
    k = np.arange(-160, 161)
    h = np.sinc(k * (40e3 / 1e6)) * (40e3 / 1e6) * np.hamming(len(k))
    y = np.convolve(x, h, mode="same")[::16]
    y = y / np.sqrt(np.mean(np.abs(y) ** 2)) * 1000 / np.sqrt(1 + 10 ** (-snr_db / 10))
    out = np.empty(2 * len(y), np.int16)
    out[0::2] = np.clip(np.round(y.real), -32768, 32767)
    out[1::2] = np.clip(np.round(y.imag), -32768, 32767)
    return out


inp = "".join(f"{ts}|{name}|{text}\n" for ts, name, text in cases)
iq_path = work / "tx.iq8"
r = subprocess.run([str(here / "tx_test"), str(SF), str(CR), str(iq_path)], input=inp, capture_output=True, text=True, check=True)
built = [json.loads(l) for l in r.stdout.splitlines()]
ok_pkt = ok_sym = 0
for (ts, name, text), b in zip(cases, built):
    ref = meshcore_grp_txt(PUBLIC_KEY, name, text, ts, hops=0)
    same_pkt = ref.hex() == b["hex"]
    same_sym = lora_symbols(bytes.fromhex(b["hex"]), SF, CR) == b["sym"]
    ok_pkt += same_pkt; ok_sym += same_sym
    print(f"len {len(ref):3}  packet {'==' if same_pkt else '!='} python   symbols {'==' if same_sym else '!='} python  "
          f"({len(b['sym'])} sym, {b['airtime_ms']} ms)  {name}: {text[:30]}")
print(f"packets match: {ok_pkt}/{len(cases)}   symbols match: {ok_sym}/{len(cases)}")

iq8 = np.fromfile(iq_path, np.int8)
rng = np.random.default_rng(3)
for cfo, snr in ((0, 20), (2500, 20), (-7000, 10), (0, 0), (0, -3)):
    f16 = work / "tx_rx.iq"
    frontend(iq8, cfo, snr, rng).tofile(f16)
    rr = subprocess.run([str(here / "harness"), str(SF), str(f16)], capture_output=True, text=True, check=True)
    got = [json.loads(l) for l in rr.stdout.splitlines() if l.strip()]
    want = {f"{n}: {t}" for _, n, t in cases}
    good = sum(1 for g in got if g["crc"] and g["decrypted"] and g["text"] in want)
    cfos = [round(g["cfo_bins"] * 62500 / 128) for g in got if g["crc"]]
    print(f"TX error {cfo:+6} Hz, SNR {snr:+3} dB: decoded {good}/{len(cases)}  measured CFO {cfos}  {rr.stderr.strip()}")
