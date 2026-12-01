from collections import Counter, defaultdict
from html import escape

from src.db.ext.knowledge import KnowledgeGraphRead, KnowledgeNodeRead

TITLE = "课程知识点体系说明文档"
DIFFICULTIES = {"basic": "基础", "intermediate": "进阶", "advanced": "高级"}
MASTERY = {"understand": "理解", "apply": "应用", "analyze": "分析"}
TAG_LABELS = {"chapter": "章节", "knowledge": "知识点", "case": "案例"}
FIELDS = (
    "编号",
    "知识点",
    "所属章节",
    "难度",
    "掌握目标",
    "先修知识点",
    "标签",
    "摘要",
)


def _table_data(graph: KnowledgeGraphRead) -> tuple[str, dict[str, list[str]]]:
    nodes = {node.node_uuid: node for node in graph.nodes}
    requirements = defaultdict(list)
    for edge in graph.edges:
        if edge.relation_type == "prerequisite":
            source = nodes[edge.source_node_uuid]
            requirements[edge.target_node_uuid].append(f"{source.code} {source.title}")
    counts = Counter(node.difficulty for node in graph.nodes)
    difficulty_counts = "，".join(
        f"{label} {counts[key]}" for key, label in DIFFICULTIES.items()
    )
    summary = (
        f"共 {len(graph.nodes)} 个知识点，覆盖 "
        f"{sum(group.node_count > 0 and group.chapter_id is not None for group in graph.chapters)} 个章节，"
        f"含 {len(graph.edges)} 条关系，其中先修关系 {sum(map(len, requirements.values()))} 条。"
        f"{difficulty_counts}。"
    )
    return summary, requirements


def _groups(graph: KnowledgeGraphRead):
    grouped = defaultdict(list)
    for node in graph.nodes:
        grouped[node.chapter_id].append(node)
    for chapter in graph.chapters:
        if grouped[chapter.chapter_id]:
            yield chapter.title or "未分配章节", grouped[chapter.chapter_id]


def _fields(
    node: KnowledgeNodeRead, requirements: dict[str, list[str]]
) -> tuple[str, ...]:
    tags = "；".join(
        f"{label}：{'、'.join(node.tags_json[key])}"
        for key, label in TAG_LABELS.items()
        if node.tags_json.get(key)
    )
    return (
        node.code,
        node.title,
        node.chapter_name or "未分配章节",
        DIFFICULTIES[node.difficulty],
        MASTERY[node.mastery_level],
        "、".join(requirements[node.node_uuid]) or "—",
        tags or "—",
        node.summary or "—",
    )


def _md(value: str) -> str:
    value = " ".join(value.split())
    return "".join(
        f"&#{ord(char)};" if char in "&<>|\\`*_~[]!#" else char for char in value
    )


def render_markdown(graph: KnowledgeGraphRead) -> str:
    summary, requirements = _table_data(graph)
    lines = [f"# {TITLE}", "", f"课程 · {_md(graph.course_name)}", "", summary]
    for chapter, nodes in _groups(graph):
        lines.extend(
            [
                "",
                f"## {_md(chapter)}（{len(nodes)} 个）",
                "",
                "| " + " | ".join(FIELDS) + " |",
                "| " + " | ".join(["---"] * len(FIELDS)) + " |",
            ]
        )
        lines.extend(
            "| " + " | ".join(map(_md, _fields(node, requirements))) + " |"
            for node in nodes
        )
    return "\n".join(lines) + "\n"


def render_html(graph: KnowledgeGraphRead) -> str:
    summary, requirements = _table_data(graph)
    sections = []
    for chapter, nodes in _groups(graph):
        cards = []
        for node in nodes:
            code, title, _, *details = _fields(node, requirements)
            metadata = "".join(
                f"<div><dt>{field}</dt><dd>{escape(value)}</dd></div>"
                for field, value in zip(FIELDS[3:-1], details[:-1], strict=True)
            )
            cards.append(
                f"<article><h3><span>{escape(code)}</span> {escape(title)}</h3>"
                f"<dl>{metadata}</dl><p class='summary'>{escape(details[-1])}</p></article>"
            )
        sections.append(
            f"<section><h2>{escape(chapter)} <small>{len(nodes)} 个</small></h2>{''.join(cards)}</section>"
        )

    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{TITLE} · {escape(graph.course_name)}</title>
<style>
@page {{ size: A4; margin: 16mm; }}
* {{ box-sizing: border-box; }}
body {{ max-width: 850px; margin: 45px auto; padding: 0 20px; color: #162638;
  font: 15px/1.55 system-ui, "PingFang SC", "Microsoft YaHei", sans-serif; overflow-wrap: anywhere; }}
header {{ border-bottom: 3px solid #285e69; padding-bottom: 14px; }}
h1, h2, h3, p {{ margin: 0; }}
h1 {{ font-size: 29px; }} header p {{ margin-top: 6px; }}
h2 {{ font-size: 19px; margin: 24px 0 10px; break-after: avoid; }}
h3 {{ font-size: 15px; }} h3 span, h2 small {{ color: #285e69; }}
article {{ break-inside: avoid; border: 1px solid #bfcdd3; border-radius: 8px;
  padding: 10px 14px; margin: 0 0 8px; }}
dl {{ display: flex; gap: 4px 18px; flex-wrap: wrap; margin: 6px 0; }}
dt, dd {{ display: inline; margin: 0; }} dt {{ font-weight: 600; margin-inline-end: 6px; }}
.summary {{ white-space: pre-wrap; }}
@media print {{ body {{ margin: 0; padding: 0; max-width: none; }} }}
</style></head><body>
<header><h1>{TITLE}</h1><p>{escape(graph.course_name)}</p><p>{summary}</p></header>
<main>{"".join(sections)}</main>
</body></html>"""
