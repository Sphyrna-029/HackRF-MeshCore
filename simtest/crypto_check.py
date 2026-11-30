#!/usr/bin/env python3
"""Compares the firmware crypto (crypto_test) with hashlib / hmac / cryptography on random inputs."""
import hashlib, hmac, os, random, subprocess, sys, time
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
rnd = random.Random(7)
def rb(n): return bytes(rnd.getrandbits(8) for _ in range(n))
h = lambda b: b.hex() if b else "-"
cases = []
for n in [0, 1, 55, 56, 63, 64, 65, 111, 112, 127, 128, 129, 200, 1000]:
    m = rb(n)
    cases.append((f"sha256 {h(m)}", hashlib.sha256(m).hexdigest()))
    cases.append((f"sha512 {h(m)}", hashlib.sha512(m).hexdigest()))
for _ in range(20):
    k, m = rb(rnd.choice([16, 32, 64])), rb(rnd.randrange(0, 300))
    cases.append((f"hmac {h(k)} {h(m)}", hmac.new(k, m, hashlib.sha256).hexdigest()))
for _ in range(20):
    k, d = rb(16), rb(16 * rnd.randrange(1, 12))
    e = Cipher(algorithms.AES(k), modes.ECB()).encryptor().update(d)
    cases.append((f"aesenc {h(k)} {h(d)}", e.hex()))
    cases.append((f"aesdec {h(k)} {h(e)}", d.hex()))
raw = serialization.Encoding.Raw, serialization.PublicFormat.Raw
for i in range(40):
    seed = rb(32)
    key = Ed25519PrivateKey.from_private_bytes(seed)
    cases.append((f"edpub {h(seed)}", key.public_key().public_bytes(*raw).hex()))
    m = rb(rnd.choice([0, 1, 37, 58, 100, 300]))
    cases.append((f"edsign {h(seed)} {h(m)}", key.sign(m).hex()))
inp = "".join(c + "\n" for c, _ in cases)
t = time.time()
out = subprocess.run([sys.argv[1]], input=inp, capture_output=True, text=True, check=True).stdout.split()
dt = time.time() - t
bad = [(c, w, g) for (c, w), g in zip(cases, out) if w != g]
from collections import Counter
tot = Counter(c.split()[0] for c, _ in cases); fail = Counter(c.split()[0] for c, _, _ in bad)
for k in tot: print(f"{k:7} {tot[k] - fail[k]:3}/{tot[k]} match")
print("outputs:", len(out), "of", len(cases), f"  ({dt:.2f} s)")
for c, w, g in bad[:3]: print("MISMATCH", c[:60], "\n want", w, "\n got ", g)
