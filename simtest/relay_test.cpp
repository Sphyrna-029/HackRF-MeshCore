// Host test of the relay rules (meshcore_relay, SeenIds, OutQueue) against MeshCore's
// simple_repeater behaviour (Mesh.cpp routeRecvPacket / onRecvPacket, RoutingPolicy.h).
#include <cstdio>
#include <cstring>
#include <vector>
#include "meshcore.hpp"
using namespace meshcore;

static int fails = 0;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

static const uint8_t self[3] = {0xA1, 0xB2, 0xC3};

static std::vector<uint8_t> pkt(uint8_t hdr, std::vector<uint8_t> codes, uint8_t path_len, std::vector<uint8_t> path, int payload_len) {
    std::vector<uint8_t> p{hdr};
    p.insert(p.end(), codes.begin(), codes.end());
    p.push_back(path_len);
    p.insert(p.end(), path.begin(), path.end());
    for (int i = 0; i < payload_len; i++) p.push_back((uint8_t)(i * 7 + 3));
    return p;
}
static int relay(const std::vector<uint8_t>& p, std::vector<uint8_t>& out, uint32_t& d, uint32_t rnd = 12345) {
    uint8_t o[MESHCORE_MAX_PACKET];
    memset(o, 0xEE, sizeof o);
    int n = meshcore_relay(p.data(), (int)p.size(), self, rnd, o, d);
    out.assign(o, o + (n > 0 ? n : 0));
    return n;
}
static uint32_t id_of(const std::vector<uint8_t>& p) {
    MeshPacket mp; char t[200];
    meshcore_parse(p.data(), (int)p.size(), nullptr, 0, mp, t, sizeof t);
    return mp.id;
}

