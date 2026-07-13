import time
from contextlib import contextmanager

import psutil

from ..models import MetricRecord


def record(operation, duration_ms):
    proc = psutil.Process()
    MetricRecord.objects.create(
        operation=operation,
        duration_ms=duration_ms,
        cpu_percent=psutil.cpu_percent(interval=None),
        mem_mb=proc.memory_info().rss / (1024 * 1024),
    )


@contextmanager
def measure(operation):
    start = time.time()
    try:
        yield
    finally:
        record(operation, (time.time() - start) * 1000)
