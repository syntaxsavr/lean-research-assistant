import time

import requests
from django.conf import settings

from . import metrics


# one call to the local ollama runtime
def generate(prompt, system="", json_format=False, operation="llm_generate"):
    payload = {
        "model": settings.OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.2},
    }
    if system:
        payload["system"] = system
    if json_format:
        payload["format"] = "json"
    start = time.time()
    resp = requests.post(f"{settings.OLLAMA_URL}/api/generate", json=payload, timeout=600)
    if resp.status_code == 404:
        # ollama answers 404 when the model is not pulled yet, this looks
        # like a wrong url but is not, so we say what is really missing
        raise RuntimeError(
            f"ollama has no model '{settings.OLLAMA_MODEL}'. "
            f"pull it with: docker compose exec ollama ollama pull {settings.OLLAMA_MODEL} "
            f"(or restart the stack, ollama-init does this automatically)"
        )
    resp.raise_for_status()
    metrics.record(operation, (time.time() - start) * 1000)
    return resp.json()["response"]
