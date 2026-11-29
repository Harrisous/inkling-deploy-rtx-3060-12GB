# Prior art: Inkling 2 Mini on 12 GB-class NVIDIA cards

A survey made on 2026-11-27, one week after the model's release, before any tuning in this repository. It answers one
question: how have people run [Inkling 2 Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini) on cards like the
RTX 3060 12 GB, and how fast?

Every number below is somebody else's measurement, on their hardware, with their prompts. None of it was re-measured here.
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
   the RTX 3060 has 38% of a 3090's bandwidth, so 65 to 90 tok/s plain is a plausible guess. **It was not run here**, on
   this card or any other, so this repository does not claim to beat it.
3. NInfer-all is the only alternative with a first-party RTX 3060 number (47 to 49 tok/s at 4-bit quality).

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
