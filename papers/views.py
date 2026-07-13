import json
import time

from django.db.models import Avg, Count, Max, Min
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST

from .models import ChatMessage, MetricRecord, Paper, Tag
from .services import memory, metrics, pipeline


# html pages

def index(request):
    papers = Paper.objects.order_by("-uploaded_at").prefetch_related("tags")
    # the template auto refreshes while a paper is still running, failed
    # papers count as finished or the page would refresh forever
    processing = (
        papers.exclude(status__in=["done", "verified"])
        .exclude(status__startswith="failed")
        .exists()
    )
    return render(request, "papers/index.html", {"papers": papers, "processing": processing})


@require_POST
def upload(request):
    f = request.FILES.get("file")
    if not f or not f.name.lower().endswith(".pdf"):
        return redirect("index")
    paper = Paper.objects.create(file=f, title=request.POST.get("title", "").strip())
    pipeline.dispatch(paper)  # to n8n, or to a local thread if n8n is down
    return redirect("index")


def detail(request, pk):
    return render(request, "papers/detail.html", {"paper": get_object_or_404(Paper, pk=pk)})


def chat_page(request):
    if not request.session.session_key:
        request.session.create()  # the chat history is stored per session key
    messages = ChatMessage.objects.filter(session_key=request.session.session_key)
    return render(request, "papers/chat.html", {"messages": messages})


def metrics_page(request):
    return render(request, "papers/metrics.html", {
        "aggregates": _metric_aggregates(),
        "recent": MetricRecord.objects.all()[:50],
    })


# rest api, the endpoints are listed in the readme
# csrf is off here because n8n and the benchmark script have no token

def _error(message, status):
    return JsonResponse({"error": message}, status=status)


# full=True also returns the summary and the references
def _paper_json(paper, full=False):
    data = {
        "id": paper.id,
        "url": f"/api/papers/{paper.id}/",
        "title": paper.title,
        "status": paper.status,
        "uploaded_at": paper.uploaded_at.isoformat(),
        "tags": [t.name for t in paper.tags.all()],
        "refs_total": paper.refs_total,
        "refs_verified": paper.refs_verified,
        "pdf": paper.file.url if paper.file else None,
    }
    if full:
        data["summary"] = paper.summary
        data["references"] = [
            {
                "raw_text": r.raw_text,
                "matched_title": r.matched_title,
                "source": r.source,
                "score": r.score,
                "verified": r.verified,
            }
            for r in paper.references.all()
        ]
    return data


@csrf_exempt
@require_http_methods(["GET", "POST"])
def papers_collection(request):
    if request.method == "GET":
        papers = Paper.objects.order_by("-uploaded_at").prefetch_related("tags")
        return JsonResponse({"papers": [_paper_json(p) for p in papers]})

    # post is the upload, multipart with a file field
    f = request.FILES.get("file")
    if not f:
        return _error("missing 'file' field", 400)
    if not f.name.lower().endswith(".pdf"):
        return _error("only pdf files allowed", 400)
    paper = Paper.objects.create(file=f, title=request.POST.get("title", "").strip())
    pipeline.dispatch(paper)
    resp = JsonResponse(_paper_json(paper), status=201)
    resp["Location"] = f"/api/papers/{paper.id}/"
    return resp


@csrf_exempt
@require_http_methods(["GET", "DELETE"])
def paper_resource(request, pk):
    paper = get_object_or_404(Paper, pk=pk)

    if request.method == "GET":
        return JsonResponse(_paper_json(paper, full=True))

    # delete the pdf first, then the row, references and memory entry
    # follow through on_delete=CASCADE
    paper.file.delete(save=False)
    paper.delete()
    Tag.objects.filter(paper__isnull=True).delete()  # drop tags without a paper
    return HttpResponse(status=204)


# n8n calls this endpoint once per pipeline step, in order
@csrf_exempt
@require_POST
def paper_step(request, pk, step):
    paper = get_object_or_404(Paper, pk=pk)
    if step not in pipeline.STEPS:
        return _error(f"unknown step, pick one of {pipeline.STEPS}", 404)
    try:
        with metrics.measure(f"step_{step}"):
            pipeline.run_step(paper, step)
    except Exception as exc:  # noqa: BLE001, n8n needs json and not djangos html error page
        paper.status = f"failed: {step}"
        paper.save()
        return _error(f"step '{step}' failed: {exc}", 502)
    return JsonResponse({"paper_id": paper.id, "step": step, "status": paper.status})


@csrf_exempt
@require_http_methods(["GET", "POST"])
def chat(request):
    if not request.session.session_key:
        request.session.create()
    key = request.session.session_key

    if request.method == "GET":
        msgs = ChatMessage.objects.filter(session_key=key)
        return JsonResponse({"messages": [
            {"role": m.role, "content": m.content, "created_at": m.created_at.isoformat()}
            for m in msgs
        ]})

    try:
        message = json.loads(request.body).get("message", "").strip()
    except json.JSONDecodeError:
        return _error("body must be json", 400)
    if not message:
        return _error("missing 'message'", 400)

    start = time.time()
    reply, used_papers = memory.answer(key, message)
    return JsonResponse({
        "reply": reply,
        "used_papers": used_papers,  # the ui shows which memory was used
        "latency_ms": round((time.time() - start) * 1000, 1),
    })


# average, min and max per operation, the metrics page and the benchmark use this
def _metric_aggregates():
    return list(
        MetricRecord.objects.values("operation").annotate(
            count=Count("id"),
            avg_ms=Avg("duration_ms"),
            min_ms=Min("duration_ms"),
            max_ms=Max("duration_ms"),
            avg_cpu=Avg("cpu_percent"),
            avg_mem_mb=Avg("mem_mb"),
        ).order_by("operation")
    )


@require_http_methods(["GET"])
def metrics_api(request):
    return JsonResponse({"aggregates": _metric_aggregates()})
