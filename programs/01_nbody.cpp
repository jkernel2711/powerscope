// N-body gravity simulation: floating-point throughput, single thread.
#include <cmath>
#include <cstdio>
#include <vector>
struct B { double x, y, z, vx, vy, vz, m; };
int main() {
    const int N = 5000, STEPS = 200; // O(N^2) pair work per step
    std::vector<B> b(N);
    unsigned s = 12345;
    auto r = [&] { s = s * 1664525u + 1013904223u; return (s >> 8) / 16777216.0; };
    for (auto& p : b) p = {r() * 100, r() * 100, r() * 100, 0, 0, 0, 1 + r()};
    const double dt = 0.01, eps = 1e-3;
    for (int t = 0; t < STEPS; t++) {
        for (int i = 0; i < N; i++) {
            double ax = 0, ay = 0, az = 0;
            for (int j = 0; j < N; j++) {
                double dx = b[j].x - b[i].x, dy = b[j].y - b[i].y, dz = b[j].z - b[i].z;
                double d2 = dx * dx + dy * dy + dz * dz + eps;
                double inv = b[j].m / (d2 * std::sqrt(d2));
                ax += dx * inv; ay += dy * inv; az += dz * inv;
            }
            b[i].vx += ax * dt; b[i].vy += ay * dt; b[i].vz += az * dt;
        }
        for (auto& p : b) { p.x += p.vx * dt; p.y += p.vy * dt; p.z += p.vz * dt; }
    }
    double e = 0;
    for (auto& p : b) e += 0.5 * p.m * (p.vx * p.vx + p.vy * p.vy + p.vz * p.vz);
    std::printf("kinetic energy %.6f\n", e);
}
