// Mandelbrot set rendered in memory on all cores: parallel scaling and floating point.
#include <atomic>
#include <algorithm>
#include <cstdio>
#include <thread>
#include <vector>
int main() {
    const int W = 3200, H = 2400, MAXIT = 25000;
    std::vector<int> img(W * H);
    std::atomic<int> next{0};
    unsigned T = std::max(1u, std::thread::hardware_concurrency());
    auto work = [&] {
        for (int y; (y = next++) < H;)
            for (int x = 0; x < W; x++) {
                double cr = -2.2 + 3.2 * x / W, ci = -1.2 + 2.4 * y / H, zr = 0, zi = 0;
                int i = 0;
                while (i < MAXIT && zr * zr + zi * zi < 4) { double t = zr * zr - zi * zi + cr; zi = 2 * zr * zi + ci; zr = t; i++; }
                img[y * W + x] = i;
            }
    };
    std::vector<std::thread> th;
    for (unsigned t = 0; t < T; t++) th.emplace_back(work);
    for (auto& x : th) x.join();
    long long total = 0; for (int v : img) total += v;
    std::printf("threads %u, total iterations %lld\n", T, total);
}
