// SPDX-License-Identifier: MIT OR Apache-2.0
// Copyright (c) 2026 0racl-lab
// Prints QPI div and mod for every a, b in 0..99: "a b div mod" per line.
#include <cstdio>
#include "qpi_divmod.h"
int main() {
    for (long long a = 0; a < 100; a++)
        for (long long b = 0; b < 100; b++)
            std::printf("%lld %lld %lld %lld\n", a, b, div(a, b), mod(a, b));
    return 0;
}
