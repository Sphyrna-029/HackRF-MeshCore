// Host test harness: runs the PortaPack MeshCore RX decoder (lora_core.hpp + meshcore.cpp, unchanged
// firmware sources) on an int16 IQ file at 2 samples/chip and prints one JSON line per packet.
#include <cstdio>
#include <cstdlib>
#include <vector>

#include "lora_core.hpp"
#include "meshcore.hpp"

using namespace meshcore;

static Channel chans[1];
static const uint8_t public_key[16] = {0x8b, 0x33, 0x87, 0xe9, 0xc5, 0xcd, 0xea, 0x6a,
                                       0xc9, 0xe5, 0xed, 0xba, 0xa1, 0x15, 0xcd, 0x72};

static void on_packet(const lora::Packet& p, void*) {
    char text[200];
    MeshPacket mp;
    bool dec = meshcore_parse(p.data, p.length, chans, 1, mp, text, sizeof(text)) && mp.channel >= 0;
    printf("{\"len\":%d,\"cr\":%d,\"crc\":%s,\"cfo_bins\":%.2f,\"q\":%.2f,\"decrypted\":%s,\"ts\":%u,\"hops\":%d,\"hex\":\"",
           p.length, p.cr, p.has_crc && p.crc_ok ? "true" : "false", p.cfo_bins, p.q_mean, dec ? "true" : "false", mp.ts, mp.hops);
    for (int i = 0; i < p.length; i++) printf("%02x", p.data[i]);
    printf("\",\"text\":\"");
    for (const char* c = text; *c; c++) {
        if (*c == '"' || *c == '\\') putchar('\\');
        putchar(*c);
    }
    printf("\"}\n");
}

int main(int argc, char** argv) {
    if (argc < 3) {
        fprintf(stderr, "usage: harness SF file.iq\n");
        return 2;
    }
    memcpy(chans[0].key, public_key, 16);
    strcpy(chans[0].name, "Public");
    channel_set_key(chans[0]);

    static lora::Receiver rx;  // large: keep off the stack
    rx.configure(atoi(argv[1]), 0x12, on_packet, nullptr);
    FILE* f = fopen(argv[2], "rb");
    if (!f) return 1;
    std::vector<int16_t> buf(2 * 64);
    std::vector<std::complex<int16_t>> c(64);
    size_t n;
    while ((n = fread(buf.data(), 4, 64, f)) > 0) {
        for (size_t i = 0; i < n; i++) c[i] = {buf[2 * i], buf[2 * i + 1]};
        rx.push(c.data(), (int)n);
        rx.process();
    }
    fclose(f);
    fprintf(stderr, "stats: pre=%d sync=%d hdr=%d ovr=%d\n", rx.n_pre, rx.n_sync, rx.n_hdr, rx.n_ovr);
    return 0;
}
