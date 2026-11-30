#!/usr/bin/env python3
"""Synthetic LoRa transmitter for testing the PortaPack MeshCore RX decoder on the host.

Follows the gr-lora_sdr TX chain (whitening, header, Hamming, diagonal interleaver with the
reduced-rate first block, inverse Gray + 1 shift, chirp modulation) and writes complex int16
samples at 2 samples/chip (125 kS/s for BW 62.5 kHz), the rate lora::Receiver expects.
Packets are real MeshCore GRP_TXT frames encrypted for a group channel.
"""
import argparse, hashlib, hmac, json, struct, sys
import numpy as np
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

OS = 2
BW = 62500.0
FS = BW * OS
PUBLIC_KEY = bytes.fromhex("8b3387e9c5cdea6ac9e5edbaa115cd72")


# ------------------------------------------------------------------ MeshCore packet
def meshcore_grp_txt(key16, sender, text, ts, hops=0):
    plain = struct.pack("<IB", ts, 0) + f"{sender}: {text}".encode()
    plain += b"\0" * (-len(plain) % 16)
    ct = Cipher(algorithms.AES(key16), modes.ECB()).encryptor().update(plain)
    mac = hmac.new(key16 + b"\0" * 16, ct, hashlib.sha256).digest()[:2]
    ch_hash = hashlib.sha256(key16).digest()[0]
    header = (5 << 2) | 1  # GRP_TXT, FLOOD
    path = bytes(range(0xA0, 0xA0 + hops))
    return bytes([header, hops]) + path + bytes([ch_hash]) + mac + ct


# ------------------------------------------------------------------ LoRa PHY encoder
def whiten(data):
    r, out = 0xFF, bytearray()
    for b in data:
        out.append(b ^ r)
        fb = ((r >> 7) ^ (r >> 5) ^ (r >> 4) ^ (r >> 3)) & 1
        r = ((r << 1) | fb) & 0xFF
    return bytes(out)


def crc16(data):
    crc = 0
    for b in data[:-2]:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc ^ data[-1] ^ (data[-2] << 8)


def header_nibbles(length, cr, has_crc):
    n = [length >> 4, length & 0xF, (cr << 1) | int(has_crc)]
    b = lambda i, k: (n[i] >> k) & 1
    c4 = b(0, 3) ^ b(0, 2) ^ b(0, 1) ^ b(0, 0)
    c3 = b(0, 3) ^ b(1, 3) ^ b(1, 2) ^ b(1, 1) ^ b(2, 0)
    c2 = b(0, 2) ^ b(1, 3) ^ b(1, 0) ^ b(2, 3) ^ b(2, 1)
    c1 = b(0, 1) ^ b(1, 2) ^ b(1, 0) ^ b(2, 2) ^ b(2, 1) ^ b(2, 0)
    c0 = b(0, 0) ^ b(1, 1) ^ b(2, 3) ^ b(2, 2) ^ b(2, 1) ^ b(2, 0)
    return n + [c4, (c3 << 3) | (c2 << 2) | (c1 << 1) | c0]


def hamming(nib, cr):
    d = [(nib >> k) & 1 for k in range(4)]  # d0..d3
    if cr == 1:
        return d + [d[0] ^ d[1] ^ d[2] ^ d[3]]
    p = [d[0] ^ d[1] ^ d[2], d[1] ^ d[2] ^ d[3], d[0] ^ d[1] ^ d[3], d[0] ^ d[2] ^ d[3]]
    return d + p[:cr]


def interleave(nibs, sf_app, cr, reduced):
    cw_len = 4 + cr
    cws = [hamming(x, cr) for x in nibs]  # sf_app codewords of cw_len bits
    syms = []
    for i in range(cw_len):
        bits = [cws[(i - j - 1) % sf_app][i] for j in range(sf_app)]  # MSB first
        v = 0
        for bit in bits:
            v = (v << 1) | bit
        if reduced:  # reduced rate: append a parity bit and a zero
            v = (v << 2) | ((sum(bits) & 1) << 1)
        syms.append(v)
    return syms


def gray_inverse(v, sf):
    out = v
    for j in range(1, sf):
        out ^= v >> j
    return out


