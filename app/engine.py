"""Prescription transcription research. No cloud SDK, automatic treatment advice or dose calculations."""

import base64, io, json, re, socket, unicodedata
from jobs import remaining, deadline
from http.client import HTTPConnection
from pathlib import Path
from PIL import Image, ImageOps, ImageStat

from prompts import FIELDS, HEADERS, KINDS, PAGE, MED, ROWS, READ, PARSE

ROOT = Path(__file__).resolve().parent
MODEL = "qwen3.5:4b"

REVIEW = (
    "Research transcription only. Confirm every field with a pharmacist or prescriber before use."
)


class LocalError(RuntimeError):
    pass


def call(route, data=None, timeout=8):
    # Fixed loopback only. HTTPConnection follows no redirects and ignores system proxies.
    conn = HTTPConnection("127.0.0.1", 11434, timeout=remaining(timeout))
    try:
        conn.request(
            "GET" if data is None else "POST",
            "/api/" + route,
            body=None if data is None else json.dumps(data).encode(),
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        payload = response.read(2_000_001)
        if response.status != 200:
            raise LocalError(
                f"Ollama HTTP {response.status}. Check the model, available RAM and Ollama version. Run Check-Setup.cmd."
            )
        if len(payload) > 2_000_000:
            raise LocalError("Model response too large.")
        value = json.loads(payload)
        if not isinstance(value, dict) or value.get("error"):
            raise LocalError("Unexpected response from Ollama.")
        return value
    except (TimeoutError, socket.timeout) as e:
        if deadline.get() is not None:
            raise TimeoutError("Ollama timed out.") from e
        raise LocalError(
            "Local inference timed out. Try a smaller, tightly cropped page or free up RAM."
        ) from e
    except OSError as e:
        raise LocalError(
            "Cannot reach Ollama. Open Ollama on this PC, then run Check-Setup.cmd."
        ) from e
    except ValueError as e:
        raise LocalError("Invalid JSON from Ollama. No results accepted.") from e
    finally:
        conn.close()


def check():
    names = [m.get("name", "") for m in call("tags").get("models", []) if isinstance(m, dict)]
    if MODEL not in names:
        raise LocalError("Install the local model in PowerShell with  ollama pull " + MODEL)
    info = call("show", {"model": MODEL}, timeout=30)
    if info.get("remote_host") or info.get("remote_model"):
        raise LocalError("A local model is required. Remote models are disabled.")
    if "vision" not in info.get("capabilities", []):
        raise LocalError(
            "Ollama did not confirm vision. Update Ollama and pull qwen3.5:4b again."
        )
    return "Local vision ready  ·  " + MODEL


def chat(prompt, schema, image=None):
    msg = {"role": "user", "content": prompt}
    if image is not None:
        pic = image.copy()
        pic.thumbnail((1536, 1536), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        pic.convert("RGB").save(buf, "PNG")
        msg["images"] = [base64.b64encode(buf.getvalue()).decode("ascii")]
    result = call(
        "chat",
        dict(
            model=MODEL,
            stream=False,
            think=False,
            format=schema,
            options={"temperature": 0, "seed": 41, "num_ctx": 4096, "num_predict": 1400},
            messages=[msg],
            keep_alive="3m",
        ),
        timeout=480,
    )
    if result.get("done") is not True or result.get("done_reason") == "length":
        raise LocalError("Incomplete model output. Use a shorter, single page.")
    try:
        out = json.loads(result["message"]["content"])
        if not isinstance(out, dict):
            raise ValueError()
        return out
    except (ValueError, KeyError, TypeError) as e:
        raise LocalError("Malformed model output. Try a clearer scan.") from e


def clean(v, cap=140):
    if not isinstance(v, str) or len(v) > cap:
        raise ValueError("Invalid or overlong text in response.")
    return " ".join(unicodedata.normalize("NFC", v).split())


def norm(v):
    return clean(v, 20000).casefold()


def supported(value, text):
    # Match bounded spans so that "5 mg" cannot match "25 mg" or "0.5 mg".
    v = clean(value, 20000)
    if not v:
        return False
    text = clean(text, 20000)
    # Reject partial words, combining marks, strengths and decimal fragments.
    for match in re.finditer(re.escape(v), text):
        before, after = text[: match.start()], text[match.end() :]
        neighbours = before[-1:] + after[:1]
        if any(
            c.isalnum() or c in "_-\u200c\u200d" or unicodedata.category(c).startswith("M")
            for c in neighbours
        ):
            continue
        if re.search(r"\d[.,/+-]$", before) or re.match(r"[.,/]\d", after):
            continue
        if v[0].isdigit() and before.endswith((".", ",", "/", "+")):
            continue
        if before.endswith("/") or after.startswith("/"):
            continue
        return True
    return False


def missing(v):
    return norm(v) in (
        "",
        "none",
        "unknown",
        "unclear",
        "null",
        "n/a",
        "na",
        "-",
        "unreadable",
        "illegible",
        "not specified",
        "not provided",
        "unsure",
        "...",
    ) or any(c in v for c in "?[]▧")


def get_lines(page):
    """Clean a page once before passing its medication lines to the model."""
    lines = page.get("lines")
    if not isinstance(lines, list) or len(lines) > 80:
        raise ValueError("Invalid transcription lines.")

    result = []
    for line in lines:
        text = clean(line, 600)
        if text:
            result.append(text)

    if not result or len(" ".join(result)) > 5000:
        raise ValueError("No readable medication lines or page too long. Try a clearer crop.")
    return result


def check_medicine(item, transcript):
    """Blank out values that cannot be traced to the quoted line."""
    if not isinstance(item, dict) or set(item) != set(MED["required"]):
        raise ValueError("Missing or unexpected medicine fields.")
    if not isinstance(item["unclear"], bool):
        raise ValueError("Invalid uncertainty flag.")

    quote = clean(item["evidence"], 900)
    if not supported(quote, transcript):
        quote = ""

    row = {}
    missing_fields = []
    for field in FIELDS:
        value = clean(item[field])
        if missing(value) or not supported(value, quote):
            missing_fields.append(field)
            value = ""
        row[field] = value

    row["evidence"] = quote
    row["flags"] = missing_fields
    row["unclear"] = item["unclear"] or not quote or "?" in quote or "▧" in quote
    return row


def prepare(page, result):
    if page.get("kind") != "prescription":
        raise ValueError("A prescription is required.")
    lines = get_lines(page)
    medicines = result.get("medicines")
    if not isinstance(medicines, list) or not 1 <= len(medicines) <= 30:
        raise ValueError("No usable medicine rows. Check the original with a pharmacist.")

    transcript = " ".join(lines)
    # A partial quote may have dropped a suffix or qualifying instruction.
    spans = set()
    for i in range(len(lines)):
        chunk = ""
        for line in lines[i:]:
            chunk = (chunk + " " + line).strip()
            if len(chunk) > 900:
                break
            spans.add(chunk)
    rows = []
    for medicine in medicines:
        row = check_medicine(medicine, transcript)
        if row["evidence"] not in spans:
            row["unclear"] = True
        rows.append(row)
    return {"kind": "prescription", "lines": lines, "rows": rows}


def read_view(image, previous=None):
    """A new conversation for every view. No previous spelling is suggested."""
    page = chat(READ, PAGE, image)
    kind = page.get("kind")
    if kind not in KINDS:
        raise ValueError("Invalid document category.")
    if kind != "prescription" or not page.get("lines"):
        return {"kind": "other" if kind == "other" else "unreadable", "lines": [], "rows": []}
    lines = get_lines(page)
    # The parser sees only the copied text. Reuse its work on an exact match.
    if previous and previous["rows"] and lines == previous["lines"]:
        return previous
    result = chat(PARSE + "\n" + json.dumps(lines, ensure_ascii=False), ROWS)
    if result.get("medicines") == []:
        return {"kind": "unreadable", "lines": lines, "rows": []}
    return prepare(page, result)


def compare_views(first, second):
    """Only retain supported, matching text. Never vote between different names."""
    a, b = first["rows"], second["rows"]
    if not a and not b:
        return {"kind": "unreadable", "lines": [], "rows": []}
    rows = []
    different_count = len(a) != len(b)
    for i, left in enumerate(a if len(a) >= len(b) else b):
        right = None if different_count else b[i]
        row = dict(left)
        if (
            different_count
            or left["unclear"]
            or right["unclear"]
            or not left["name"]
            or left["name"] != right["name"]
        ):
            withheld = list(FIELDS)
        else:
            withheld = [key for key in FIELDS if left[key] != right[key]]
            # A different line with identical parsed fields may hide a negation,
            # suffix or extra digit that the parser omitted on both passes.
            if left["evidence"] != right["evidence"] and not withheld:
                withheld = list(FIELDS)
        if withheld and len(withheld) < len(FIELDS) and left["evidence"] != right["evidence"]:
            # Retain the other fields only if the differences in the two lines
            # are completely explained by those fields (e.g. one changed dose).
            def redact(item):
                evidence = item["evidence"]
                for key in withheld:
                    if not item[key] or evidence.count(item[key]) != 1:
                        return None
                    evidence = evidence.replace(item[key], "<" + key + ">")
                return evidence

            if not redact(left) or redact(left) != redact(right):
                withheld = list(FIELDS)
        if withheld:
            for key in withheld:
                row[key] = ""
            row.update(
                unclear=True, blocked=True, evidence="", flags=[k for k in FIELDS if not row[k]]
            )
        rows.append(row)
    result = {"kind": "prescription", "lines": first["lines"], "rows": rows}
    if first["lines"] != second["lines"] or any(r.get("blocked") for r in rows):
        result["comparison"] = second["lines"]
        # Differences outside the parsed rows can also be omitted medicines.
        for row in rows:
            row["page_conflict"] = True
    return result


def analyze(image, progress=lambda x: None, audit=None, prepared=None, timings=None, fast=False):
    """Overlap CPU work with the first request. The two model reads stay sequential."""
    from concurrent.futures import ThreadPoolExecutor
    from time import perf_counter_ns
    from ocr import enhance

    times = {} if timings is None else timings
    times.clear()
    start = perf_counter_ns()

    def timed(fn, *args):
        before = perf_counter_ns()
        value = fn(*args)
        return value, (perf_counter_ns() - before) / 1e6

    def read():
        if ImageStat.Stat(ImageOps.grayscale(image)).stddev[0] < 2:
            return {"kind": "unreadable", "lines": [], "rows": []}
        progress("Checking local vision support")
        _, times["check_ms"] = timed(check)
        progress("1 / 3    Reading original and preparing the second view")
        with ThreadPoolExecutor(max_workers=1) as worker:
            if prepared is None:
                pending = worker.submit(timed, enhance, image, 1536)
            first, times["original_ms"] = timed(read_view, image)
            if prepared is None:
                enhanced, times["enhance_ms"] = pending.result()
            else:
                enhanced = prepared
                times["preview_reused"] = True
        if audit is not None:
            audit["original"] = first["rows"]
        if first["kind"] == "other":
            return first
        progress(
            f"2 / 3    First pass took {times['original_ms']/1000:.1f} s. Checking the enhanced view"
        )
        second, times["second_ms"] = timed(read_view, enhanced, first if fast else None)
        times["parse_reused"] = second is first
        if audit is not None:
            audit["enhanced"] = second["rows"]
        progress("3 / 3    Comparing the two readings")
        result, times["compare_ms"] = timed(compare_views, first, second)
        return result

    result = read()
    times["total_ms"] = (perf_counter_ns() - start) / 1e6
    return result


def practice_data():
    """Pre-filled answers for the practice screen only."""
    data = json.loads((ROOT / "demo" / "practice.json").read_text(encoding="utf-8"))
    return prepare(data["page"], data["output"])


def ready(rows, checked):
    """Every row must be complete and explicitly checked."""
    if not rows or len(rows) != len(checked):
        return False
    for row, is_checked in zip(rows, checked):
        if (
            is_checked is not True
            or row.get("unclear")
            or row.get("blocked")
            or row.get("page_conflict")
        ):
            return False
        for field in FIELDS:
            if missing(row.get(field, "")):
                return False
    return True


def rank_word(crop):
    from medname_runtime import preprocess_image, crop_has_ink
    from hog_runtime import predict

    # The SVM was trained on one word at a time.
    x = preprocess_image(crop)
    if not crop_has_ink(x):
        raise ValueError("Choose a single word with visible ink.")
    return predict(x, ROOT / "model" / "medname_hog_svm.npz")
