#!/usr/bin/env python3
"""Generates the constant tables for firmware/application/mesh_crypto.cpp from their definitions."""
def primes(n):
    out, k = [], 2
    while len(out) < n:
        if all(k % p for p in out if p * p <= k): out.append(k)
        k += 1
    return out
def iroot(x, k):
    lo, hi = 0, 1 << ((x.bit_length() + k - 1) // k + 1)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if mid ** k <= x: lo = mid
        else: hi = mid - 1
    return lo
P = primes(80)
K512 = [iroot(p << 192, 3) & (2**64 - 1) for p in P]
H512 = [iroot(p << 128, 2) & (2**64 - 1) for p in P[:8]]
# AES S-box
def gmul(a, b):
    p = 0
    while b:
        if b & 1: p ^= a
        a = ((a << 1) ^ (0x11b if a & 0x80 else 0)) & 0x1ff
        b >>= 1
    return p & 0xff
sbox = [0] * 256
for i in range(256):
    inv = next((j for j in range(1, 256) if gmul(i, j) == 1), 0) if i else 0
    s = inv
    for k in range(1, 5): s ^= ((inv << k) | (inv >> (8 - k))) & 0xff
    sbox[i] = s ^ 0x63
inv_sbox = [0] * 256
for i, s in enumerate(sbox): inv_sbox[s] = i
# Ed25519
p = 2**255 - 19
d = (-121665 * pow(121666, p - 2, p)) % p
d2 = 2 * d % p
By = 4 * pow(5, p - 2, p) % p
x2 = (By * By - 1) * pow(d * By * By + 1, p - 2, p) % p
Bx = pow(x2, (p + 3) // 8, p)
if (Bx * Bx - x2) % p: Bx = Bx * pow(2, (p - 1) // 4, p) % p
if Bx & 1: Bx = p - Bx
L = 2**252 + 27742317777372353535851937790883648493
le = lambda v: v.to_bytes(32, "little")
def arr(name, ctype, vals, fmt, per):
    s = f"const {ctype} {name}[{len(vals)}] = {{\n"
    for i in range(0, len(vals), per):
        s += "    " + ", ".join(fmt.format(v) for v in vals[i:i + per]) + ",\n"
    return s + "};\n"
out = ""
out += arr("K512", "uint64_t", K512, "0x{:016x}ULL", 4)
out += arr("H512", "uint64_t", H512, "0x{:016x}ULL", 4)
out += arr("SBOX", "uint8_t", sbox, "0x{:02x}", 16)
out += arr("INV_SBOX", "uint8_t", inv_sbox, "0x{:02x}", 16)
out += "// Ed25519: 2d, base point (x, y), group order L; little-endian\n"
out += arr("ED_D2", "uint8_t", list(le(d2)), "0x{:02x}", 16)
out += arr("ED_BX", "uint8_t", list(le(Bx)), "0x{:02x}", 16)
out += arr("ED_BY", "uint8_t", list(le(By)), "0x{:02x}", 16)
out += arr("ED_L", "uint8_t", list(le(L)), "0x{:02x}", 16)
print(out, end="")
# sanity: known values
assert K512[0] == 0x428a2f98d728ae22 and K512[79] == 0x6c44198c4a475817 and H512[0] == 0x6a09e667f3bcc908
assert sbox[0] == 0x63 and sbox[1] == 0x7c and inv_sbox[0] == 0x52
assert le(By)[:2] == b"\x58\x66"