def lora_symbols(payload, sf, cr, has_crc=True):
    n = 1 << sf
    nibs = []
    for b in whiten(payload):
        nibs += [b & 0xF, b >> 4]
    if has_crc:
        c = crc16(payload)
        nibs += [c & 0xF, (c >> 4) & 0xF, (c >> 8) & 0xF, (c >> 12) & 0xF]
    first = header_nibbles(len(payload), cr, has_crc) + nibs[: sf - 7]
    rest = nibs[sf - 7:]
    raw = interleave(first, sf - 2, 4, True)
    for k in range(0, len(rest), sf):
        blk = rest[k:k + sf]
        blk += [0] * (sf - len(blk))
        raw += interleave(blk, sf, cr, False)
    return [(gray_inverse(v, sf) + 1) % n for v in raw]


def chirp(sym, sf, down=False, frac=1.0, phase0=0.0):
    n = 1 << sf
    m = np.arange(int(round(n * OS * frac)))
    t = m / OS
    f = ((sym + t) % n) / n - 0.5  # cycles per chip
    if down:
        f = -f
    ph = phase0 + 2 * np.pi * np.cumsum(f) / OS
    return np.exp(1j * ph), ph[-1]


def lora_frame(payload, sf, cr, preamble=16, sync_word=0x12):
    out, ph = [], 0.0
    for _ in range(preamble):
        c, ph = chirp(0, sf, phase0=ph); out.append(c)
    for s in ((sync_word >> 4) << 3, (sync_word & 0xF) << 3):
        c, ph = chirp(s, sf, phase0=ph); out.append(c)
    for fr in (1.0, 1.0, 0.25):
        c, ph = chirp(0, sf, down=True, frac=fr, phase0=ph); out.append(c)
    for s in lora_symbols(payload, sf, cr):
        c, ph = chirp(s, sf, phase0=ph); out.append(c)
    return np.concatenate(out)


def lowpass_noise(count, rng):
    # complex white noise band-limited to +-BW/2 (the PortaPack channel filter passes ~62.5 kHz)
    w = rng.normal(size=count + 256) + 1j * rng.normal(size=count + 256)
    k = np.arange(-64, 65)
    h = np.sinc(k * (BW / FS)) * np.hamming(len(k))
    h /= np.sqrt(np.sum(h ** 2))
    y = np.convolve(w, h, mode="same")[128:128 + count]
    return y / np.sqrt(np.mean(np.abs(y) ** 2))  # unit in-band power


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sf", type=int, default=7)
    ap.add_argument("--cr", type=int, default=1, help="1..4 = 4/5..4/8")
    ap.add_argument("--snr", type=float, default=10.0, help="in-band SNR, dB")
    ap.add_argument("--cfo", type=float, default=0.0, help="carrier offset, Hz")
    ap.add_argument("--count", type=int, default=20)
    ap.add_argument("--preamble", type=int, default=16)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--iq", required=True)
    ap.add_argument("--expect", required=True)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    amp_sig = 1000.0
    amp_noise = amp_sig / (10 ** (a.snr / 20))
    words = "the quick brown fox jumps over lazy dog mesh radio test portapack hackrf".split()
    chunks, expect = [], []
    for i in range(a.count):
        nwords = int(rng.integers(1, 30))
        text = f"#{i} " + " ".join(rng.choice(words, nwords))
        pkt = meshcore_grp_txt(PUBLIC_KEY, "sim", text, 1764000000 + i, hops=int(rng.integers(0, 4)))
        gap = int(rng.integers(3000, 9000))  # random, non-symbol-aligned idle time
        chunks.append(np.zeros(gap, complex))
        chunks.append(lora_frame(pkt, a.sf, a.cr, a.preamble))
        expect.append({"hex": pkt.hex(), "text": f"sim: {text}"})
    chunks.append(np.zeros(6000, complex))
    sig = np.concatenate(chunks)
    t = np.arange(len(sig)) / FS
    sig = amp_sig * sig * np.exp(2j * np.pi * a.cfo * t)
    x = sig + amp_noise * lowpass_noise(len(sig), rng)
    iq = np.empty(2 * len(x), np.int16)
    iq[0::2] = np.clip(np.round(x.real), -32768, 32767)
    iq[1::2] = np.clip(np.round(x.imag), -32768, 32767)
    iq.tofile(a.iq)
    json.dump(expect, open(a.expect, "w"))


if __name__ == "__main__":
    main()
