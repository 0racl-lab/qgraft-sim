// SPDX-License-Identifier: MIT OR Apache-2.0
// Copyright (c) 2026 0racl-lab
// div and mod exactly as in QGraft's mock QPI (contracts/test/qpi_mock.h).
// QPI contracts must use these instead of the / and % operators.
// A zero divisor returns 0 instead of crashing. Confirm against qubic/core's qpi.h.
#pragma once
template <class T> T div(T a, T b) { return b ? a / b : 0; }
template <class T> T mod(T a, T b) { return b ? a % b : 0; }
