// Host harness for firmware/application/mesh_crypto.cpp: one command per stdin line, hex in/out.
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#include "mesh_crypto.hpp"
using namespace mesh_crypto;
static std::vector<uint8_t> unhex(const char* s) {
    std::vector<uint8_t> v;
    for (; s[0] && s[1] && s[0] != ' ' && s[0] != '\n'; s += 2) { unsigned b; sscanf(s, "%2x", &b); v.push_back(b); }
    return v;
}
static void hex(const uint8_t* d, size_t n) { for (size_t i = 0; i < n; i++) printf("%02x", d[i]); printf("\n"); }
int main() {
    char line[8192];
    while (fgets(line, sizeof line, stdin)) {
        char cmd[16]; char a[4096] = "", b[4096] = "";
        if (sscanf(line, "%15s %4095s %4095s", cmd, a, b) < 1) continue;
        if (!strcmp(a, "-")) a[0] = 0;
        if (!strcmp(b, "-")) b[0] = 0;
        auto x = unhex(a), y = unhex(b);
        uint8_t out[64];
        if (!strcmp(cmd, "sha256")) { sha256(x.data(), x.size(), out); hex(out, 32); }
        else if (!strcmp(cmd, "sha512")) { Sha512 s; s.update(x.data(), x.size()); s.final(out); hex(out, 64); }
        else if (!strcmp(cmd, "hmac")) { hmac_sha256(x.data(), x.size(), y.data(), y.size(), out); hex(out, 32); }
        else if (!strcmp(cmd, "aesenc")) { aes128_ecb_encrypt(x.data(), y.data(), y.size()); hex(y.data(), y.size()); }
        else if (!strcmp(cmd, "aesdec")) { aes128_ecb_decrypt(x.data(), y.data(), y.size()); hex(y.data(), y.size()); }
        else if (!strcmp(cmd, "edpub")) { ed25519_public_key(x.data(), out); hex(out, 32); }
        else if (!strcmp(cmd, "edsign")) { uint8_t pub[32]; ed25519_public_key(x.data(), pub); ed25519_sign(out, y.data(), y.size(), x.data(), pub); hex(out, 64); }
    }
}
