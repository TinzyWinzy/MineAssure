"""Process-local HTTP metrics in the Prometheus text exposition format.

No dependency is added. Labels are bounded by using the matched route
template rather than the raw path, so a client cannot grow memory by
requesting random URLs. The registry is per process, which is correct for
a stateless API, a scraper sums instances.
"""

from __future__ import annotations

from collections import defaultdict
from threading import Lock

LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


class HttpMetrics:
    def __init__(self) -> None:
        self._lock = Lock()
        self._requests: dict[tuple[str, str, str], int] = defaultdict(int)
        self._buckets: dict[str, list[int]] = defaultdict(
            lambda: [0] * len(LATENCY_BUCKETS)
        )
        self._sum: dict[str, float] = defaultdict(float)
        self._count: dict[str, int] = defaultdict(int)

    def observe(self, method: str, route: str, status: int, seconds: float) -> None:
        with self._lock:
            self._requests[(method, route, str(status))] += 1
            buckets = self._buckets[route]
            for index, bound in enumerate(LATENCY_BUCKETS):
                if seconds <= bound:
                    buckets[index] += 1
            self._sum[route] += seconds
            self._count[route] += 1

    def render(self) -> str:
        with self._lock:
            lines = [
                "# HELP mineassure_http_requests_total Total HTTP requests.",
                "# TYPE mineassure_http_requests_total counter",
            ]
            for (method, route, status), count in sorted(self._requests.items()):
                lines.append(
                    "mineassure_http_requests_total"
                    f'{{method="{_escape(method)}",route="{_escape(route)}",'
                    f'status="{_escape(status)}"}} {count}'
                )
            lines += [
                "# HELP mineassure_http_request_duration_seconds Request latency.",
                "# TYPE mineassure_http_request_duration_seconds histogram",
            ]
            for route in sorted(self._buckets):
                for bound, count in zip(LATENCY_BUCKETS, self._buckets[route]):
                    lines.append(
                        "mineassure_http_request_duration_seconds_bucket"
                        f'{{route="{_escape(route)}",le="{bound:g}"}} {count}'
                    )
                lines.append(
                    "mineassure_http_request_duration_seconds_bucket"
                    f'{{route="{_escape(route)}",le="+Inf"}} {self._count[route]}'
                )
                lines.append(
                    "mineassure_http_request_duration_seconds_sum"
                    f'{{route="{_escape(route)}"}} {self._sum[route]:.6f}'
                )
                lines.append(
                    "mineassure_http_request_duration_seconds_count"
                    f'{{route="{_escape(route)}"}} {self._count[route]}'
                )
            return "\n".join(lines) + "\n"

    def reset(self) -> None:
        with self._lock:
            self._requests.clear()
            self._buckets.clear()
            self._sum.clear()
            self._count.clear()


metrics = HttpMetrics()
