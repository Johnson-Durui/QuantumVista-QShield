[中文](README.md)

<a href="https://johnson-durui.github.io/QuantumVista-QShield/"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero.en.dark.webp">
  <img src="docs/images/hero.en.light.webp" width="1200" alt="Spear and Shield. Old locks hide a straight line, and a quantum computer sees it at a glance; the new lock ML-KEM nudges every point, and the line is gone. The picture is a plate: on the left, bright points stand in straight rows, and a ruler laid on one of them reads 3 right, 5 up, so the key is 12; further to the right the points are nudged more and the rows dissolve into snow.">
</picture></a>

**[Open the page](https://johnson-durui.github.io/QuantumVista-QShield/)** · [Run it on your computer](#run-it-on-your-computer) · [Verification record](docs/VERIFICATION.md) · [What it cannot do](#what-it-cannot-do)

A Bitcoin secret key is a number: how many hops to take along a curve, starting from a fixed point. Everyone can see where you landed, and an ordinary computer has a very hard time counting the hops back. A quantum computer can turn the landing point into a plate of bright points in straight rows. Measure the slope with a ruler and you have the secret key.

Of the new quantum-resistant locks, ML-KEM and ML-DSA add a little error to every step. The rows dissolve, and there is nothing left to lay the ruler on. The third, SLH-DSA, is built from hash functions and has no line to begin with.

This repository is one web page and two programs about exactly that, and all of it is computed: every grain in the picture above is one reading, drawn from the exact probabilities the simulator worked out. The right side of the picture is an illustration: the same small curve with errors added, not an attack on ML-KEM.

<a href="https://johnson-durui.github.io/QuantumVista-QShield/"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film.en.dark.webp">
  <img src="docs/images/film.en.light.webp" width="720" alt="Recording of the page. As the secret key is turned, the rows on the plate turn with it and the ruler reads the new key; then the error is turned up, the bright points vanish one by one, and the ruler reads nothing.">
</picture></a>

The page needs no installation, works on a phone, and does all its computing in your browser:

- Turn the secret key and watch the plate turn with it, or let the page hide a key and find it with the ruler.
- Nudge every point a little and see when the rows disappear.
- Press a button and your browser works through 2,051 official test cases on the spot: inputs and correct answers published by NIST and others.
- Write a sentence, sign it, change one bit of the signature, and watch it become void.

## Run it on your computer

```bash
git clone https://github.com/Johnson-Durui/QuantumVista-QShield.git
cd QuantumVista-QShield
pip install ./qshield ./quantumvista
qshield conformance
quantumvista shor
```

`qshield conformance` runs the official test cases that come with the repository, which takes a minute or two. `quantumvista shor` draws the plate in your terminal and reads the secret key off it.

You need Python 3.10 or later and a C++20 compiler: Visual Studio 2022 Build Tools on Windows, `build-essential` on Ubuntu, the Xcode command line tools on macOS. The Python of Ubuntu and Homebrew refuses a plain `pip install`; run `python3 -m venv .venv && . .venv/bin/activate` first.

If you would rather not install a compiler, take a ready-made wheel from [Releases](../../releases): Windows (x64), Linux (x86-64) or macOS (Apple silicon).

## The two programs

### QuantumVista

A quantum circuit simulator; the spear is its Shor engine. This is the plate it draws in a terminal: every cell is one step, the circles are where the readings pile up, and the filled ones lie on the ruler.

```console
$ quantumvista shor
The curve y² = x³ + 7 (mod 43) has 31 points.
Start G = (2, 12), public key Q = (37, 36).
From G and Q alone, 19 simulated qubits give 16384 readings.
They pile up here:

  · · · · · · · · · · · · · · · · · · · · · ● · · · · · · · · ·
  · · · · · · · · ○ · · · · · · · · · · · · · · · · · · · · · ·
  · · · · · · · · · · · · · · · · · · · · · · · · · · ○ · · · ·
  · · · · · · · · · · · · · ○ · · · · · · · · · · · · · · · · ·
  ○ · · · · · · · · · · · · · · · · · · · · · · · · · · · · · ·
  · · · · · · · · · · · · · · · · · · ● · · · · · · · · · · · ·
  · · · · · ○ · · · · · · · · · · · · · · · · · · · · · · · · ·
  · · · · · · · · · · · · · · · · · · · · · · · ○ · · · · · · ·
  · · · · · · · · · · ○ · · · · · · · · · · · · · · · · · · · ·
  · · · · · · · · · · · · · · · · · · · · · · · · · · · · ○ · ·
  · · · · · · · · · · · · · · · + · · · · · · · · · · · · · · ·
  · · ○ · · · · · · · · · · · · · · · · · · · · · · · · · · · ·
  · · · · · · · · · · · · · · · · · · · · ○ · · · · · · · · · ·
  · · · · · · · ○ · · · · · · · · · · · · · · · · · · · · · · ·
  · · · · · · · · · · · · · · · · · · · · · · · · · ○ · · · · ·
  · · · · · · · · · · · · ● · · · · · · · · · · · · · · · · · ·
  · · · · · · · · · · · · · · · · · · · · · · · · · · · · · · ○
  · · · · · · · · · · · · · · · · · ○ · · · · · · · · · · · · ·
  · · · · ○ · · · · · · · · · · · · · · · · · · · · · · · · · ·
  · · · · · · · · · · · · · · · · · · · · · · ○ · · · · · · · ·
  · · · · · · · · · ● · · · · · · · · · · · · · · · · · · · · ·

Measure  3 right of the centre, 5 up
Divide   3 × 12 = 36 = 31 + 5
Check    12 hops from G land on Q: the secret key is 12

One reading gives the key with probability 87.0%,
or 91.9% if up to 9 nearby readings are checked against Q.
```

It also simulates noisy circuits, tensor networks, spin chains and quantum error-correcting codes. [One table](quantumvista/README.md#english) says for every engine what it computes, whether that is exact, which independent tool or formula it was compared with, and how large the difference was.

### QShield

A post-quantum cryptography library written from scratch, using no other cryptographic library. Sign a file, change one word, and the signature is void:

```console
$ qshield keygen --label me
Passphrase:
Repeat it:
ML-DSA-65 key "me", id 55213efee08110b5
public key 1952 bytes, fingerprint 050f6467a7e2f7455be070946a217884
$ qshield sign note.txt --key me
Passphrase:
wrote note.txt.sig (3309 bytes)
$ qshield verify note.txt --key me --signature note.txt.sig
valid
# now change one word in note.txt
$ qshield verify note.txt --key me --signature note.txt.sig
INVALID
```

It can also encrypt files, find algorithms in source code that a quantum computer could break, and tell you what a Bitcoin address reveals. See [qshield/README.en.md](qshield/README.en.md).

## Things you can check yourself

- **The cryptography passes the official tests.** Of the 19,862 cases published by NIST, by Wycheproof and in the Bitcoin proposals, 18,885 pass, 0 fail and 977 are skipped. The reasons for skipping are in [docs/VERIFICATION.md](docs/VERIFICATION.md#why-cases-are-skipped).
- **There is no fallback.** A missing C++ library or an input of the wrong length is an error; nothing silently switches to another library or makes up an answer. A test hides the library and tries again: [test_no_library.py](qshield/tests/test_no_library.py).
- **The spear is given the public key only.** The secret key is not among the simulator's inputs. All 16,384 probabilities it computes agree with a separately written NumPy program.
- **The Bitcoin part says what the proposals say.** P2MR addresses follow the current draft of BIP-360 and pass all of its official vectors. That draft contains no quantum-resistant signature.

## How it works

```mermaid
flowchart LR
  T["NumPy · Qiskit · Stim<br>PyMatching · ldpc"] -. compared with .-> A
  V["NIST · Wycheproof · BIP<br>official cases"] -. examine .-> B
  A["QuantumVista<br>quantum circuit simulator, C++"] --> W["WebAssembly"]
  B["QShield<br>post-quantum cryptography, C++"] --> W
  W --> P["the page"]
  A --> C["command line: quantumvista"]
  B --> D["command line: qshield"]
```

The page and the command line are built from the same C++ source. Change it and both change, and both have to pass the tests again.

### The spear

The curve is y² = x³ + 7, the same equation Bitcoin uses with far smaller numbers: x and y run from 0 to 42, which gives 31 points. The simulator uses 19 qubits and computes the exact probability of every reading of Shor's algorithm. The bright points satisfy x × d = y, counting round to 0 at 31, so measuring x and y gives the secret key d.

### The shield

The right side of the picture at the top is an illustration: the same small curve, with a random error added to every step to show the idea. The real ML-KEM is far larger: an ML-KEM-768 public key is a set of equations in 768 unknowns, with every result nudged by −2 to 2. Without the error, the elimination taught at school solves it in a few seconds. With it, elimination returns wrong numbers, and the time taken by the best known attacks grows exponentially with the number of unknowns.

## Test results

[![CI](https://github.com/Johnson-Durui/QuantumVista-QShield/actions/workflows/ci.yml/badge.svg)](https://github.com/Johnson-Durui/QuantumVista-QShield/actions/workflows/ci.yml)

<!-- evidence:start (written by scripts/verification.py, do not edit) -->
| Algorithm | Cases from | Cases | Passed | Failed | Skipped |
|---|---|---:|---:|---:|---:|
| ML-KEM (FIPS 203) | NIST ACVP, Wycheproof | 2,226 | 2,226 | 0 | 0 |
| ML-DSA (FIPS 204) | NIST ACVP, Wycheproof | 2,473 | 2,473 | 0 | 0 |
| SLH-DSA (FIPS 205) | NIST ACVP | 3,090 | 2,496 | 0 | 594 |
| SHA-2, SHA-3, HMAC | NIST ACVP, Wycheproof | 10,396 | 10,356 | 0 | 40 |
| AES-256-GCM | NIST ACVP, Wycheproof | 376 | 105 | 0 | 271 |
| X25519 | Wycheproof | 518 | 518 | 0 | 0 |
| secp256k1, Schnorr, Taproot, P2MR | Wycheproof, bitcoin/bips | 783 | 711 | 0 | 72 |
| **All** | | **19,862** | **18,885** | **0** | **977** |

There are no official test cases for a simulator, so it is compared with independent tools: Qiskit, Stim, PyMatching, ldpc and NumPy. 17 of 17 comparisons are within their limits; the table is at the end of [docs/VERIFICATION.md](docs/VERIFICATION.md).
<!-- evidence:end -->

To run them again:

```bash
python scripts/fetch_vectors.py
python scripts/verification.py --check
```

The first command downloads the test cases at fixed versions and checks the SHA-256 of every file. The second computes everything again and fails if a single number differs from the table above. CI does this on every commit.

## What it cannot do

- The curves are tiny. Bitcoin's real curve has about 1.16 × 10⁷⁷ points; a circuit of that size cannot be simulated, and the quantum computer that could break it has not been built.
- The code has not been audited and is not hardened against side channels. Do not protect anything real with it.
- Passing the test cases shows that the code follows the standards. It is not a NIST certification.
- "Quantum-resistant" means that no efficient attack is known today. It is not a mathematical proof.
- The double signature of Schnorr plus ML-DSA is this project's own experiment, not a Bitcoin proposal.

## Development

```bash
pip install -e "./qshield[dev]" -e "./quantumvista[dev]" ziglang==0.17.1
pytest qshield/tests
pytest quantumvista/tests
python scripts/build_wasm.py
node scripts/test_site.mjs
```

WebAssembly is built with Zig; Emscripten is not needed. The layout, the rules and how to add a new set of test cases are in [CONTRIBUTING.md](CONTRIBUTING.md), the changes in [CHANGELOG.md](CHANGELOG.md), security questions in [SECURITY.md](SECURITY.md).

## Licence

The code is under the [MIT licence](LICENSE). The official test cases belong to their publishers; [docs/VERIFICATION.md](docs/VERIFICATION.md) names each source and version.
