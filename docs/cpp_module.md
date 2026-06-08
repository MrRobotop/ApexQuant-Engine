# C++ Module

The C++ module exists as an optional native benchmark and simulation component.

## Why it exists

- It demonstrates the repository can support a low-level execution primitive in addition to Python and Rust.
- It gives the project a deterministic native fill simulator for comparison and benchmarking.
- It stays small enough to keep the repository easy to clone, build, and reason about.

## What it does

The current C++ module exposes:

- integer-price order and bar types
- deterministic market and limit fill simulation
- a small benchmark helper that exercises the simulator repeatedly

## Build

```bash
cmake -S cpp -B build/cpp
cmake --build build/cpp
ctest --test-dir build/cpp
```

## Limitations

- It is not required for the demo.
- It does not replace the Python execution simulator.
- It does not connect to brokers or live market data.
- It is intentionally deterministic and uses integer price units.

