# Tuning log: how the defaults in this repository were found

Every number here was measured on the one machine this repository is for (see the README for its details), on
2026-11-27 and 28, with `scripts/bench.py`: thinking off, temperature 0, 256 new tokens, the median of 3 rounds, one
request at a time. "Short" is the mean over four kinds of short prompt (code, chat, count, json). "After 4.6K" is the
decode speed after reading a 4,607-token document. Run-to-run spread is about 1 tok/s.

The final, end-to-end numbers of the shipped configurations are in the README; this file is the path to them.

## The machine fact that shapes everything

The RTX 3060 sits on a **PCIe 4.0 x4** link (`nvidia-smi --query-gpu=pcie.link.width.current`: 4 of 16 lanes).
Whatever the engine reads from system RAM for every token (expert weights that are not on the card, the part of the
conversation memory that is not on the card) crosses that link. The same settings on an x16 slot would lose less.

## Where 12 GiB go

From the engine's own memory ledger with the default configuration of this repository:

| Item | MiB |
| --- | ---: |
| Dense trunk of SQ-10 | 1,783 |
| Experts on the card: 2,701 of 3,072 (7.22 GiB) | 7,393 |
| Q8 copy of the unembedding ("screen"; the drafter needs it) | 441 |
| Runner workspaces (prefill chunk 512), sliding-window K/V rings | about 1,030 |
| Global K/V window: 16,128 tokens in FP8 | 252 |
| DFlash 2 drafter | 430 |
| Left free at start | 260 |
| CUDA context, driver, expert staging (the rest of 12,288) | about 700 |

All 3,072 experts take 8,202 MiB. Adding the screen, the drafter and the smallest workspaces to that leaves about
100 MiB by these numbers (computed from the ledger, not run), with no conversation memory on the card at all. So
"everything on the card and a drafter" is not a usable configuration on 12 GiB; the question is what to leave out.

## Steps

| # | Change | Experts on card | K/V window on card | Short | After 4.6K | Reading |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 0 | Strata 0.2.23 as shipped: the launcher plans a hybrid load, the engine refuses the drafter, the probe says 1.00x | 2,698 | 5,888 | 40.5 | 38.5 | 787 |
| 1 | All experts on the card, no drafter (`vram-experts-gb=8.5`) | 3,072 | 0 | 41.2 | about 30 (an 8-token answer) | 833 |
| 2 | Drafter forced, cold experts read from the file (`draft=on ram-experts-gb=0`) | 2,758 | 0 | 74.1 | - | 617 |
| 3 | Drafter forced, cold experts in a pinned RAM arena (`draft=on ram-experts-gb=off`) | 2,701 | 0 | 82.3 | 25.6 | 753 |
| 4 | + FP8 conversation memory (`--kv fp8`) | 2,701 | 0 | 83.1 | 34.3 | 771 |
| 5 | step 3 + prefill chunk 256 | 2,701 | 0 | 82.3 | 25.6 | 580 |
| 6 | The pack's DSpark drafter instead, all experts on the card | 3,072 | 6,656 | 66.1 | 71.9 | 864 |
| 7 | DSpark, hybrid (control for step 6) | 2,702 | 10,496 | 65.7 | 67.2 | 785 |
| 8 | DFlash 2, FP8, fewer experts so a small window fits (`vram-experts-gb=7.1`) | 2,656 | 2,560 | 87.5 | 48.2 | 779 |
| 9 | **Patched engine**, same as 8 with no override set (parity check) | 2,656 | 2,560 | 87.6 | 46.9 | 780 |
| 10 | Patch 1: `STRATA_INK_KV_WS_RESERVE_MIB=1400` | 2,656 | 14,848 | 87.5 | 71.5 | 785 |
| 11 | Patch 1: more experts, 8K window (`7.35`, `HYBRID_RESERVE`, `KV_WS_RESERVE=1332`) | 2,753 | 7,680 | 91.6 | 72.0 | 804 |
| 12 | 11 + `STRATA_INK_VERIFY_SHARED_KV=1` | 2,753 | 7,680 | 91.6 | 73.4 | 805 |
| 13 | Balanced: `7.22`, `KV_WS_RESERVE=1245`, shared K/V | 2,702 | 16,128 | 88.2 | 69.1 | 788 |
| 14 | 13 + patch 2: `STRATA_INK_DFLASH2_CTX_COST_START=window` (**the default here**) | 2,702 | 16,128 | 88.2 | 71.5 | 787 |

The short-prompt variant offered in `.env.example` is step 12 with `STRATA_INK_HYBRID_RESERVE_MIB=2300`, which is the
safer side of it: 2,741 experts and an 8,960-token window. Its end-to-end numbers are in the README.

Longer documents, same configurations:

| # | After 13.5K | After 26.9K |
| ---: | ---: | ---: |
| 10 | 70.5 | - |
| 11 | 31.2 | - |
| 12 | 54.0 | 13.2 |
| 13 | 69.8 | 18.9 |
| 14 | 68.9 | 41.4 |

## What each step showed

