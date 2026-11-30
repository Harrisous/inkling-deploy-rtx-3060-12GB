**English** · [简体中文](README.zh-CN.md)

# Inkling 2 Mini on an RTX 3060 12 GB

A ready-to-run deployment of Thinking Machines Lab's [Inkling 2 Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini)
(26.4B parameters, looped mixture-of-experts) on a single 12 GB NVIDIA card, served through an OpenAI- and
Anthropic-compatible API by the [Strata](https://github.com/Niko1221/Strata) engine with its **DFlash 2 drafter**.

Out of the box, Strata 0.2.23 runs this model on an RTX 3060 at 40 tokens a second with no drafter. This repository
brings it to about 87 on short prompts and about 70 with up to 16K tokens of conversation, by re-doing how the
12 GiB are split between expert weights, the drafter and the conversation memory, and by two small engine patches.

## Results

Decode speed in tokens per second on the test machine (an RTX 3060 12 GB on a PCIe x4 link; [details below](#the-test-machine)).
One request at a time, thinking off, temperature 0. Short prompts generate 256 tokens; each number is the median of
3 rounds. The last three columns are the decode speed after the model has read a document of that many tokens.

| Configuration | code | chat | count | json | **mean** | after 4.6K | after 13.5K | after 27K |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Strata 0.2.23 as shipped | 39.7 | 40.7 | 41.2 | 40.4 | **40.5** | 38.4 | 15.9 | 7.8 |
| Official image, tuned settings (`docker-compose.stock.yml`) | 69.1 | 60.0 | 129.1 | 74.6 | **83.2** | 67.2 | 69.0 | 18.7 |
| **Patched engine (`docker-compose.yml`, the default)** | 71.4 | 63.6 | 134.9 | 78.8 | **87.1** | 73.6 | 69.1 | 41.3 |
| Patched engine, short-prompt variant | 76.3 | 62.6 | 136.5 | 80.2 | **88.9** | 73.6 | 57.0 | 33.1 |

- The default is 2.2 times the shipped speed on short prompts, 4.3 times after 13.5K tokens and 5.3 times after 27K.
- "count" (counting from 1 to 150) is as predictable as text gets and shows the drafter at its best; "chat" (free
  prose) shows it at its worst. Real work sits in between.
- Prompts are read at 700 to 800 tokens a second in every configuration: 18 seconds for a 13.5K-token document the
  first time, 0.05 seconds when it is already cached.
- Numbers move by about 1 tok/s between runs, the code prompt by up to 3.
- The best numbers others had published for this model on a real RTX 3060 12 GB were 45 to 67 tok/s
  ([prior art](docs/prior-art.md), with its limits).
- This is not the fastest way to run the model on this card. A llama.cpp fork with a 2-bit GGUF decodes at about
  116 tok/s here, with trade-offs: see [How this compares](#how-this-compares-with-other-ways-to-run-the-model).

Reproduce with `./scripts/bench-all.sh` (about 12 minutes). The raw results are in [`bench/results/`](bench/results).

## Quick start

You need: an NVIDIA card with 12 GB (tuned on an RTX 3060), driver 580 or newer, Docker with the
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html),
about 20 GB of free RAM and about 40 GB of disk for the first build (17 GB afterwards).

```bash
git clone git@github.com:Harrisous/inkling-deploy-rtx-3060-12GB.git
cd inkling-deploy-rtx-3060-12GB
./scripts/init-env.sh          # writes .env: your uid/gid and a random API key
docker compose up -d           # first time: builds the engine (about 10 min) and downloads the model (11.7 GB)
docker compose logs -f         # wait for "Serving on port 8080"
./scripts/smoke.py             # chat, streaming, thinking, tools, pictures, long context: 10 checks
```

The server listens on `http://127.0.0.1:8090` (this computer only). Stop it with `docker compose down`; the model
stays in `./data`.

**No build?** `docker compose -f docker-compose.stock.yml up -d` runs the official Strata image with the settings that
need no patch. It is a little slower (see the table above); everything else on this page applies to it too.

### Talk to it

```bash
API_KEY=$(sed -n 's/^API_KEY=//p' .env)
curl -s http://127.0.0.1:8090/v1/chat/completions \
  -H "Authorization: Bearer $API_KEY" -H "Content-Type: application/json" \
  -d '{"model": "inkling-2-mini-sq-10", "messages": [{"role": "user", "content": "Hello!"}], "max_tokens": 200}'
```

| | |
| --- | --- |
| OpenAI-compatible base URL | `http://127.0.0.1:8090/v1` |
| Anthropic-compatible base URL (Claude Code and others) | `http://127.0.0.1:8090` |
| Model name | `inkling-2-mini-sq-10` |
| API key | the `API_KEY` line of `.env` |

Things worth knowing about the model, from its model card and Strata's notes:

- **Always send `max_tokens`.** The model can get stuck in long reasoning loops.
- **Thinking is on at level "low" unless you say otherwise.** `"reasoning_effort": "none"` answers at once and is what
  the speed numbers here use; `"low"`, `"medium"`, `"high"` think first and return the thinking in
  `reasoning_content`.
- **Sampling defaults to temperature 1.0**, the model card's value. Send `"temperature": 0` for repeatable answers.
- **Pictures** work (`image_url` content parts). They are read on the processor so the card keeps its memory for the
  model: a few seconds per picture.
- **One request at a time.** More are queued, not refused.

## Scripts

| Script | What it does |
| --- | --- |
| `scripts/init-env.sh` | writes `.env` from `.env.example` (`--force` rewrites it and keeps your key) |
| `scripts/status.sh` | what the running engine put where: experts, conversation memory, drafter, free VRAM |
| `scripts/smoke.py` | ten functional checks against the running server |
| `scripts/bench.py` | the speed test behind every number here (`--check` for the six sanity questions) |
| `scripts/bench-all.sh` | starts, measures and stops every configuration in the table above |
| `scripts/summarize.py` | turns `bench/results/*.json` into the table above |
| `scripts/build-engine.sh` | builds the patched engine image by hand (compose does it on the first `up`) |

All of them use only what a bare Ubuntu has: bash, python3 and Docker.

## Why the shipped start is slow on this card

Inkling 2 Mini routes every token through 8 of 128 experts in each of 48 layer visits. Strata's idea is to keep the
experts that are used most in graphics memory and compute the rest on the processor. A 12 GiB card has to hold five
things, and they do not all fit:

| What | Size | If it is not on the card |
| --- | ---: | --- |
| Dense trunk | 1.7 GiB | (always on the card) |
| Experts, all 3,072 | 8.0 GiB | the cold ones are computed on the CPU: small loss |
| Drafter (DFlash 2) and the lookup table it needs | 0.85 GiB | no drafting: half the speed |
| Conversation memory (K/V), 32K tokens | 0.5 GiB in FP8 | read over PCIe for every token: slow on long prompts |
| Working buffers | about 1 GiB | (always on the card) |

Strata 0.2.23 resolves this conservatively, and on this card each of its choices goes the wrong way:

1. **Its planner puts 374 experts in RAM and leaves 1 GiB of the card unused.** By our reading of its arithmetic it
   misses "all experts on the card" by 0.01 GB of its own estimate, and falls back to a plan with large fixed
   reserves.
2. **The engine then refuses the drafter**, because loading it would move experts off the card
   (`DFlash 2 not loaded: it would move part of the model off the card`). The launcher's start-up probe measures
   1.00x and turns drafting off. Result: 40 tok/s.
3. **Forcing the drafter on gets 82 tok/s on short prompts, but** the engine now holds back so much memory for it
   that none of the conversation memory stays on the card. Here the card sits on a PCIe 4.0 **x4** link, and decoding
   after a 4.6K-token prompt drops to 25 tok/s.

The fix is to choose the other way each time: load the drafter, keep the hottest 88% of the experts on the card, and
give the memory that was held back to a 16K-token window of conversation memory.

## What the settings do

`docker-compose.yml` passes these to Strata. `.env` can override any of them.

| Setting | Effect | Without it |
| --- | --- | --- |
| `MODEL=SQ-10` | Strata's 10.47 GB build of the model, the one made for 12 GiB cards | - |
| `KV=fp8` | conversation memory in 8-bit floats: 16 KiB per token instead of 32 | half the window fits on the card |
| `DRAFTING=dflash2` | tells the launcher the drafter is wanted, so it skips its start-up probe | the probe says "off" |
| `draft=on` | the engine loads DFlash 2 even though some experts then live in RAM, and keeps drafting on long prompts | 40 tok/s |
| `vram-experts-gb=7.22` | 7.22 GiB of experts (2,701 of 3,072) on the card: the most the engine places next to the drafter here | the launcher's own, smaller plan |
| `ram-experts-gb=off` | removes the launcher's RAM cap (0.81 GiB, sized for its own plan), so every expert that is not on the card sits in pinned RAM | experts beyond the cap are read from the file; with no RAM tier at all (`=0`) short prompts measured 74 instead of 82 tok/s |
| `STRATA_INK_VERIFY_SHARED_KV=1` | an opt-in of the shipped engine: a verify step reads the part of the conversation memory that is in RAM once, not once per row; the engine checks at start that the results are bit-identical | 31 instead of 54 tok/s past the window |
| `STRATA_INK_KV_WS_RESERVE_MIB=1245` | **patch 1.** How much graphics memory the engine keeps for what it allocates after the conversation memory. Shipped: 1,728 MiB with the drafter, which leaves 0 tokens on the card. 1,245 leaves 16,128 tokens there and 260 MiB free | 25 to 34 tok/s after a 4.6K prompt |
| `STRATA_INK_DFLASH2_CTX_COST_START=window` | **patch 2.** The drafter narrows its window as the context grows and stops at about 24.8K tokens, on the assumption that the conversation memory is in RAM. With `window` that starts where the on-card window ends | 19 instead of 41 tok/s after a 27K prompt |

`docker-compose.stock.yml` has no patch, so it cannot lower that 1,728 MiB. It makes room the only other way, with
fewer experts on the card (`vram-experts-gb=6.75`).

### Variants

Set `STRATA_SET` in `.env` (the lines are in `.env.example`):

- **Balanced (default).** 2,701 experts and a 16K-token window on the card.
- **Short prompts.** 2,741 experts and a 9K-token window: about 2% faster on short prompts, 17 to 20% slower once
  the conversation is longer than the window.

More experts on the card buy a little speed everywhere; a larger window keeps long conversations fast. With 12 GiB
you choose. [docs/tuning-log.md](docs/tuning-log.md) has every measurement and a recipe for re-tuning.

## The engine patches

`engine/patches/` holds two patches against Strata v0.2.23 (commit `4560d037`). Both only add settings: with none of
the new variables set, the patched engine places everything exactly as the shipped one does (checked: same expert
count, same memory ledger, same speed).

| Patch | Adds | Lines changed |
| --- | --- | ---: |
| `0001-inkling-cuda-opt-in-vram-reserve-overrides` | `STRATA_INK_KV_WS_RESERVE_MIB`, `STRATA_INK_HYBRID_RESERVE_MIB`, `STRATA_INK_DFLASH2_RESERVE_MIB`, `STRATA_INK_SAFETY_FLOOR_MIB`, `STRATA_INK_SCREEN_MIN_FREE_MIB`: each replaces one fixed memory reserve with a number of MiB | +43 -4 |
| `0002-inkling-cuda-dflash2-context-cost-follows-kv-window` | `STRATA_INK_DFLASH2_CTX_COST_START` (`window` or a token count) and `STRATA_INK_DFLASH2_CTX_COST_COEF` | +25 -1 |

`engine/Dockerfile` clones Strata at that tag, checks the commit, applies the patches, compiles `strata-inkling` for
the RTX 30 architecture only, and packages it with Strata's own `package_engine.py` as a local, unsigned engine
package. That replaces the signed package inside a copy of the official image; the official image itself is not
touched and stays available through `docker-compose.stock.yml`. Other cards: `CUDA_ARCHS="86;89"` in `.env`.

When Strata releases a new version, the tuned numbers and possibly the patches need another look: change the tag,
the commit and the image names, rebuild, and run `./scripts/bench-all.sh`.

## The test machine

| | |
| --- | --- |
| Graphics card | NVIDIA GeForce RTX 3060 12 GB (sm_86), driver 595.91, on a **PCIe 4.0 x4** link |
| Processor, memory | AMD Ryzen 7 8845HS (8 cores, AVX-512), 78 GiB RAM |
| System | Ubuntu 24.04, kernel 7.0, Docker 29.3, NVIDIA Container Toolkit 1.20 |
| Software | Strata 0.2.23, Inkling engine 0.1.70, model pack `Inkling-2-Mini-SQ-10.strata`, drafter `dflash2.safetensors` (0.55 GB) |

The x4 link matters: it is what makes memory in RAM expensive here. On a card in an x16 slot the shipped
configuration loses less on long prompts, and the gain from this repository is smaller there.

While it generates, the engine keeps 6 to 8 processor cores busy; the container holds about 11 GiB of RAM, idle or not.

## How this compares with other ways to run the model

Before tuning, a survey of what others had published for this model on 12 GB cards
([docs/prior-art.md](docs/prior-art.md)) found 45 to 67 tok/s as the best numbers on a real RTX 3060, all without a
working drafter, and nobody running Strata 0.2.23 with DFlash 2 on this card.

Those numbers are other people's, on their prompts, and were not re-measured here. Two routes were then run on this
card with this repository's benchmark (same prompts, temperature 0, one request at a time):

| On this RTX 3060 12 GB | code | chat | count | json | **mean** | after 4.6K | after 13.5K | after 27K |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| This repository (Strata, SQ-10, DFlash 2) | 71.4 | 63.6 | 134.9 | 78.8 | **87.1** | 73.6 | 69.1 | 41.3 |
| `csaben/llama.cpp` `inkling-3090` fork, 2-bit GGUF, no drafter | 115.5 | 117.9 | 116.4 | 115.5 | **116.3** | 101.0 | 96.4 | 89.3 |
| Same fork with its DSpark drafter (adaptive) | 112.3 | 115.4 | 113.1 | 112.7 | **113.4** | 99.5 | 94.1 | - |
| Mainline llama.cpp b12826, UD-Q2_K_XL, DFlash 2 | 81.0 | 56.8 | 78.1 | 77.5 | **73.4** | 66.6 | 65.8 | - |

**The fork is faster than this repository on this card**: by a third on short prompts (116 against 87 tok/s), by 37 to
40% after a 4.6K- or 13.5K-token document, and by more than twice after 27K. It also reads prompts 1.55 times as fast.
The fork's rows are at a 16K-token context, its 27K figure from a run at 32K; up to 48K fits on the card (64K does
not load). Its drafter does not help here: it switches itself
off. Mainline llama.cpp is slower than this repository, with or without a drafter.

This repository is ahead in three cases:

- **Highly predictable text.** On "count" Strata's drafter gives 135 tok/s against the fork's 116.
- **Answers without thinking.** Asked for no thinking, Strata answers directly. llama.cpp (the fork and mainline) still
  lets the model think first, 45 to 205 tokens on the six one-line sanity questions. The fork's row above is with
  thinking forced off by banning the thinking token, which matches the kind of text Strata produced but is a hack: it
  got 4 of the 6 sanity questions right, against 6 of 6 for Strata (and 6 of 6 for the fork when it is left to think).
- **Images.** The fork's branch has no vision support.

Not compared: answer quality. The fork runs a 2-bit quantization and Strata a different one (SQ-10); nothing beyond
the sanity questions and the hidden code was checked for either. The full table, commands, versions and what could not
be run are in [docs/prior-art.md](docs/prior-art.md#measured-here-2026-11-28).

## Quality

SQ-10 is a quantized build. Strata's model card measures that it picks the same next word as the original model
92.35% of the time on its test prompts (89.79% on WikiText-2), against 96.68% for the 14 GB SQ-15 and 100% for the
19 GB SQ-20, which do not fit a 12 GB card with a drafter.

The settings here change arithmetic in small ways (8-bit conversation memory, cold experts on the CPU, the drafter's
verify pass), so a greedy answer can differ from the shipped configuration's after some tens of tokens, as it also
does between two of Strata's own configurations. What was checked for every configuration: six fixed questions
(6 of 6 right in all), and a code hidden in the middle of 4.6K-, 13.5K- and 27K-token documents (found in all).
Nothing larger than that was measured.

## Troubleshooting

- **`API_KEY is not set`**: run `./scripts/init-env.sh`.
- **Port 8090 is taken**: set `HOST_PORT` in `.env`.
- **The first `up` seems to hang**: it is building (`docker compose build` shows it) or downloading the model
  (`docker compose logs -f` prints the progress; a broken download resumes).
- **It starts but is slow**: run `./scripts/status.sh`. You want about 2,700 experts and about 16,000 tokens of
  conversation memory on the card and a `DFlash 2 drafter on` line. If another program holds graphics memory, the
  engine shrinks the window first and then the experts.
- **Out of memory at start, or the engine dies on a long request**: something else is using the card, or the
  settings leave too little free. Raise `STRATA_INK_KV_WS_RESERVE_MIB` by 100 or 200, or use the stock compose file.
- **Old settings seem to stick**: settings are saved as a preset in `./data`. `docker compose run --rm inkling strata
  launch --delete-preset docker` forgets them; the model files stay.
- **Where are the logs?** `docker compose logs` for the launcher, `data/state/strata/launch/docker.engine.log` for
  the engine.

## Layout

```
docker-compose.yml         the patched engine (default)
docker-compose.stock.yml   the official image, no build
.env.example               every setting, with comments
engine/                    Dockerfile and patches for the engine build
scripts/                   init, status, smoke test, benchmark
bench/results/             the measurements behind the table above
bench/llamacpp/            scripts for the llama.cpp comparison runs
docs/prior-art.md          what others measured before this
docs/tuning-log.md         every experiment, and how to re-tune
data/                      model files, presets, logs (not in git)
```

## Credits and licences

- [Inkling 2 Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini) by Thinking Machines Lab, Apache 2.0, with a
  [Model Acceptable Use Policy](https://thinkingmachines.ai/model-acceptable-use-policy/).
- [Strata](https://github.com/Niko1221/Strata) by Niko1221 and contributors, MIT. The `.strata` packs are from
  [strata-engine/Inkling-2-Mini-Strata](https://huggingface.co/strata-engine/Inkling-2-Mini-Strata).
- DFlash 2 drafter weights by [incoai](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2), Apache 2.0; Strata's
  port is by tjm8874.
- The patches in `engine/patches` modify Strata's source and carry its MIT licence.
