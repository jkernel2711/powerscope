// Dense matrix multiply C = A*B using every CPU core (cache-blocked, multi-threaded).
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <thread>
#include <vector>
int main() {
    const int N = 6144;
    std::vector<float> A(N * N), B(N * N), C(N * N, 0.f);
    for (int i = 0; i < N * N; i++) { A[i] = (i % 97) * 0.01f; B[i] = (i % 89) * 0.02f; }
    unsigned T = std::max(1u, std::thread::hardware_concurrency());
    auto work = [&](int r0, int r1) {
        const int BS = 64;
        for (int ii = r0; ii < r1; ii += BS)
            for (int kk = 0; kk < N; kk += BS)
                for (int jj = 0; jj < N; jj += BS)
                    for (int i = ii; i < std::min(ii + BS, r1); i++)
                        for (int k = kk; k < std::min(kk + BS, N); k++) {
                            float a = A[i * N + k];
                            for (int j = jj; j < std::min(jj + BS, N); j++) C[i * N + j] += a * B[k * N + j];
                        }
    };
    auto t0 = std::chrono::steady_clock::now();
    std::vector<std::thread> th;
    for (unsigned t = 0; t < T; t++) th.emplace_back(work, N * t / T, N * (t + 1) / T);
    for (auto& x : th) x.join();
    double s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    double chk = 0; for (float v : C) chk += v;
    std::printf("threads %u, checksum %.1f, %.1f GFLOPS\n", T, chk, 2.0 * N * N * N / s / 1e9);
}
