# Prior art: Inkling 2 Mini on 12 GB-class NVIDIA cards

A survey made on 2026-11-27, one week after the model's release, before any tuning in this repository. It answers one
question: how have people run [Inkling 2 Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini) on cards like the
RTX 3060 12 GB, and how fast?

Every number in the survey tables is somebody else's measurement, on their hardware, with their prompts. Two routes
were later run on this repository's own card with its own benchmark: see [Measured here](#measured-here-2026-11-28).
`card` = the model card or the engine author's own docs, `3P` = a third party, `2nd` = a third party quoting someone else.

## The model in one paragraph

26.4B parameters, 3.4B active per token (5.4B counting the repeated passes). A looped mixture-of-experts transformer: 24
layers of weights, the middle 12 run three times, so 48 layer visits per token; each visit routes a token to 8 of 128
experts. The official checkpoint is about 20 GB in mixed NVFP4 / MXFP8. Thinking Machines Lab recommends 32 GB of VRAM;
on 12 GB every approach is some mix of heavier quantization and keeping part of the model off the card.

## Measured on a real RTX 3060 12 GB

| Approach | Model file | Drafter | Decode tok/s | Source |
| --- | --- | --- | ---: | --- |
| RustingStrata (Rust GGUF engine; repository not found) | Unsloth UD-IQ2_XXS 8.49 GB, all on the card | none stated | 59.0 at 0.5K context | 2nd, [llamaperf.com](https://llamaperf.com/gpu/rtx-3060-12gb) |
| PolyStrata, reporter's private build (`--cache-bias 0.2 --kv k8v4`; lossy: biases routing) | UD-Q4_K_XL / UD-Q3_K_XL, about 1,200 of 3,072 experts on the card | off | 57.9 / 67.5 | 3P, [PolyStrata issue 256](https://github.com/simplexai-labs/PolyStrata/issues/256) |
| NInfer-all, experts in pinned RAM | WaveCut UD-IQ4_XS `.ninfer` 16.0 GiB | DSpark | 47.4 plain, 48.8 drafted, 42.3 after 10K tokens | card, [ninfer-all docs](https://github.com/iamwavecut/ninfer-all/blob/master/docs/inkling2.md) |
| Betelgeuse v0.7.0 (repository not found) | original checkpoint, expert streaming | none | 45.3 median, 42 at 16K | 2nd, [agihunt.info](https://agihunt.info/p/1a219137dbc40d716d58154912d) |
| llama.cpp, early build, all on the card | UD-IQ2_XXS 8.49 GB | none | about 41 | 2nd, [aliteq.com](https://aliteq.com/can-you-run-inkling-2-mini-locally) |
| Strata 0.2.20 (engine 0.1.66) | SQ-10, `--max-context 65536 --kv k8v8` | DSpark | 28 to 38 (i5-7600) | 3P, [Strata issue 6789](https://github.com/Niko1221/Strata/issues/6789) |
| llama.cpp mainline, loop core on the card | UD-Q4_K_XL 17.6 GB, `-ot` override | none | 29.2 (`--fit`: 18.1) | 3P, [llama.cpp issue 33040](https://github.com/ggml-org/llama.cpp/issues/33040) |
| llama.cpp (Unsloth build), Windows | UD-Q4_K_XL | DSpark | 22.5 plain, 15 to 23 drafted | 3P, [jjh-inkling-2-mini-12gb](https://github.com/jakejharris/jjh-inkling-2-mini-12gb) |

Nobody had published Strata 0.2.23 with the DFlash 2 drafter on a real RTX 3060 12 GB. The best published numbers on
this card were 45 to 67 tok/s, all of them plain decoding or with a drafter that gained a few percent at most.

## Other 12 GB or Ampere cards (for scale, not for comparison)

| Approach | Model file | Drafter | Decode tok/s | Hardware | Source |
| --- | --- | --- | ---: | --- | --- |
| csaben/llama.cpp `inkling-3090` fork | arelius `Q2K-Q2_0` GGUF 9.25 GiB (perplexity +3.8%) | DSpark, windowed verify | 210 to 241 plain; 225 to 351 drafted | RTX 3090 | card, [clark.saben.org](https://clark.saben.org/looping-on-a-3090) |
| nahcmon/inkling-fast-llama.cpp | `fast-9.3-tuned` GGUF 9.24 GB, all on the card | none (DSpark was slower) | 76.7 to 83.6; 56 after 48K | RTX 3080 Ti 12 GB, Windows | card, [HF nahcmon](https://huggingface.co/nahcmon/Inkling-2-Mini-fast-GGUF) |
| PolyStrata v0.2.20-poly | UD-Q4_K_XL, hybrid | none | 71.6 to 74.7 | RTX 4070 12 GB | 3P, [carteakey.dev](https://carteakey.dev/blog/local-inference/optimizing-inkling-2-mini-on-an-rtx-4070/) |
| Strata 0.2.23 | SQ-10 | auto | 66.6 to 75.8 after removing GUI expert caps | RTX 5070 12 GB | 3P, Strata issue 6998 |
| Strata 0.2.23, local build | SQ-10, fully resident | none / DSpark / DFlash 2 | 22.8 / 46.5 / 64.9 on short code; 21.4 on a 5.3K prompt | Tesla T4 16 GB | 3P, Strata issue 7361 |
| Strata 0.2.23 | SQv2-20 | DFlash 2 | 80.6 to 146.4 short; 66 to 109 at 17K | RTX 3090 | 3P, Strata issue 7329 |
| Strata 0.2.23 | SQ-10, hybrid | DFlash 2 refused, DSpark by variable | 26.1 plain, 28 to 29 drafted | RTX 3070 8 GB | 3P, Strata issue 7329 |
| llamAmpere v0.7.5 `--preset 12ink` | `ATX-12GB-4.2bpw` GGUF 13.54 GB | off | 60 to 62 | RTX 3090 capped to 12 GB | card, [JakeATX/llamAmpere](https://github.com/JakeATX/llamAmpere) |
| Strata's own card for the packs | SQ-10 | DSpark era, then DFlash 2 | 93.9 to 119.5 | RTX 5070 12 GB (Blackwell, native FP4) | card, [strata-engine/Inkling-2-Mini-Strata](https://huggingface.co/strata-engine/Inkling-2-Mini-Strata) |

Numbers from RTX 50 cards do not carry over: they have native FP4 tensor-core kernels and 1.4 to 5 times the memory
bandwidth of an RTX 3060.

Not usable on a 12 GB RTX 30 card at the time of the survey: Basalt (sm_120 only), gr8 / exlr8 (Blackwell, 12.6 GB
device image), vLLM / SGLang / TokenSpeed (the 20 GB checkpoint; 24 GB in practice).

## What the survey suggested, and what was not tested

1. **Strata SQ-10 + DFlash 2** was the only route with a large reported drafter gain on older cards (2.8x on a T4,
   +82% on a 3090), but only when the model stays on the card. That is the route this repository takes.
2. **The csaben `inkling-3090` llama.cpp fork** has the highest numbers on any Ampere card. It is bandwidth-bound, and
   the RTX 3060 has 38% of a 3090's bandwidth, so 65 to 90 tok/s plain was the guess at survey time. It was run here
   the next day and does better than the guess: about 116 tok/s plain, faster than this repository's Strata setup on
   three of the four short prompts and after every document ([Measured here](#measured-here-2026-11-28)).
3. NInfer-all is the only alternative with a first-party RTX 3060 number (47 to 49 tok/s at 4-bit quality).

## Measured here (2026-11-28)

The two llama.cpp routes were run on this repository's test machine (RTX 3060 12 GB on a PCIe 4.0 x4 link, driver
595.91) with this repository's benchmark, `scripts/bench.py`: one request at a time, temperature 0, 256 tokens per short
prompt, median of 3 rounds, then a 4.6K- and a 13.5K-token document. The Strata service was stopped for each run; every
server was started fresh, so no prompt was cached.

Decode speed in tokens per second. The first row is this repository's default (`bench/results/patched.json`).

| Configuration | card memory | code | chat | count | json | **mean** | after 4.6K | after 13.5K | read tok/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Strata 0.2.23 patched, SQ-10 + DFlash 2 (this repository) | 11.4 GiB | 71.4 | 63.6 | 134.9 | 78.8 | **87.1** | 73.6 | 69.1 | 765 |
| csaben fork, plain, thinking forced off (`fork-plain-nothink`) | 10.0 GiB | 115.5 | 117.9 | 116.4 | 115.5 | **116.3** | 101.0 | 96.4 | 1188 |
| csaben fork, plain, thinking as the server does it (`fork-plain`) | 10.0 GiB | 115.4 | 116.3 | 116.1 | 116.0 | **116.0** | 101.5 | 96.6 | 1188 |
| csaben fork, plain, `-c 32768` (`fork-plain-32k-nothink`) | 10.7 GiB | 115.5 | 118.0 | 116.1 | 116.1 | **116.4** | 101.5 | 96.7 | 1188 |
| csaben fork + DSpark, adaptive, thinking forced off (`fork-dspark-nothink`) | 11.2 GiB | 112.3 | 115.4 | 113.1 | 112.7 | **113.4** | 99.5 | 94.1 | 1097 |
| csaben fork + DSpark, adaptive, thinking (`fork-dspark`) | 11.2 GiB | 113.6 | 112.9 | 131.3 | 111.5 | **117.4** | 98.2 | 97.7 | 1098 |
| csaben fork + DSpark, always drafting (`fork-dspark-forced-nothink`) | 11.2 GiB | 110.0 | 71.5 | 142.0 | 105.8 | **107.3** | 103.1 | 93.8 | 1094 |
| mainline b12826, UD-Q2_K_XL, plain (`mainline-plain-nothink`) | 9.2 GiB | 52.1 | 53.1 | 51.7* | 52.1 | **52.3** | 48.8 | 46.7 | 718 |
| mainline b12826 + DFlash 2 (`mainline-dflash2-nothink`) | 10.6 GiB | 81.0 | 56.8 | 78.1* | 77.5 | **73.4** | 66.6 | 65.8 | 721 |
| mainline b12826 + DSpark (`mainline-dspark-nothink`) | 10.6 GiB | 72.6 | 49.5 | 79.7* | 75.7 | **69.4** | 65.2 | 66.2 | 722 |

"read tok/s" is how fast the 13.5K-token document was read. `*` = the server's own timing: with the thinking token
banned, mainline answered the count prompt in a block the API returned as empty text, so `bench.py` had no stream to
time and `summarize.py` prints `-` (and a mean over three prompts: 52.4, 71.8, 65.9).

**What it says**

- **The csaben fork is the fastest way measured to decode this model on this card**: 116 tok/s plain against 87 for
  the Strata setup (+34% on the mean), 101 against 74 after a 4.6K-token document, 96 against 69 after 13.5K, and in the
  32K run 89.3 against 41.3 after 27K. It also reads prompts 1.55 times as fast (1,188 against 765 tok/s) and has a
  shorter time to first token (0.10 to 0.16 s against 0.26 to 0.29 s).
- **Strata is ahead only on the most predictable text**: 134.9 against 116.4 on "count". The fork's speed barely depends
  on the text (115 to 118); Strata's depends on how well DFlash 2 guesses (64 to 135).
- **The fork's drafter does not pay on this card.** With the author's adaptive switch, DSpark drafts a few tokens, sees
  it is losing and stops (112 to 115, a little under plain); it stays on only for the counting text of the thinking
  run (131). Forced on, it gains on "count" (142) and loses everywhere else (chat 71.5). The 210-to-351 range on an
  RTX 3090 does not carry over; the plain number scales by 0.5.
- **Mainline llama.cpp with everything on the card is slower than Strata** on this card: 52 plain, 73 with DFlash 2, 69
  with DSpark.
- **Memory** ("card memory" is `nvidia-smi` after the benchmark): the fork loads at `-c 16384` (9.8 GiB at load),
  `-c 32768` (10.5 GiB) and `-c 49152` (11.2 GiB); `-c 65536` fails (`cudaMalloc failed: out of memory` for a 1.8 GiB
  buffer). With the drafter it loads at 16K (11.1 GiB at load) and not at 32K.

**What the speed table does not say**

- **Thinking cannot be switched off cleanly in llama.cpp for this model.** `bench.py` sends `reasoning_effort: "none"`.
  The fork drops it (the prompt then says `Thinking effort level: 0.9`); mainline renders `Thinking effort level: 0`
  correctly; in both, the model still opens a thinking block, with either GGUF. Strata answers the same request with
  no thinking. Two things were done about it and both are in the table:
  - *thinking*: the request as `bench.py` sends it. All 256 measured tokens are thinking text. The six sanity questions
    score 3 of 6 because the 64-token budget runs out before the answer; with a 600-token budget the fork answers
    6 of 6, after 45 to 205 thinking tokens (0.5 to 1.9 s per question).
  - *thinking forced off*: level 0 set as the server default (`--chat-template-kwargs`) and the `<|content_thinking|>`
    token banned (`--logit-bias 200008-100`), `bench.py --effort ""`. The four speed prompts then produce the same kind
    of text as on Strata (code, prose, numbers, JSON), which makes this the like-for-like speed row. It is a hack and
    it shows on one-word answers: 4 of 6 on the fork (two empty answers), 5 of 6 on mainline, against 6 of 6 on Strata.
- **Quality was not compared.** The fork's file is a 2-bit quantization (its author reports +3.8% perplexity against
  the 4-bit file); SQ-10 is a different quantization with its own measure (see the README's Quality section). Only
  the sanity questions and the hidden code were checked here. The hidden code was found by the fork with thinking
  forced off (4.6K, 13.5K and 27K); with thinking, the fork declined to state it ("known only to the harbour master"),
  and so did mainline's UD-Q2_K_XL in every run. Strata's SQ-10 states it.
- The fork's branch has no vision support; the Strata setup here runs the vision tower on the CPU.

**Versions and files**

| | |
| --- | --- |
| csaben fork | `https://github.com/csaben/llama.cpp`, branch `inkling-3090`, commit `e9b0b1e6909e` (2026-11-27), built in `nvidia/cuda:13.0.0-devel-ubuntu24.04` for sm_86 |
| fork model | `arelius/Inkling-2-Mini-Q2-3090-GGUF`, `Inkling-2-Mini-Q2K-Q2_0.gguf`, 9,938,847,648 bytes |
| fork drafter | `unsloth/Inkling-2-Mini-GGUF`, `dspark-Inkling-2-Mini-Q8_0_Old.gguf`, 402,278,560 bytes |
| mainline | `ghcr.io/ggml-org/llama.cpp:server-cuda13-b12826` (build 12826, commit `8e23278c7`) |
| mainline model | `unsloth/Inkling-2-Mini-GGUF`, `Inkling-2-Mini-UD-Q2_K_XL.gguf`, 9,138,716,608 bytes |
| mainline drafters | `maternion/Inkling-2-Mini-DFlash2-GGUF`, `Inkling-2-Mini-DFlash2-Draft-Q8_0.gguf`; `unsloth/Inkling-2-Mini-GGUF`, `dspark-Inkling-2-Mini-Q8_0.gguf` (503,889,952 bytes) |

**Commands** (the scripts are in [`bench/llamacpp/`](../bench/llamacpp); models go under `data/llamacpp/`)

```bash
# files: fork-q2/, dspark/, unsloth-q2/, dflash2/ under data/llamacpp, one file each from the table above
git clone --depth 1 -b inkling-3090 https://github.com/csaben/llama.cpp data/llamacpp/src/llama.cpp-inkling-3090

# build (no toolchain on the host): the image is the CUDA devel image plus cmake
docker build -t llamacpp-build:cuda13 -f bench/llamacpp/Dockerfile.build bench/llamacpp
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -v "$PWD/data/llamacpp/src/llama.cpp-inkling-3090:/src" -v "$PWD/bench/llamacpp/build-fork.sh:/build-fork.sh:ro" \
  llamacpp-build:cuda13 /build-fork.sh
#   = cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=86 -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF \
#           -DCMAKE_EXE_LINKER_FLAGS=-Wl,-rpath-link,/usr/local/cuda/compat
#     cmake --build build -j 14 --target llama-server llama-bench

docker compose down                                   # only one model fits the card
bench/llamacpp/run-fork.sh 16384 plain nothink        # serves on 127.0.0.1:8091
bench/llamacpp/wait-up.sh
bench/llamacpp/bench-one.sh fork-plain-nothink ""     # sanity, speed, start-up summary -> bench/results/
docker rm -f llamacpp-bench
docker compose up -d
```

What `run-fork.sh` starts, in full:

```bash
# env: LLAMA_INKLING_CTRL_F16=1 IK_BATCH_MESSAGES=1 IK_SEGMENTED_IQ4=1 IK_SEGMENTED_Q6=1 IK_MIX_SPECIALIZE=1 IK_CTRL_APPLY8=1
llama-server -m Inkling-2-Mini-Q2K-Q2_0.gguf -ngl 99 -fa on -ctk q8_0 -ctv q8_0 -c 16384 -np 1 --backend-sampling
#   dspark:   env IK_MR=1 LLAMA_DSPARK_ADAPTIVE=1 (0 for "always drafting"), plus
#             --spec-type draft-dspark --spec-draft-model dspark-Inkling-2-Mini-Q8_0_Old.gguf --spec-draft-n-max 3 --spec-draft-p-min 0
#   nothink:  --chat-template-kwargs '{"reasoning_effort":"none"}' --logit-bias 200008-100
```

| Result file | Start | Benchmark |
| --- | --- | --- |
| `fork-plain-nothink` | `run-fork.sh 16384 plain nothink` | `bench-one.sh fork-plain-nothink ""` |
| `fork-plain` | `run-fork.sh 16384 plain think` | `bench-one.sh fork-plain none` |
| `fork-plain-32k-nothink` | `run-fork.sh 32768 plain nothink` | `LONGS=4000,12000,24000 bench-one.sh fork-plain-32k-nothink ""` |
| `fork-dspark-nothink` | `run-fork.sh 16384 dspark nothink` | `bench-one.sh fork-dspark-nothink ""` |
| `fork-dspark` | `run-fork.sh 16384 dspark think` | `bench-one.sh fork-dspark none` |
| `fork-dspark-forced-nothink` | `ADAPTIVE=0 run-fork.sh 16384 dspark nothink` | `bench-one.sh fork-dspark-forced-nothink ""` |
| `mainline-{plain,dflash2,dspark}-nothink` | `EXTRA_ARGS="--logit-bias 200008-100" run-mainline.sh 16384 {plain,dflash2,dspark}` | `bench-one.sh mainline-…-nothink none` |

`bench-one.sh <label> <effort>` runs `scripts/bench.py --check` and
`scripts/bench.py --rounds 3 --long-tokens 4000,12000` with `--url http://127.0.0.1:8091 --key none --effort <effort>`.

**What differed from the fork's write-up, and what could not be run**

- The build as published does not link in the CUDA devel image: `libggml-cuda.so` needs the driver library
  (`cuMemCreate` and others, for the branch's memory pool) and the linker does not find `libcuda.so.1`. The
  `-rpath-link` flag above fixes it; nothing in the source was changed.
- The drafter at the root of the Unsloth repository (`dspark-Inkling-2-Mini-Q8_0.gguf`, the newer mainline format) does
  not load in the fork (`tensor 'joint_proj.weight' has wrong shape; expected 2816, 768, got 5120, 768`). The older
  `dspark-Inkling-2-Mini-Q8_0_Old.gguf` loads and was used.
- `-c 65536`, the context of the write-up's launch line, does not fit 12 GB. The fork with its drafter was not
  measured above 16K context, and no fork run above `-c 32768` was timed.
- Not run: the fork's 4-bit and Q6_K files (17 GB and more, larger than the card), its two-GPU branches, its `uvx`
  launcher (the host has no `uv`), `llama-bench`, any temperature other than 0, and any quality measurement.
- The Strata numbers in the first row are from 2026-11-28 00:29, 19 hours before these runs, not re-measured alongside.

## Known problems other people hit (useful when something breaks)

- Strata: `"drafting": "auto"` silently becomes `--draft off` on small cards; the log line is `DFlash 2 not loaded: it
  would move part of the model off the card`. `--draft on` forces it (issue 7329).
- Strata: prompts of about 5K tokens decode without drafting on engine 0.1.70 (issue 7361). This repository's second
  patch addresses the cause on cards that keep a conversation-memory window in VRAM.
- Strata: GUI-written `--vram-experts-gb` caps throttle 12 GB cards (issue 6998).
- llama.cpp: before build b12642, loop-layer experts on the CPU gave garbage; before b12801 the compute buffer grows
  with context times `-ub`; `--fit` and `-ncmoe` do not know about the loop, so layers 6 to 17 must be kept on the card
  by hand.
- Drafters in general: on 12 GB the drafter and its memory evict experts, which is why most reports above show little
  or no gain from DSpark.
