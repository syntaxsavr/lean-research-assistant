import re

from ..models import ChatMessage, MemoryEntry
from . import llm, metrics


def _tokens(text):
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 2}


# word overlap, substring match so a short word also hits a longer one
def _score(query, content):
    qt, ct = _tokens(query), _tokens(content)
    return sum(1 for q in qt if any(q in c or c in q for c in ct))


def memorize(paper):
    refs = paper.references.filter(verified=True).values_list("matched_title", flat=True)
    content = (
        f"Title: {paper.title}\n"
        f"Tags: {', '.join(t.name for t in paper.tags.all())}\n"
        f"First page excerpt (contains the authors): {paper.raw_text[:400]}\n"
        f"Summary: {paper.summary}\n"
        f"Verified references: {paper.refs_verified} of {paper.refs_total}\n"
        f"Reference titles: {'; '.join(refs)}"
    )
    MemoryEntry.objects.update_or_create(paper=paper, defaults={"content": content})
    paper.status = "done"
    paper.save()


# the k best matching papers for a question, they go into the system prompt
def top_memories(query, k=2):
    scored = []
    for entry in MemoryEntry.objects.select_related("paper"):
        score = _score(query, entry.content)
        if score:
            scored.append((score, entry))
    scored.sort(key=lambda s: -s[0])
    return [entry for _, entry in scored[:k]]


def answer(session_key, message):
    ChatMessage.objects.create(session_key=session_key, role="user", content=message)
    entries = top_memories(message)
    shelf = "; ".join(MemoryEntry.objects.values_list("paper__title", flat=True)) or "empty"
    knowledge = "\n\n".join(e.content for e in entries) or "none of the saved papers match this question"
    system = (
        "You are a research assistant with a persistent memory of papers the "
        "user uploaded. These papers are real, the user owns them, and the "
        "saved knowledge below was extracted from them. Answer from it "
        "directly and confidently. Never claim you have no memory and never "
        "doubt that a saved paper exists. If asked which papers you know, "
        "list the shelf. Only when neither the shelf nor the knowledge covers "
        "the question, say that the answer is not in the saved papers.\n\n"
        f"Shelf (all saved papers): {shelf}\n\n"
        f"Saved knowledge for this question:\n{knowledge}"
    )
    # conversational memory, only the last six messages enter the prompt
    history = ChatMessage.objects.filter(session_key=session_key).order_by("-created_at")[:6]
    convo = "\n".join(f"{m.role}: {m.content}" for m in reversed(history))
    with metrics.measure("chat_total"):
        reply = llm.generate(convo + "\nassistant:", system=system, operation="llm_chat").strip()
    ChatMessage.objects.create(session_key=session_key, role="assistant", content=reply)
    return reply, [e.paper.title for e in entries]
