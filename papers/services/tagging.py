import json

from ..models import Tag
from . import llm, metrics


def summarize(paper):
    with metrics.measure("summarize_total"):
        text = paper.raw_text[:4000]
        paper.summary = llm.generate(
            f"Summarize this scientific paper in 5 short sentences. "
            f"Mention the topic, the method and the main result.\n\n{text}",
            operation="llm_summarize",
        ).strip()
    paper.status = "summarized"
    paper.save()


def tag_paper(paper):
    with metrics.measure("tagging_total"):
        text = paper.raw_text[:3000]
        raw = llm.generate(
            "Return a JSON object with a key 'tags' holding 4 to 6 short lowercase "
            "topic tags for this paper, each tag one or two words. "
            f"Example: {{\"tags\": [\"iot\", \"edge computing\"]}}\n\nPaper:\n{text}",
            json_format=True,
            operation="llm_tagging",
        )
        try:
            names = json.loads(raw).get("tags", [])
        except (json.JSONDecodeError, AttributeError):
            names = []
        names = [str(n).strip().lower()[:60] for n in names if str(n).strip()][:6]
        for name in names:
            tag, _ = Tag.objects.get_or_create(
                name=name, defaults={"color": Tag.color_for(name)}
            )
            paper.tags.add(tag)
    paper.status = "tagged"
    paper.save()
