// Segmented sieve of Eratosthenes: count primes below 5 billion (cache-friendly, single thread).
#include <cmath>
#include <cstdio>
#include <vector>
int main() {
    const long long N = 5'000'000'000LL, SEG = 1 << 18; // 256 KB segments fit in L2
    long long r = (long long)std::sqrt((double)N) + 1;
    std::vector<char> small(r + 1, 1);
    std::vector<int> primes;
    for (long long i = 2; i <= r; i++) if (small[i]) { primes.push_back((int)i); for (long long j = i * i; j <= r; j += i) small[j] = 0; }
    long long count = 0;
    std::vector<char> seg(SEG);
    for (long long lo = 2; lo < N; lo += SEG) {
        long long hi = std::min(lo + SEG, N);
        std::fill(seg.begin(), seg.end(), 1);
        for (int p : primes) {
            if ((long long)p * p >= hi) break;
            long long s = std::max((long long)p * p, (lo + p - 1) / p * p);
            for (long long j = s; j < hi; j += p) seg[j - lo] = 0;
        }
        for (long long i = lo; i < hi; i++) count += seg[i - lo];
    }
    std::printf("%lld primes below %lld\n", count, N);
}
