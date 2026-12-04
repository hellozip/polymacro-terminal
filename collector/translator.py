"""
Fast parallel EN -> ZH-CN batch translator with persistent local JSON cache
and financial-domain terminology overrides. Zero external dependencies.
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import re
import ssl
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Iterable

from config import DATA_DIR, USER_AGENT

SSL_CTX = ssl.create_default_context()
CACHE_PATH = DATA_DIR / "translation_cache.json"
MAX_CACHE_ENTRIES = 4000

# Crisp financial terminology overrides for prediction-market options & common phrases
GLOSSARY_EXACT: dict[str, str] = {
    "no change": "维持利率不变",
    "25 bps decrease": "降息 25bp",
    "50+ bps decrease": "降息 ≥50bp",
    "25+ bps increase": "加息 ≥25bp",
    "25 bps increase": "加息 25bp",
    "50+ bps increase": "加息 ≥50bp",
    "cut 25bps": "降息 25bp",
    "cut >25bps": "降息 >25bp",
    "hike 0bps": "维持不变 (0bp)",
    "hike 25bps": "加息 25bp",
    "hike >25bps": "加息 >25bp",
    "yes": "是",
    "no": "否",
}


def needs_translation(text: str) -> bool:
    s = (text or "").strip()
    if not s:
        return False
    # Must contain at least 2 Latin letters
    latin = len(re.findall(r"[A-Za-z]", s))
    if latin < 2:
        return False
    # If already predominantly Chinese (>35% CJK chars vs Latin), skip unless it's a mixed English title
    cjk = len(re.findall(r"[\u4e00-\u9fff]", s))
    if cjk > 0 and cjk >= latin * 0.8:
        return False
    return True


def load_cache() -> dict[str, str]:
    try:
        if CACHE_PATH.exists():
            data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def save_cache(cache: dict[str, str]) -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        # Keep most recent MAX_CACHE_ENTRIES entries
        if len(cache) > MAX_CACHE_ENTRIES:
            keys = list(cache.keys())[-MAX_CACHE_ENTRIES:]
            cache = {k: cache[k] for k in keys}
        tmp = CACHE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, CACHE_PATH)
    except Exception:
        pass


def _translate_batch_google_c5(texts: list[str]) -> list[str] | None:
    if not texts:
        return []
    form = urllib.parse.urlencode([("q", t) for t in texts]).encode("utf-8")
    req = urllib.request.Request(
        "https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl=en&tl=zh-CN",
        data=form,
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10, context=SSL_CTX) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    # Response format can be list[str] (for multi-q) or list[list[str]] depending on server variant
    if isinstance(data, list) and len(data) == len(texts):
        out: list[str] = []
        for item in data:
            if isinstance(item, str):
                out.append(item.strip())
            elif isinstance(item, list) and item and isinstance(item[0], str):
                out.append(item[0].strip())
            else:
                return None
        return out
    return None


def _translate_single_mymemory(text: str) -> str:
    try:
        url = (
            "https://api.mymemory.translated.net/get?q="
            + urllib.parse.quote(text[:450])
            + "&langpair=en|zh-CN"
        )
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=8, context=SSL_CTX) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        tr = (data.get("responseData") or {}).get("translatedText")
        if tr and isinstance(tr, str):
            return tr.strip()
    except Exception:
        pass
    return text


def _translate_chunk(chunk: list[str], deadline: float) -> dict[str, str]:
    result: dict[str, str] = {}
    if time.monotonic() > deadline:
        return {s: s for s in chunk}
    try:
        translated = _translate_batch_google_c5(chunk)
        if translated and len(translated) == len(chunk):
            for src, dst in zip(chunk, translated):
                result[src] = dst or src
            return result
    except Exception:
        pass

    # Bounded fallback: never exceed overall deadline
    for s in chunk:
        if time.monotonic() > deadline:
            result[s] = s
            continue
        try:
            tr_one = _translate_batch_google_c5([s])
            if tr_one:
                result[s] = tr_one[0]
                continue
        except Exception:
            pass
        result[s] = s
    return result


def batch_translate(texts: Iterable[str], max_seconds: float = 15.0) -> dict[str, str]:
    """
    Translate an iterable of strings EN -> ZH-CN using local cache + parallel batching.
    Returns mapping {original_text: translated_text}. Strictly bounded by max_seconds.
    """
    cache = load_cache()
    mapping: dict[str, str] = {}
    to_fetch: list[str] = []
    seen_pending: set[str] = set()

    for raw in texts:
        s = (raw or "").strip()
        if not s:
            continue
        low = s.lower()
        if low in GLOSSARY_EXACT:
            mapping[s] = GLOSSARY_EXACT[low]
            continue
        if not needs_translation(s):
            mapping[s] = s
            continue
        if s in cache:
            mapping[s] = cache[s]
            continue
        if s not in seen_pending:
            seen_pending.add(s)
            to_fetch.append(s)

    if to_fetch:
        chunks: list[list[str]] = []
        cur: list[str] = []
        cur_chars = 0
        for s in to_fetch:
            if cur and (len(cur) >= 14 or cur_chars + len(s) > 2800):
                chunks.append(cur)
                cur = []
                cur_chars = 0
            cur.append(s)
            cur_chars += len(s)
        if cur:
            chunks.append(cur)

        deadline = time.monotonic() + max_seconds
        ex = concurrent.futures.ThreadPoolExecutor(max_workers=4)
        try:
            futs = [ex.submit(_translate_chunk, ch, deadline) for ch in chunks]
            done, _ = concurrent.futures.wait(futs, timeout=max_seconds)
            for fut in done:
                try:
                    res = fut.result()
                    for k, v in res.items():
                        mapping[k] = v
                        if v and v != k:
                            cache[k] = v
                except Exception:
                    continue
        finally:
            ex.shutdown(wait=False, cancel_futures=True)

        save_cache(cache)

    return mapping
