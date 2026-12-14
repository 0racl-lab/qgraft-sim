// SPDX-License-Identifier: MIT OR Apache-2.0
// Copyright (c) 2026 0racl-lab
// div and mod as defined in qubic/core's qpi.h. QPI contracts must use these
// instead of the / and % operators; a zero divisor returns 0 instead of crashing.
#pragma once
template <typename T>
inline static constexpr T div(T a, T b)
{
    return b ? (a / b) : T(0);
}
template <typename T>
inline static constexpr T mod(T a, T b)
{
    return b ? (a % b) : 0;
}
