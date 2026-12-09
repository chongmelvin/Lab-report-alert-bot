"""Read a roulette-history grid from a photo using Claude vision.

Layout assumed (same as the casino screen): rows of tiles, read left to right and
top to bottom; the top-left tile is the LATEST number, the bottom-right the OLDEST.
Each photo is read 2x (3x if the passes disagree) and the majority value wins per
tile, with any tile that wasn't unanimous reported back to the user.
"""
import asyncio
import base64
import io
import json
import os
from collections import Counter

from PIL import Image

MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")
COLS = 20

PROMPT = (
    "This is a photo or screenshot of a live roulette results history. The past numbers are "
    "shown as coloured tiles (red, black, green for 0) arranged in rows, normally 20 tiles per "
    "row and 5 rows. Read EVERY tile, left to right, starting with the top row, then the next "
    "row down, and so on. Keep the order exactly as displayed.\\n\\n"
    "Reply with JSON only, no other text, in this shape:\\n"
    '{"rows": [[14, 0, 36, ...], [28, 3, ...], ...]}\\n\\n'
    "Each row is a list of integers 0-36. If a tile is cut off or you cannot read it with "
    "certainty, put null for it. Never guess or invent a number. Ignore percentages, labels "
    "and everything that is not a number tile."
).replace("\\n", "\n")


class GridError(Exception):
    pass


def prepare(img_bytes):
    """Re-encode as a size-limited JPEG so it always fits the API limits."""
    try:
        im = Image.open(io.BytesIO(img_bytes))
        im = im.convert("RGB")
    except Exception as e:
        raise GridError("I couldn't open that image.") from e
    if max(im.size) > 2000:
        im.thumbnail((2000, 2000))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=92)
    return buf.getvalue()


async def _ask_claude(b64):
    import anthropic  # imported lazily so text-only use doesn't need the key
    client = anthropic.AsyncAnthropic()
    resp = await client.messages.create(
        model=MODEL,
        max_tokens=2000,
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
            {"type": "text", "text": PROMPT},
        ]}],
    )
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


def _flatten(text):
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b < 0:
        raise GridError("The reply didn't contain a grid.")
    try:
        rows = json.loads(text[a:b + 1])["rows"]
        flat = []
        for row in rows:
            for v in row:
                if v is not None:
                    v = int(v)
                    if not 0 <= v <= 36:
                        v = None
                flat.append(v)
        return flat
    except Exception as e:
        raise GridError("Couldn't understand the grid that was read.") from e


async def read_grid(img_bytes, ask=_ask_claude):
    """Returns (numbers newest-first, uncertain tile positions 1-based)."""
    b64 = base64.b64encode(prepare(img_bytes)).decode()
    texts = await asyncio.gather(ask(b64), ask(b64))
    passes = [_flatten(t) for t in texts]
    if passes[0] != passes[1]:
        passes.append(_flatten(await ask(b64)))

    length, votes = Counter(len(p) for p in passes).most_common(1)[0]
    if votes < 2 or length < 10:
        raise GridError("I couldn't read the grid reliably. Try a straighter, closer photo "
                        "(or send it as a file so Telegram doesn't compress it).")
    use = [p for p in passes if len(p) == length]
    final, unsure = [], []
    for i in range(length):
        vals = [p[i] for p in use if p[i] is not None]
        if not vals:
            raise GridError(f"Tile {i + 1} (row {i // COLS + 1}, column {i % COLS + 1}) "
                            "was unreadable. Try a clearer photo.")
        v, c = Counter(vals).most_common(1)[0]
        if c < len(use):
            unsure.append(i + 1)
        final.append(v)
    return final, unsure


def describe_pos(i):
    return f"row {(i - 1) // COLS + 1}, col {(i - 1) % COLS + 1}"
