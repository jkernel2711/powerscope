// N-Queens: count every solution with bitmask backtracking (branchy integer code).
#include <cstdio>
typedef unsigned long long u64;
static u64 solve(int n, unsigned cols, unsigned d1, unsigned d2) {
    unsigned full = (1u << n) - 1;
    if (cols == full) return 1;
    u64 count = 0;
    unsigned free = full & ~(cols | d1 | d2);
    while (free) {
        unsigned bit = free & -free;
        free ^= bit;
        count += solve(n, cols | bit, ((d1 | bit) << 1) & full, (d2 | bit) >> 1);
    }
    return count;
}
int main() {
    int n = 16;
    std::printf("%d-queens has %llu solutions\n", n, solve(n, 0, 0, 0));
}