int main() {
    std::vector<uint8_t> o; uint32_t d;
    // 1. group text, flood, no path: our hash appended, payload intact, same id
    auto a = pkt(0x15, {}, 0, {}, 40);
    CHECK(relay(a, o, d) == (int)a.size() + 1);
    CHECK(o[0] == 0x15 && o[1] == 1 && o[2] == 0xA1 && !memcmp(&o[3], &a[2], 40));
    CHECK(id_of(o) == id_of(a));
    // 2. two repeaters already, 1-byte hashes
    auto b = pkt(0x15, {}, 2, {0x11, 0x22}, 40);
    CHECK(relay(b, o, d) == (int)b.size() + 1 && o[1] == 3 && o[2] == 0x11 && o[3] == 0x22 && o[4] == 0xA1 && !memcmp(&o[5], &b[4], 40));
    // 3. 2-byte hash mode (path_len bits 6-7 = size-1): two bytes of our key
    auto c = pkt(0x15, {}, 0x40 | 1, {0x11, 0x22}, 40);
    CHECK(relay(c, o, d) == (int)c.size() + 2 && o[1] == (0x40 | 2) && o[4] == 0xA1 && o[5] == 0xB2 && !memcmp(&o[6], &c[4], 40));
    // 3-byte mode
    auto c3 = pkt(0x15, {}, 0x80 | 0, {}, 40);
    CHECK(relay(c3, o, d) == (int)c3.size() + 3 && o[1] == (0x80 | 1) && o[2] == 0xA1 && o[3] == 0xB2 && o[4] == 0xC3);
    // reserved size 4 -> drop
    CHECK(relay(pkt(0x15, {}, 0xC0 | 1, {1, 2, 3, 4}, 40), o, d) == 0);
    // 4. hop limits: adverts 8, others 64 (and the path must fit 64 bytes)
    std::vector<uint8_t> p7(7, 0x33), p8(8, 0x33), p63(63, 0x33), p64(64, 0x33);
    CHECK(relay(pkt(0x11, {}, 7, p7, 110), o, d) == 7 + 110 + 3);
    CHECK(relay(pkt(0x11, {}, 8, p8, 110), o, d) == 0);
    std::vector<uint8_t> p62(62, 0x33);
    CHECK(relay(pkt(0x15, {}, 62, p62, 40), o, d) == 62 + 40 + 3 && o[1] == 63);
    CHECK(relay(pkt(0x15, {}, 63, p63, 40), o, d) == 0);  // 64 hops don't fit the 6-bit count
    std::vector<uint8_t> p31x2(62, 0x33), p32x2(64, 0x33);
    CHECK(relay(pkt(0x15, {}, 0x40 | 31, p31x2, 40), o, d) == 106 && o[1] == (0x40 | 32));  // (31+1)*2 = 64 bytes
    CHECK(relay(pkt(0x15, {}, 0x40 | 32, p32x2, 40), o, d) == 0);
    // 5. region-scoped flood (route 0, transport codes): not forwarded
    CHECK(relay(pkt(0x14, {1, 2, 3, 4}, 0, {}, 40), o, d) == 0);
    // 6. flood types: 0..8 forwarded, others (trace 9, multipart 10, control 11, custom 15) not
    for (int t = 0; t < 16; t++) {
        int n = relay(pkt((uint8_t)(t << 2 | 1), {}, 0, {}, 40), o, d);
        CHECK((n != 0) == (t <= 8));
    }
    // 7. direct, we are the next hop: we leave the path
    auto e = pkt(0x0A, {}, 2, {0xA1, 0x55}, 30);  // TXT_MSG direct
    CHECK(relay(e, o, d) == (int)e.size() - 1 && o[1] == 1 && o[2] == 0x55 && !memcmp(&o[3], &e[4], 30));
    CHECK(id_of(o) == id_of(e));
    // not the next hop / no path left
    CHECK(relay(pkt(0x0A, {}, 2, {0x55, 0xA1}, 30), o, d) == 0);
    CHECK(relay(pkt(0x0A, {}, 0, {}, 30), o, d) == 0);
    // 2-byte hashes: both bytes must match
    CHECK(relay(pkt(0x0A, {}, 0x40 | 2, {0xA1, 0xB2, 0x55, 0x66}, 30), o, d) == 30 + 4);
    CHECK(o[1] == (0x40 | 1) && o[2] == 0x55 && o[3] == 0x66);
    CHECK(relay(pkt(0x0A, {}, 0x40 | 2, {0xA1, 0x00, 0x55, 0x66}, 30), o, d) == 0);
    // transport direct (route 3): codes kept
    auto f = pkt(0x0B, {9, 8, 7, 6}, 1, {0xA1}, 30);
    CHECK(relay(f, o, d) == (int)f.size() - 1 && o[1] == 9 && o[4] == 6 && o[5] == 0 && !memcmp(&o[6], &f[7], 30));
    // direct trace / multipart / zero-hop control: no
    CHECK(relay(pkt(9 << 2 | 2, {}, 1, {0xA1}, 30), o, d) == 0);
    CHECK(relay(pkt(10 << 2 | 2, {}, 1, {0xA1}, 30), o, d) == 0);
    auto ctl = pkt(11 << 2 | 2, {}, 1, {0xA1}, 30); ctl[3] = 0x80;
    CHECK(relay(ctl, o, d) == 0);
    // 8. other payload versions, bad lengths, too big
    CHECK(relay(pkt(0x55, {}, 0, {}, 40), o, d) == 0);
    CHECK(relay(pkt(0x15, {}, 5, {1, 2}, 0), o, d) == 0);
    CHECK(relay(pkt(0x15, {}, 0, {}, 252), o, d) == 255);
    CHECK(relay(pkt(0x15, {}, 0, {}, 253), o, d) == 0);
    // 9. delays: flood 0 .. 2.5 x airtime, direct 0 .. 1.5 x airtime
    uint32_t maxf = 0, maxd = 0, air = lora_airtime_ms(8 + (2 * (45 + 2) + 6) / 7 * 5, 7, 16);
    for (uint32_t r = 0; r < 20000; r++) {
        relay(pkt(0x15, {}, 2, {1, 2}, 40), o, d, r * 2654435761u); if (d > maxf) maxf = d;
        relay(pkt(0x0A, {}, 2, {0xA1, 2}, 40), o, d, r * 2654435761u); if (d > maxd) maxd = d;
    }
    printf("airtime %u ms (45 bytes), max delay flood %u, direct %u\n", air, maxf, maxd);
    CHECK(maxf <= air * 5 / 2 && maxf > air * 2);
    // 10. seen table and queue
    SeenIds s;
    CHECK(s.first(5) && !s.first(5) && s.first(6));
    for (uint32_t i = 100; i < 100 + SeenIds::N; i++) s.first(i);
    CHECK(s.first(5));  // forgotten after N others
    OutQueue q; uint8_t buf[255]; uint32_t id;
    uint8_t x[3] = {1, 2, 3};
    CHECK(q.push(x, 3, 11, 1000) && q.push(x, 2, 12, 500) && q.push(x, 1, 13, 2000) && q.push(x, 1, 14, 3000));
    CHECK(!q.push(x, 1, 15, 0));  // full
    CHECK(q.pop(400, buf, id) == 0);
    CHECK(q.pop(1500, buf, id) == 2 && id == 12);
    CHECK(q.pop(1500, buf, id) == 3 && id == 11 && buf[2] == 3);
    CHECK(q.pop(1500, buf, id) == 0);
    CHECK(q.pop(9000, buf, id) == 1 && id == 13);
    CHECK(q.pop(9000, buf, id) == 1 && id == 14 && q.pop(9000, buf, id) == 0);
    // across the 32-bit wrap of the ms clock
    CHECK(q.push(x, 1, 21, 0xFFFFFFF0u) && q.push(x, 2, 22, 0x10));
    CHECK(q.pop(0xFFFFFFE0u, buf, id) == 0);
    CHECK(q.pop(0x20, buf, id) == 1 && id == 21);
    CHECK(q.pop(0x20, buf, id) == 2 && id == 22);
    printf(fails ? "%d FAILED\n" : "all relay checks passed\n", fails);
    return fails != 0;
}
