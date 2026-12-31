// Monte Carlo estimate of pi on all cores (xorshift RNG, no shared state).
#include <algorithm>
#include <cstdio>
#include <thread>
#include <vector>
typedef unsigned long long u64;
int main() {
    const u64 TOTAL = 24'000'000'000ULL;
    unsigned T = std::max(1u, std::thread::hardware_concurrency());
    std::vector<u64> hits(T, 0);
    std::vector<std::thread> th;
    for (unsigned t = 0; t < T; t++)
        th.emplace_back([&, t] {
            u64 s = 88172645463325252ULL + t * 7919, h = 0, n = TOTAL / T;
            auto rnd = [&] { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return (s >> 11) * (1.0 / 9007199254740992.0); };
            for (u64 i = 0; i < n; i++) { double x = rnd(), y = rnd(); h += (x * x + y * y < 1.0); }
            hits[t] = h;
        });
    for (auto& x : th) x.join();
    u64 h = 0; for (u64 v : hits) h += v;
    std::printf("threads %u, pi ~ %.6f\n", T, 4.0 * h / (double)(TOTAL / T * T));
}
