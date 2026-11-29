#!/usr/bin/env python3
"""Smoke test of the running server: every feature a client is likely to use, one small request each.

    ./scripts/smoke.py                 # all checks
    ./scripts/smoke.py --skip vision   # leave some out (comma separated)

Checks: models, chat, streaming, thinking, tools, json, vision, anthropic, parallel, long.
Standard library only. Exit code 0 when every check that ran passed.
"""

from __future__ import annotations

import argparse
import base64
import concurrent.futures
import http.client
import json
import os
import struct
import sys
import time
import urllib.parse
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def read_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    except OSError:
        pass
    return out


class Client:
    def __init__(self, url: str, key: str, timeout: float):
        self.u = urllib.parse.urlsplit(url)
        self.key = key
        self.timeout = timeout

    def request(self, method: str, path: str, body: dict | None = None, headers: dict | None = None):
        cls = http.client.HTTPSConnection if self.u.scheme == "https" else http.client.HTTPConnection
        conn = cls(self.u.hostname, self.u.port or (443 if self.u.scheme == "https" else 80), timeout=self.timeout)
        h = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        if body is not None:
            h["Content-Type"] = "application/json"
        h.update(headers or {})
        try:
            conn.request(method, self.u.path.rstrip("/") + path, body=json.dumps(body).encode() if body is not None else None, headers=h)
            r = conn.getresponse()
            return r.status, r.read()
        finally:
            conn.close()

    def json(self, method: str, path: str, body: dict | None = None, headers: dict | None = None) -> dict:
        status, raw = self.request(method, path, body, headers)
        if status != 200:
            raise RuntimeError(f"HTTP {status}: {raw[:300]!r}")
        return json.loads(raw)

    def chat(self, model: str, messages: list, **extra) -> dict:
        body = {"model": model, "messages": messages, "temperature": 0, "max_tokens": 128, "reasoning_effort": "none"}
        body.update(extra)
        return self.json("POST", "/v1/chat/completions", body)