1. **Plain decoding is compute-bound.** Putting every expert on the card (step 1) gains 2% over the shipped hybrid
   load. The card does about 41 tokens a second and no placement changes that. The drafter is the lever.
2. **The shipped start never drafts on this card.** By the arithmetic of the launcher's planner
   (`terminal/strata_control/inkling_fit.py`; computed from the source, not logged), "all experts on the card" needs
   12.19 GB against 12.18 GB available here, 0.24 GB of that need being room for the older DSpark drafter's state. It
   plans a hybrid load instead, and the engine's "residency first" rule then leaves DFlash 2 out. The launcher's
   start-up probe reports 1.00x (code 1.00x, chat 1.00x), which is what two runs without a drafter would give, and
   writes `--draft off`.
3. **Cold experts must sit in pinned RAM, not be read from the file** (step 2 against 3): `ram-experts-gb=0` means
   "no RAM tier", not "no cap".
4. **How many experts are on the card matters little once the hot ones are** (steps 6 and 7, same drafter: 66.1
   against 65.7 short). The pack orders experts by use and the engine swaps them as use changes.
5. **Where the conversation memory lives matters a lot.** With the drafter loaded the shipped engine keeps a fixed
   1.7 GiB free after the K/V, which on this card means no K/V on the card at all: every verify row of every step
   reads it over PCIe (25 tok/s after 4.6K tokens). A window on the card restores 70 tok/s.
6. **FP8 conversation memory** halves that memory, which doubles the window that fits. Answers to the six sanity
   questions and the hidden-code retrieval are unchanged.
7. **`STRATA_INK_VERIFY_SHARED_KV=1`**, an opt-in of the shipped engine, reads the part of the K/V that is in RAM
   once per group of verify rows instead of once per row: 31 to 54 tok/s after 13.5K tokens with an 8K window.
   The engine checks at start that it gives the same bits as the old kernel.
8. **The drafter's window model assumes the K/V is in RAM on any card under 24 GiB.** It charges every verify row
   a cost that grows from 2,048 tokens of context and stops drafting at about 24,800. With a window on the card
   that cost is not real until the context leaves the window. Patch 2 moves the start of the cost to the end of the
   window: 18.9 to 41.4 tok/s after 26.9K tokens.

## Tried and not kept

| Change | Result |
| --- | --- |
| Prefill chunk 256 (frees about 180 MiB) | prompt reading 753 to 580 tok/s; not worth it |
| `STRATA_INK_SPEC_COST` 2.5 / 6.0 / 9.0 (default 4.2) | 87.7 / 88.8 / 87.3 short: inside the noise |
| `STRATA_INK_SPEC_PLAIN=1.0` | 87.6 short: inside the noise |
| `STRATA_INK_DFLASH2_CTX_COST_COEF` 0 / 0.8e-5 / 5e-5 (default 2.2e-5) | 43.4 / 41.7 / 18.8 after 26.9K: the default is fine once the start is right |
| DSpark instead of DFlash 2 | 66 against 88 short; kept as a fallback (`STRATA_INK_DRAFTER=dspark`) |
| All experts on the card with DFlash 2 | does not fit (see the table of where 12 GiB go) |
| One slab for all K/V buffers (the RTX 5060 Ti path) | about 50 MiB here by estimate; the path also turns off K/V growth, so not touched |

Not tried: `--turbo` / `--turbo-max` (they skip experts and change answers; Strata measures +9% for turbo-max on an
RTX 3070), the GSQ-RCO IQ3_S and Unsloth GGUF builds (larger than SQ-10), other engines (see `prior-art.md`).

## Re-tuning for another card or another Strata version

The two numbers that are specific to this card are `vram-experts-gb` and `STRATA_INK_KV_WS_RESERVE_MIB`. To find them
again:

1. Start with `draft=on ram-experts-gb=off` and no other placement setting. Run `./scripts/status.sh` (or read the
   engine log in `data/state/strata/launch/`). Note `experts=N VRAM`, the pool size in the `[InkTier]` line, and the
   `memory:` line: `A MiB free after load, runner+KV took B MiB, DSpark took C MiB, D MiB free now`.
2. `D` is what is wasted. Keep about 250 MiB of it free: the engine's own compact mode keeps 128 MiB, and its
   on-demand K/V growth keeps 256 MiB.
3. Spend the rest on the K/V window: in FP8 a token costs 16 KiB plus 4 KiB that the engine books for the drafter,
   and the engine puts three quarters of what fits on the card. Lowering `STRATA_INK_KV_WS_RESERVE_MIB` by 100 adds
   about 3,800 tokens to the window. Check the `Auto Host KV Offload` line for what it did.
4. Only then consider more experts (`vram-experts-gb` above what step 1 placed needs
   `STRATA_INK_HYBRID_RESERVE_MIB`; every 100 MiB is about 37 experts and about 1.6 tok/s on short prompts here).
5. Run `./scripts/bench.py --check` and `./scripts/smoke.py` after every change. Starting is not enough: Strata's
   source notes an engine that died at its first request with 104 MiB free and others that ran with 140, so keep
   the last number of the ledger well above that.
