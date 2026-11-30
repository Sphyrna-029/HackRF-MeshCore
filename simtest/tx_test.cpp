// Host test of the MeshCore TX chain, using the firmware sources: meshcore_group_text (AES, MAC),
// LoraEncoder (symbols) and lora::Modulator (2 MS/s, +500 kHz). Writes int8 IQ and a JSON line
// per packet (packet hex, symbols) for tx_check.py.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

#include "lora_mod.hpp"
#include "meshcore.hpp"

using namespace meshcore;

int main(int argc, char** argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: tx_test SF CR out.iq8 < lines (ts|name|text)\n");
        return 2;
    }
    const int sf = atoi(argv[1]), cr = atoi(argv[2]);
    Channel pub{};
    static const uint8_t key[16] = {0x8b, 0x33, 0x87, 0xe9, 0xc5, 0xcd, 0xea, 0x6a, 0xc9, 0xe5, 0xed, 0xba, 0xa1, 0x15, 0xcd, 0x72};
    memcpy(pub.key, key, 16);
    strcpy(pub.name, "Public");
    channel_set_key(pub);
    FILE* f = fopen(argv[3], "wb");
    char line[512];
    std::vector<int8_t> zeros(2 * 20000, 0);
    while (fgets(line, sizeof(line), stdin)) {
        line[strcspn(line, "\n")] = 0;
        char* name = strchr(line, '|');
        char* text = name ? strchr(name + 1, '|') : nullptr;
        if (!text) continue;
        *name++ = 0;
        *text++ = 0;
        uint8_t pkt[256];
        const int len = meshcore_group_text(pub, (uint32_t)strtoul(line, nullptr, 10), name, text, pkt, 184);
        uint8_t sym[496];
        const int nsym = lora_encode(pkt, len, sf, cr, sym, sizeof(sym));
        printf("{\"hex\":\"");
        for (int i = 0; i < len; i++) printf("%02x", pkt[i]);
        printf("\",\"sym\":[");
        for (int i = 0; i < nsym; i++) printf("%s%d", i ? "," : "", sym[i]);
        printf("],\"airtime_ms\":%u}\n", lora_airtime_ms(nsym, sf, 16));
        fwrite(zeros.data(), 1, zeros.size(), f);
        lora::Modulator mod;
        mod.start(sf, 16, 0x12, sym, nsym);
        std::vector<int8_t> iq;
        while (!mod.done()) {
            int8_t re, im;
            mod.sample(re, im);
            iq.push_back(re);
            iq.push_back(im);
        }
        fwrite(iq.data(), 1, iq.size(), f);
    }
    fwrite(zeros.data(), 1, zeros.size(), f);
    fclose(f);
    return 0;
}
