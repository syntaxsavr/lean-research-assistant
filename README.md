# Lean Research Assistant

Upload a PDF. The app summarizes it, tags it, checks every reference against Crossref and Google Scholar and stores the paper in its memory. The chat answers questions about the stored papers. References that no database confirms stay marked as unverified.

Everything runs locally: `llama3.2:1b` in Ollama, n8n as orchestrator, Django as web app.

## Run

```
cp .env.example .env
docker compose up --build -d
```

The model runs on the CPU. Two helper containers do the setup: the model is pulled into the volume (about 1.3 GB on the first run) and the n8n workflow is imported and published.

* http://localhost:8000 web app
* http://localhost:5678 n8n editor

Model on an NVIDIA GPU:

```
sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml   # once
docker compose -f compose.yaml -f compose.gpu.yaml up --build -d
```

Model on an AMD GPU:

```
docker compose -f compose.yaml -f compose.gpu.amd.yaml up --build -d
```

Stop:

```
docker compose down          # keeps the data
docker compose down -v       # deletes papers, memory and the model
```

## Configuration

All settings live in `.env`:

| variable | default | meaning |
|---|---|---|
| `OLLAMA_MODEL` | `llama3.2:1b` | model that Ollama pulls and serves |
| `N8N_WEBHOOK_URL` | `http://n8n:5678/webhook/paper` | leave empty and the app runs the pipeline itself |
| `USE_GOOGLE_SCHOLAR` | `1` | set to `0` when Scholar rate limits the reference check |
| `CROSSREF_MAILTO` | empty | an address joins the polite pool of Crossref, which answers faster |
| `SECRET_KEY` | generated | set this in a real deployment |
| `ALLOWED_HOSTS` | `*` | comma separated host names |
| `WEB_WORKERS`, `WEB_THREADS` | `2`, `4` | gunicorn |

Set `HTTPS=1` when the app runs behind TLS. It then redirects to HTTPS, sets HSTS and marks the cookies as secure.

Papers, the database and the memory live in the `app_data` volume.

## API

| method | path | |
|---|---|---|
| GET | `/api/papers/` | list |
| POST | `/api/papers/` | upload, multipart, field `file` |
| GET | `/api/papers/<id>/` | one paper with summary and references |
| DELETE | `/api/papers/<id>/` | delete paper, references and memory |
| POST | `/api/papers/<id>/steps/<step>/` | run one pipeline step, this is what n8n calls |
| GET, POST | `/api/chat/` | history, or ask a question with `{"message": "..."}` |
| GET | `/api/metrics/` | duration, CPU and memory per operation |

The five steps are `extract`, `summarize`, `tag`, `verify` and `memorize`. n8n calls them in that order after an upload. If n8n is unreachable, the app runs the same steps in a background thread.
