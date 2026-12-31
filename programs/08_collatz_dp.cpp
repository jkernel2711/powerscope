// Mixed integer workload: longest Collatz chain below 100 million, then LCS dynamic programming on two 50k strings.
#include <algorithm>
#include <cstdio>
#include <vector>
typedef unsigned long long u64;
int main() {
    const u64 LIM = 100'000'000;
    std::vector<unsigned short> cache(LIM, 0);
    u64 best = 1, bestLen = 1;
    for (u64 i = 2; i < LIM; i++) {
        u64 n = i; unsigned len = 0;
        while (n >= i || !cache[n]) { n = (n & 1) ? 3 * n + 1 : n >> 1; len++; if (n == 1) break; }
        len += (n == 1) ? 1 : cache[n];
        cache[i] = (unsigned short)len;
        if (len > bestLen) bestLen = len, best = i;
    }
    std::printf("longest chain under %llu starts at %llu (%llu steps)\n", LIM, best, bestLen);
    const int L = 50000;
    std::vector<char> a(L), b(L);
    unsigned s = 7; for (int i = 0; i < L; i++) { s = s * 1103515245u + 12345u; a[i] = 'a' + (s >> 16) % 4; s = s * 1103515245u + 12345u; b[i] = 'a' + (s >> 16) % 4; }
    std::vector<int> prev(L + 1, 0), cur(L + 1, 0);
    for (int i = 1; i <= L; i++) {
        for (int j = 1; j <= L; j++) cur[j] = a[i - 1] == b[j - 1] ? prev[j - 1] + 1 : std::max(prev[j], cur[j - 1]);
        std::swap(prev, cur);
    }
    std::printf("LCS length %d\n", prev[L]);
}