def png_two_colours(size: int = 128) -> bytes:
    """A size x size PNG: the left half red, the right half blue."""
    row = b"\x00" + b"\xff\x00\x00" * (size // 2) + b"\x00\x00\xff" * (size - size // 2)
    raw = row * size

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def text_of(resp: dict) -> str:
    return ((resp.get("choices") or [{}])[0].get("message") or {}).get("content") or ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default=None)
    ap.add_argument("--key", default=None)
    ap.add_argument("--skip", default="", help="comma-separated checks to leave out")
    ap.add_argument("--only", default="", help="comma-separated checks to run (default: all)")
    ap.add_argument("--long-tokens", type=int, default=27500, help="size of the long-context check in tokens (default 27500, about 31K with this tokenizer)")
    ap.add_argument("--timeout", type=float, default=900.0)
    a = ap.parse_args()

    env = read_env_file(REPO / ".env")
    url = a.url or f"http://127.0.0.1:{env.get('HOST_PORT', '8090')}"
    key = a.key or os.environ.get("API_KEY") or env.get("API_KEY", "")
    c = Client(url, key, a.timeout)
    skip = {x.strip() for x in a.skip.split(",") if x.strip()}
    only = {x.strip() for x in a.only.split(",") if x.strip()}

    results: list[tuple[str, bool, str]] = []
    state = {"model": ""}

    def check(name: str):
        def deco(fn):
            if name in skip or (only and name not in only and name != "models"):
                return fn
            t0 = time.perf_counter()
            try:
                ok, detail = fn()
            except Exception as e:  # noqa: BLE001 - a failed check is reported, the others still run
                ok, detail = False, f"{type(e).__name__}: {e}"
            dt = time.perf_counter() - t0
            results.append((name, ok, detail))
            print(f"  [{'ok' if ok else 'XX'}] {name:<10} {dt:6.1f} s  {detail[:150]}", flush=True)
            return fn
        return deco

    print(f"server {url}")

    @check("models")
    def _models():
        d = c.json("GET", "/v1/models")
        state["model"] = (d.get("data") or [{}])[0].get("id") or ""
        return bool(state["model"]), f"model id {state['model']!r}"

    model = state["model"]
    if not model:
        print("The server lists no model; nothing else can be checked.", file=sys.stderr)
        return 2

    @check("chat")
    def _chat():
        t = text_of(c.chat(model, [{"role": "user", "content": "What is 17 times 23? Answer with the number only."}]))
        return "391" in t, repr(t.strip()[:60])

    @check("streaming")
    def _stream():
        cls = http.client.HTTPConnection
        conn = cls(c.u.hostname, c.u.port or 80, timeout=a.timeout)
        body = {"model": model, "messages": [{"role": "user", "content": "Count from 1 to 20, separated by spaces."}], "temperature": 0,
                "max_tokens": 80, "reasoning_effort": "none", "stream": True, "stream_options": {"include_usage": True}}
        conn.request("POST", "/v1/chat/completions", body=json.dumps(body).encode(),
                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
        r = conn.getresponse()
        n, text, usage = 0, "", None
        for raw in r:
            line = raw.strip()
            if not line.startswith(b"data:") or line[5:].strip() == b"[DONE]":
                continue
            ev = json.loads(line[5:])
            usage = ev.get("usage") or usage
            for ch in ev.get("choices") or []:
                piece = (ch.get("delta") or {}).get("content") or ""
                if piece:
                    n += 1
                    text += piece
        conn.close()
        return n >= 2 and "20" in text and bool(usage), f"{n} chunks, usage {usage and usage.get('completion_tokens')} tokens"

    @check("thinking")
    def _think():
        d = c.chat(model, [{"role": "user", "content": "A bat and a ball cost 1.10 in total. The bat costs 1.00 more than the ball. What does the ball cost?"}],
                   reasoning_effort="low", max_tokens=1024)
        msg = (d.get("choices") or [{}])[0].get("message") or {}
        thought = msg.get("reasoning_content") or ""
        answer = msg.get("content") or ""
        return bool(thought) and ("0.05" in answer or "5 cents" in answer.lower()), f"{len(thought)} chars of thinking; answer {answer.strip()[:50]!r}"

    @check("tools")
    def _tools():
        tools = [{"type": "function", "function": {"name": "get_weather", "description": "Current weather for a city.",
                  "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}]
        d = c.chat(model, [{"role": "user", "content": "What is the weather in Oslo right now? Use the tool."}], tools=tools, max_tokens=256)
        calls = ((d.get("choices") or [{}])[0].get("message") or {}).get("tool_calls") or []
        if not calls:
            return False, "no tool call in the reply"
        fn = calls[0].get("function") or {}
        args = json.loads(fn.get("arguments") or "{}")
        return fn.get("name") == "get_weather" and "oslo" in str(args.get("city", "")).lower(), f"{fn.get('name')}({args})"

    @check("json")
    def _json():
        t = text_of(c.chat(model, [{"role": "user", "content": 'Reply with only this JSON object and fill in the value: {"capital_of_france": "..."}'}]))
        s = t.strip().strip("`")
        s = s[s.find("{"): s.rfind("}") + 1]
        return json.loads(s).get("capital_of_france", "").lower() == "paris", repr(t.strip()[:60])

    @check("vision")
    def _vision():
        uri = "data:image/png;base64," + base64.b64encode(png_two_colours()).decode()
        msgs = [{"role": "user", "content": [
            {"type": "text", "text": "Which two colours fill this picture? Answer with the two colour names only."},
            {"type": "image_url", "image_url": {"url": uri}}]}]
        t = text_of(c.chat(model, msgs, max_tokens=32)).lower()
        return "red" in t and "blue" in t, repr(t.strip()[:60])

    @check("anthropic")
    def _anthropic():
        d = c.json("POST", "/v1/messages", {"model": model, "max_tokens": 32, "temperature": 0,
                                           "messages": [{"role": "user", "content": "What is the capital of Australia? One word."}]},
                   headers={"x-api-key": key, "anthropic-version": "2023-06-01"})
        t = "".join(b.get("text", "") for b in d.get("content") or [] if b.get("type") == "text")
        return "canberra" in t.lower(), repr(t.strip()[:60])

    @check("parallel")
    def _parallel():
        words = ["apple", "river", "stone", "cloud"]

        def one(w):
            return text_of(c.chat(model, [{"role": "user", "content": f"Repeat this word exactly once and say nothing else: {w}"}], max_tokens=16))

        with concurrent.futures.ThreadPoolExecutor(len(words)) as ex:
            got = list(ex.map(one, words))
        ok = all(w in g.lower() for w, g in zip(words, got))
        return ok, "4 requests at once: " + ", ".join(repr(g.strip()[:12]) for g in got)

    @check("long")
    def _long():
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from bench import long_document  # the same document the benchmark reads
        q, secret = long_document(a.long_tokens)
        d = c.chat(model, [{"role": "user", "content": q}], max_tokens=64)
        u = d.get("usage") or {}
        return secret in text_of(d), f"{u.get('prompt_tokens')} prompt tokens; code found: {secret in text_of(d)}"

    failed = [n for n, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed" + (f"; failed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
