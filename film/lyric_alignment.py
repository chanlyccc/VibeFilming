"""Conservatively match supplied lyric text to the local speech timing evidence."""
from __future__ import annotations

import unicodedata


def _characters(text):
    return [(letter, index) for index, char in enumerate(text)
            for letter in unicodedata.normalize("NFKC", char).casefold() if letter.isalnum()]


def _matches(line, transcript, starts, ends, observed, low, high):
    chars = _characters(line["text"])
    target = "".join(letter for letter, _ in chars)
    if not target:
        return []
    matches = []
    start = transcript.find(target)
    while start >= 0:
        end = start + len(target)
        if start in starts and end in ends:
            left, right = starts[start], ends[end]
            tokens = observed[left:right + 1]
            if (low <= tokens[0]["start_s"] and tokens[-1]["end_s"] <= high
                    and all(0 <= b["start_s"] - a["end_s"] <= 1.0 for a, b in zip(tokens, tokens[1:]))):
                matches.append((left, right))
        start = transcript.find(target, start + 1)
    return matches


def match_lyrics(lines, recognized, duration):
    observed, starts, ends = [], {}, {}
    content = []
    length = 0
    for line in recognized:
        for word in line.get("words", []):
            normalized = "".join(letter for letter, _ in _characters(word["text"]))
            if normalized:
                starts[length] = len(observed)
                length += len(normalized)
                ends[length] = len(observed)
                observed.append({**word, "length": len(normalized)})
                content.append(normalized)
    transcript = "".join(content)

    upper, lower = [duration] * len(lines), 0
    for index in range(len(lines) - 2, -1, -1):
        upper[index] = min(upper[index + 1], lines[index + 1].get("start_s", duration))
    candidates = []
    for index, line in enumerate(lines):
        matches = [] if line.get("words") else _matches(
            line, transcript, starts, ends, observed, max(lower, line.get("start_s", 0)),
            min(upper[index], line.get("end_s", duration)))
        candidates.append(matches)
        lower = max(lower, line.get("end_s", 0))

    # A repeated chorus needs the same answer from both directions before we assign it.
    first, last = {}, {}
    edge = -1
    for index, choices in enumerate(candidates):
        match = next((choice for choice in choices if choice[0] > edge), None)
        if match is not None:
            first[index], edge = match, match[1]
    edge = len(observed)
    for index in range(len(candidates) - 1, -1, -1):
        match = next((choice for choice in reversed(candidates[index]) if choice[1] < edge), None)
        if match is not None:
            last[index], edge = match, match[0]

    result = []
    for index, line in enumerate(lines):
        match = first.get(index)
        if match is None or match != last.get(index):
            result.append(line)
            continue
        chars = _characters(line["text"])
        words, cursor, char_index = [], 0, 0
        for word in observed[match[0]:match[1] + 1]:
            cursor += word["length"]
            end = chars[cursor][1] if cursor < len(chars) else len(line["text"])
            original = line["text"][char_index:end]
            words.append({"text": original.strip(), "text_start": char_index + len(original) - len(original.lstrip()),
                          "start_s": word["start_s"], "end_s": word["end_s"]})
            char_index = end
        result.append({**line, "start_s": line.get("start_s", words[0]["start_s"]),
                       "end_s": line.get("end_s", words[-1]["end_s"]),
                       "timing": "candidate" if line["timing"] == "untimed" else line["timing"],
                       "word_timing": "candidate", "words": words})
    return result
