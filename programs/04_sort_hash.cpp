// Memory-bound work: sort 100 million integers, then build a hash table of 20 million entries.
#include <algorithm>
#include <cstdio>
#include <random>
#include <unordered_map>
#include <vector>
int main() {
    std::mt19937_64 g(42);
    std::vector<unsigned long long> v(100'000'000);
    for (auto& x : v) x = g();
    std::sort(v.begin(), v.end());
    std::printf("sorted, min %llu max %llu\n", v.front(), v.back());
    std::unordered_map<unsigned long long, int> m;
    m.reserve(20'000'000);
    for (int i = 0; i < 20'000'000; i++) m[v[(size_t)i * 5]] += i;
    unsigned long long sum = 0;
    for (int i = 0; i < 20'000'000; i++) sum += m[v[(size_t)i * 5]];
    std::printf("hash table %zu entries, checksum %llu\n", m.size(), sum);
}
