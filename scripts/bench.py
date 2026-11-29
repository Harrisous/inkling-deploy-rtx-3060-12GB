#!/usr/bin/env python3
"""Speed and sanity benchmark for the Inkling 2 Mini server (OpenAI-compatible API).

Standard library only, so it runs on a host that has nothing but python3.

    ./scripts/bench.py                      # speed: 4 short prompt kinds, 3 rounds each
    ./scripts/bench.py --check              # sanity: six fixed questions, greedy, must be right
    ./scripts/bench.py --long               # also a ~4K-token document prompt (prompt reading speed)
    ./scripts/bench.py --long-tokens 4000,12000,24000   # documents of several sizes, one after another
    ./scripts/bench.py --label drafter-on --out bench/raw/drafter-on.json

What is measured, per request (everything is streamed, so the first token's time is real):
  ttft_s        time from sending the request to the first streamed token
  decode_tps    (completion_tokens - 1) / (time of last token - time of first token)
  e2e_tps       completion_tokens / (whole request time): what a user feels on a short prompt
  prompt_tps    prompt_tokens / ttft_s (only meaningful for the long prompt, and only when not cached)

Requests are sent one at a time, with thinking off and temperature 0 unless you say otherwise, so two runs of
the same server give the same text and the numbers of two configurations can be compared.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import statistics
import sys
import time
import urllib.parse
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# ---- workload ---------------------------------------------------------------------------------------------------------
# Four kinds of short prompt, the same kinds the engine's own release notes report (code, counting, chat, JSON).
PROMPTS = {
    "code": (
        "Write a Python module that implements an LRU cache class with get, put and delete methods, "
        "O(1) for each, using a doubly linked list and a dict. Include type hints and docstrings. "
        "Only output the code."
    ),
    "chat": (
        "Explain to a curious teenager why the sky is blue during the day and red at sunset. "
        "Write four short paragraphs in plain language."
    ),
    "count": "Count from 1 to 150. Write one number per line and nothing else.",
    "json": (
        "Output a JSON array with 12 objects describing fictional books. Each object has the keys "
        "title, author, year (integer), genre and rating (float, one decimal). Output only the JSON."
    ),
}

# Six fixed questions with one right answer each (the kind of check the engine's release grid runs).
CHECKS = [
    ("What is the capital of Australia? Answer with one word.", ["canberra"]),
    ("What is 17 times 23? Answer with the number only.", ["391"]),
    ("What is the chemical symbol for gold? Answer with the symbol only.", ["au"]),
    ("How many days are there in a leap year? Answer with the number only.", ["366"]),
    ("Which planet is the largest in our solar system? Answer with one word.", ["jupiter"]),
    ("Spell the word 'strata' backwards. Answer with the reversed word only.", ["atarts"]),
]

FILLER_SENTENCES = [
    "The harbour office keeps a ledger of every vessel that ties up at the northern quay.",
    "Each entry lists the tonnage, the flag, the cargo and the name of the pilot who brought the ship in.",
    "On foggy mornings the pilots wait at the breakwater until the bell on the outer buoy can be heard.",
    "The customs clerk stamps the manifest in blue ink and files a copy in the long oak cabinet.",
    "Fishing boats are exempt from the quay fee between the first of March and the end of October.",
    "A lamp is lit on the signal tower whenever the tide gauge reads more than four metres.",
    "The ferry to the outer islands leaves twice a day and carries mail, livestock and schoolchildren.",
    "Repairs to the slipway are paid from the harbour fund, which the town council votes on every spring.",
]


def long_document(target_tokens: int) -> tuple[str, str]:
    """A document of roughly `target_tokens` tokens with one sentence hidden in the middle, and its secret."""
    secret = "KESTREL-4471"
    needle = f"The storeroom on the upper floor is opened with the code {secret}, which only the harbour master knows."
    # English prose runs close to 4.3 characters per token with this tokenizer family; aim slightly low.
    target_chars = int(target_tokens * 4.3)
    lines, n, i = [], 0, 0
    while n < target_chars:
        s = f"[{i + 1}] " + FILLER_SENTENCES[i % len(FILLER_SENTENCES)]
        lines.append(s)
        n += len(s) + 1
        i += 1
    lines.insert(len(lines) // 2, needle)
    doc = "\n".join(lines)
    question = (
        "Below is the harbour office's handbook.\n\n" + doc +
        "\n\nFirst state the code that opens the storeroom on the upper floor. "
        "Then summarise the handbook in about 120 words."
    )
    return question, secret


# ---- HTTP -------------------------------------------------------------------------------------------------------------
def read_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    except OSError:
        pass
    return out


def connect(url: str, timeout: float) -> tuple[http.client.HTTPConnection, str]:
    u = urllib.parse.urlsplit(url)
    cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    return cls(u.hostname, u.port or (443 if u.scheme == "https" else 80), timeout=timeout), u.path.rstrip("/")


def get_json(url: str, path: str, key: str, timeout: float = 15.0):
    conn, base = connect(url, timeout)
    try:
        conn.request("GET", base + path, headers={"Authorization": f"Bearer {key}"} if key else {})
        r = conn.getresponse()
        body = r.read()
        if r.status != 200:
            raise RuntimeError(f"GET {path} -> HTTP {r.status}: {body[:200]!r}")
        return json.loads(body)
    finally:
        conn.close()


def chat(url: str, key: str, model: str, prompt: str, *, max_tokens: int, temperature: float,
         effort: str | None, timeout: float, extra: dict | None = None) -> dict:
    """One streamed chat completion. Returns timings, token counts and the text."""
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if effort is not None:
        body["reasoning_effort"] = effort
    if extra:
        body.update(extra)
    payload = json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if key:
        headers["Authorization"] = f"Bearer {key}"

    conn, base = connect(url, timeout)
    text, reasoning = [], []
    usage, timings, finish = None, None, None
    t_first = t_last = None
    n_events = 0
    t0 = time.perf_counter()
    try:
        conn.request("POST", base + "/v1/chat/completions", body=payload, headers=headers)
        r = conn.getresponse()
        if r.status != 200:
            raise RuntimeError(f"HTTP {r.status}: {r.read()[:400]!r}")
        while True:
            raw = r.readline()
            if not raw:
                break
            line = raw.strip()
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                break
            try:
                ev = json.loads(data)
            except ValueError:
                continue
            now = time.perf_counter()
            if isinstance(ev.get("usage"), dict):
                usage = ev["usage"]
            if isinstance(ev.get("timings"), dict):
                timings = ev["timings"]
            for ch in ev.get("choices") or []:
                d = ch.get("delta") or {}
                piece = d.get("content") or ""
                think = d.get("reasoning_content") or d.get("reasoning") or ""
                if piece or think:
                    n_events += 1
                    if t_first is None:
                        t_first = now
                    t_last = now
                    if piece:
                        text.append(piece)
                    if think:
                        reasoning.append(think)
                if ch.get("finish_reason"):
                    finish = ch["finish_reason"]
    finally:
        conn.close()
    t_end = time.perf_counter()

    usage = usage or {}
    c_tok = int(usage.get("completion_tokens") or 0)
    p_tok = int(usage.get("prompt_tokens") or 0)
    cached = int(((usage.get("prompt_tokens_details") or {}).get("cached_tokens")) or 0)
    ttft = (t_first - t0) if t_first is not None else None
    gen_s = (t_last - t_first) if (t_first is not None and t_last is not None) else None
    out = {
        "prompt_tokens": p_tok,
        "cached_tokens": cached,
        "completion_tokens": c_tok,
        "reasoning_tokens": int(((usage.get("completion_tokens_details") or {}).get("reasoning_tokens")) or 0),
        "stream_events": n_events,
        "ttft_s": ttft,
        "gen_s": gen_s,
        "total_s": t_end - t0,
        "decode_tps": ((c_tok - 1) / gen_s) if (gen_s and gen_s > 0 and c_tok > 1) else None,
        "e2e_tps": (c_tok / (t_end - t0)) if c_tok else None,
        "prompt_tps": (p_tok / ttft) if (ttft and ttft > 0 and p_tok) else None,
        "finish_reason": finish,
        "text": "".join(text),
        "reasoning_chars": sum(len(x) for x in reasoning),
    }
    if timings:
        out["server_timings"] = timings
    return out


# ---- reporting --------------------------------------------------------------------------------------------------------
def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def fmt(x, nd=1):
    return "-" if x is None else f"{x:.{nd}f}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default=None, help="server address (default: http://127.0.0.1:$HOST_PORT from .env, else :8090)")
    ap.add_argument("--key", default=None, help="API key (default: $API_KEY, else the one in .env)")
    ap.add_argument("--model", default=None, help="model id (default: the first one /v1/models lists)")
    ap.add_argument("--rounds", type=int, default=3, help="measured rounds per prompt (default 3)")
    ap.add_argument("--max-tokens", type=int, default=256, help="tokens generated per request (default 256)")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--effort", default="none", help="reasoning_effort sent with every request (default none = thinking off)")
    ap.add_argument("--kinds", default=",".join(PROMPTS), help="comma-separated prompt kinds (default: all; 'none' skips the short prompts)")
    ap.add_argument("--long", action="store_true", help="also time a long document prompt (prompt reading speed)")
    ap.add_argument("--long-tokens", default=None, metavar="N[,N...]",
                    help="approximate size(s) of the long prompt in tokens, comma separated (implies --long; default 4000)")
    ap.add_argument("--check", action="store_true", help="run the six sanity questions instead of the speed test")
    ap.add_argument("--no-warmup", action="store_true")
    ap.add_argument("--wait", type=float, default=0.0, metavar="SECONDS",
                    help="wait up to this long for the server to list a model (it may still be loading)")
    ap.add_argument("--timeout", type=float, default=600.0)
    ap.add_argument("--label", default="", help="a name for this configuration, stored in the output")
    ap.add_argument("--out", default=None, help="write the full result as JSON to this file")
    ap.add_argument("--quiet", action="store_true", help="print only the summary table")
    a = ap.parse_args()

    env = read_env_file(REPO / ".env")
    url = a.url or f"http://127.0.0.1:{env.get('HOST_PORT', '8090')}"
    key = a.key or os.environ.get("API_KEY") or env.get("API_KEY", "")

    deadline = time.monotonic() + max(0.0, a.wait)
    model, problem = "", ""
    while True:
        try:
            models = get_json(url, "/v1/models", key)
            model = a.model or ((models.get("data") or [{}])[0].get("id") or "")
            problem = "" if model else "the server lists no model (still loading?)"
        except Exception as e:  # noqa: BLE001 - one plain message for any connection problem
            problem = f"cannot reach the server at {url}: {e}"
        if model or time.monotonic() >= deadline:
            break
        time.sleep(3)
    if not model:
        print(problem[:1].upper() + problem[1:] + ".", file=sys.stderr)
        return 2

    common = dict(max_tokens=a.max_tokens, temperature=a.temperature, effort=a.effort, timeout=a.timeout)
    say = (lambda *_: None) if a.quiet else (lambda *x: print(*x, flush=True))

    # ---- sanity ----
    if a.check:
        ok = 0
        rows = []
        for q, want in CHECKS:
            r = chat(url, key, model, q, **{**common, "max_tokens": 64})
            ans = r["text"].strip()
            good = bool(ans) and any(w in ans.lower().replace(" ", "") for w in want)
            ok += good
            rows.append({"question": q, "answer": ans, "ok": good})
            say(f"  [{'ok' if good else 'XX'}] {q}  ->  {ans!r}")
        print(f"sanity: {ok}/{len(CHECKS)} right" + ("" if ok >= 5 else "  (FAIL: fewer than 5)"))
        if a.out:
            Path(a.out).parent.mkdir(parents=True, exist_ok=True)
            Path(a.out).write_text(json.dumps({"label": a.label, "model": model, "sanity": rows, "right": ok}, indent=1))
        return 0 if ok >= 5 else 1

    # ---- speed ----
    kinds = [k for k in a.kinds.split(",") if k in PROMPTS]
    say(f"server {url}  model {model}  rounds {a.rounds}  max_tokens {a.max_tokens}  effort {a.effort}  temperature {a.temperature}")
    if not a.no_warmup:
        w = chat(url, key, model, "Say hello in five words.", **{**common, "max_tokens": 32})
        say(f"warm-up: {w['completion_tokens']} tokens, {fmt(w['total_s'], 2)} s")

    runs = []
    for rnd in range(a.rounds):
        for kind in kinds:
            r = chat(url, key, model, PROMPTS[kind], **common)
            r.update(kind=kind, round=rnd)
            text = r.pop("text")
            r["text_head"] = text[:120]
            r["text_chars"] = len(text)
            runs.append(r)
            say(f"  round {rnd + 1} {kind:<6} {r['completion_tokens']:>4} tok  decode {fmt(r['decode_tps']):>6} tok/s  "
                f"e2e {fmt(r['e2e_tps']):>6} tok/s  ttft {fmt(r['ttft_s'], 2)} s  finish {r['finish_reason']}")

    long_sizes = []
    if a.long_tokens:
        long_sizes = [int(x) for x in str(a.long_tokens).split(",") if x.strip()]
    elif a.long:
        long_sizes = [4000]
    long_runs = []
    for size in long_sizes:
        q, secret = long_document(size)
        for rnd in range(2):  # the first reads the document, the second shows what the prompt cache gives
            r = chat(url, key, model, q, **{**common, "max_tokens": 192})
            text = r.pop("text")
            r.update(kind="long", target_tokens=size, round=rnd, found_secret=secret in text, text_head=text[:120])
            long_runs.append(r)
            say(f"  long {size:>6} round {rnd + 1}: {r['prompt_tokens']} prompt tok ({r['cached_tokens']} cached)  ttft {fmt(r['ttft_s'], 2)} s  "
                f"prompt {fmt(r['prompt_tps'], 0)} tok/s  decode {fmt(r['decode_tps'])} tok/s  secret found: {r['found_secret']}")

    summary = {}
    for kind in kinds:
        rs = [r for r in runs if r["kind"] == kind]
        d = [r["decode_tps"] for r in rs if r["decode_tps"] is not None]
        summary[kind] = {
            "decode_tps_median": med(d),
            "decode_tps_min": min(d) if d else None,
            "decode_tps_max": max(d) if d else None,
            "e2e_tps_median": med([r["e2e_tps"] for r in rs]),
            "ttft_s_median": med([r["ttft_s"] for r in rs]),
            "completion_tokens_median": med([r["completion_tokens"] for r in rs]),
        }
    all_medians = [v["decode_tps_median"] for v in summary.values() if v["decode_tps_median"] is not None]
    overall = statistics.mean(all_medians) if all_medians else None

    if kinds:
        print()
        print(f"| {'kind':<6} | decode tok/s (median) | min - max     | e2e tok/s | ttft s | tokens |")
        print("| ------ | --------------------: | ------------- | --------: | -----: | -----: |")
        for kind in kinds:
            s = summary[kind]
            print(f"| {kind:<6} | {fmt(s['decode_tps_median']):>21} | {fmt(s['decode_tps_min']):>5} - {fmt(s['decode_tps_max']):<5} | "
                  f"{fmt(s['e2e_tps_median']):>9} | {fmt(s['ttft_s_median'], 2):>6} | {fmt(s['completion_tokens_median'], 0):>6} |")
        print(f"| {'mean':<6} | {fmt(overall):>21} | {'':<13} | {'':>9} | {'':>6} | {'':>6} |")
    if long_runs:
        print()
        print("| prompt tokens | read tok/s | ttft s | decode tok/s | cached ttft s | code found |")
        print("| ------------: | ---------: | -----: | -----------: | ------------: | ---------- |")
        for first, again in zip(long_runs[0::2], long_runs[1::2]):
            print(f"| {first['prompt_tokens']:>13} | {fmt(first['prompt_tps'], 0):>10} | {fmt(first['ttft_s'], 2):>6} | "
                  f"{fmt(first['decode_tps']):>12} | {fmt(again['ttft_s'], 2):>13} | {'yes' if first['found_secret'] else 'NO':<10} |")

    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps({
            "label": a.label, "url": url, "model": model, "when": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "settings": {"rounds": a.rounds, "max_tokens": a.max_tokens, "temperature": a.temperature, "effort": a.effort},
            "summary": summary, "overall_decode_tps": overall, "runs": runs, "long_runs": long_runs,
        }, indent=1))
        say(f"\nwrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
