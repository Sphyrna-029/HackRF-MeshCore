// Builds MeshCore adverts with the app + firmware sources (seed|ts|name per line) -> packet hex
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "mesh_crypto.hpp"
#include "meshcore.hpp"
using namespace meshcore;
int main() {
    char line[256];
    while (fgets(line, sizeof line, stdin)) {
        line[strcspn(line, "\n")] = 0;
        char* ts_s = strchr(line, '|'); if (!ts_s) continue; *ts_s++ = 0;
        char* name = strchr(ts_s, '|'); if (!name) continue; *name++ = 0;
        uint8_t seed[32], pub[32], sig[64], data[MESHCORE_ADVERT_DATA], pkt[184], msg[100];
        for (int i = 0; i < 32; i++) { unsigned b; sscanf(line + 2 * i, "%2x", &b); seed[i] = b; }
        const uint32_t ts = strtoul(ts_s, nullptr, 10);
        mesh_crypto::ed25519_public_key(seed, pub);
        const int dlen = meshcore_advert_data(name, data);
        memcpy(msg, pub, 32); for (int k = 0; k < 4; k++) msg[32 + k] = ts >> (8 * k); memcpy(msg + 36, data, dlen);
        mesh_crypto::ed25519_sign(sig, msg, 36 + dlen, seed, pub);
        const int len = meshcore_advert_packet(pub, ts, sig, data, dlen, pkt, sizeof pkt);
        char text[64]; MeshPacket mp;
        const bool ok = meshcore_parse(pkt, len, nullptr, 0, mp, text, sizeof text);
        printf("%d %d %02x %s ", ok, mp.type, mp.advert_flags, text);
        for (int i = 0; i < len; i++) printf("%02x", pkt[i]);
        printf("\n");
    }
}
