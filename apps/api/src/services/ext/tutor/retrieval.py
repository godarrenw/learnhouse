"""Paragraph extraction and bilingual lexical ranking, without external services."""

import math
import re
from collections import Counter
from collections.abc import Iterator

from src.db.ext.tutor import TutorChunk

MAX_CHUNK_LENGTH = 850
TOKEN_PATTERN = re.compile(r"[a-z][a-z0-9]*|[\u3400-\u9fff]+|\d+(?:\.\d+)?")
STOP_WORDS = set(
    "a an and are as at be by can could do for from how i in is it me of on or that "
    "the this to was what when where which why will with would you your please explain "
    "什么 如何 怎么 为什么 请问 能否 请解释 是什么 有什么 我想 我们 以及 一个 这个".split()
)
TEXT_BLOCKS = {
    "heading",
    "paragraph",
    "codeBlock",
    "code_block",
    "mathBlock",
    "blockMath",
    "blockMathEquation",
}


def terms(text: str, *, single_han: bool = True) -> Counter[str]:
    counts: Counter[str] = Counter()
    for word in TOKEN_PATTERN.findall(text.casefold()):
        if word in STOP_WORDS:
            continue
        if "\u3400" <= word[0] <= "\u9fff":
            if single_han:
                counts.update(
                    char for char in word if char not in "的了是在和与吗呢有对请"
                )
            counts.update(
                pair
                for i in range(len(word) - 1)
                if (pair := word[i : i + 2]) not in STOP_WORDS
            )
        else:
            counts[word] += 1
    return counts


def _inline(node: dict) -> str:
    if node.get("type") == "hardBreak":
        return "\n"
    if isinstance(node.get("text"), str):
        return node["text"]
    attrs = node.get("attrs")
    if isinstance(attrs, dict):
        formula = attrs.get("latex") or attrs.get("math_equation")
        if isinstance(formula, str):
            return formula
    children = node.get("content")
    if isinstance(children, str):
        return children
    if isinstance(children, list):
        return "".join(_inline(child) for child in children if isinstance(child, dict))
    return ""


def paragraphs(node: object) -> Iterator[str]:
    if isinstance(node, str):
        yield from (line.strip() for line in node.splitlines() if line.strip())
    elif isinstance(node, dict):
        children = node.get("content")
        inline_children = isinstance(children, list) and all(
            isinstance(child, dict) and child.get("type") in {"text", "hardBreak"}
            for child in children
        )
        if (
            node.get("type") in TEXT_BLOCKS
            or not isinstance(children, list)
            or inline_children
        ):
            line = _inline(node).strip()
            if line:
                yield line
        else:
            for child in children:
                yield from paragraphs(child)
    elif isinstance(node, list):
        for child in node:
            yield from paragraphs(child)


def split_chunks(blocks: Iterator[str]) -> Iterator[str]:
    """Keep short paragraphs together and bound long paragraphs at nearby breaks."""
    pending = ""
    for block in blocks:
        while len(block) > MAX_CHUNK_LENGTH:
            if pending:
                yield pending
                pending = ""
            cut = max(
                block.rfind(mark, 400, MAX_CHUNK_LENGTH) for mark in "\n 。；！？，"
            )
            cut = cut + 1 if cut >= 0 else MAX_CHUNK_LENGTH
            yield block[:cut].strip()
            block = block[cut:].strip()
        if not block:
            continue
        if len(pending) + 2 + len(block) > MAX_CHUNK_LENGTH:
            yield pending
            pending = ""
        pending = f"{pending}\n\n{block}" if pending else block
    if pending:
        yield pending


def rank_chunks(
    chunks: list[TutorChunk],
    question: str,
    previous_question: str,
    activity_id: int | None,
) -> list[TutorChunk]:
    weights = {term: 0.35 for term in terms(previous_question)}
    weights.update({term: 1.0 for term in terms(question)})
    matches = [(chunk, weights.keys() & chunk.keywords_json.keys()) for chunk in chunks]
    frequency = Counter(term for _, overlap in matches for term in overlap)
    idf = {
        term: 1 + math.log((1 + len(chunks)) / (1 + count))
        for term, count in frequency.items()
    }
    scored = []
    for chunk, overlap in matches:
        if not overlap:
            continue
        score = sum(
            (1 + math.log(chunk.keywords_json[term]))
            * weights[term]
            * idf[term]
            * (0.35 if len(term) == 1 and "\u3400" <= term <= "\u9fff" else 1)
            for term in sorted(overlap)
        ) / math.sqrt(20 + len(chunk.keywords_json))
        if activity_id is not None and chunk.activity_id == activity_id:
            score *= 1.3
        scored.append((score, chunk))
    if not scored and activity_id is not None:
        return [chunk for chunk in chunks if chunk.activity_id == activity_id][:3]
    scored.sort(key=lambda item: (-item[0], item[1].id or 0))
    return [chunk for _, chunk in scored[:5]]
