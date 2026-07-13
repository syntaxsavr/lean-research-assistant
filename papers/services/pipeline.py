import logging
import threading

import requests
from django.conf import settings

from . import memory, pdf_extract, references, tagging

logger = logging.getLogger(__name__)

STEPS = ["extract", "summarize", "tag", "verify", "memorize"]

_HANDLERS = {
    "extract": pdf_extract.extract,
    "summarize": tagging.summarize,
    "tag": tagging.tag_paper,
    "verify": references.verify_paper,
    "memorize": memory.memorize,
}


def run_step(paper, step):
    _HANDLERS[step](paper)


# used by the local fallback. a step that raises marks the paper as failed,
# otherwise it would sit in the shelf as unfinished forever
def run_all(paper):
    for step in STEPS:
        try:
            run_step(paper, step)
        except Exception:
            logger.exception("step %s failed for paper %s", step, paper.id)
            paper.status = f"failed: {step}"
            paper.save()
            return


# n8n runs the five steps if it is up, otherwise we run them locally
def dispatch(paper):
    if settings.N8N_WEBHOOK_URL:
        try:
            resp = requests.post(settings.N8N_WEBHOOK_URL, json={"paper_id": paper.id}, timeout=5)
            # a 404 means the workflow is not active, so this is not a handoff
            resp.raise_for_status()
            paper.status = "sent to n8n"
            paper.save()
            return
        except requests.RequestException:
            pass  # n8n not reachable, fall back to the local thread
    paper.status = "processing"
    paper.save()
    threading.Thread(target=run_all, args=(paper,), daemon=True).start()
