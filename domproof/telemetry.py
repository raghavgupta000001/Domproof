"""Per-run accounting, without logging model inputs or page content."""

import json
from contextvars import ContextVar
from dataclasses import dataclass

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult


@dataclass
class Usage:
    calls: int = 0
    tokens: int = 0
    cloud: dict | None = None


usage: ContextVar[Usage | None] = ContextVar("usage", default=None)


class SafeConsole(SpanExporter):
    def export(self, spans):
        for s in spans:
            print(
                json.dumps(
                    {
                        "trace": format(s.context.trace_id, "032x"),
                        "span": s.name,
                        "ms": (s.end_time - s.start_time) // 1000000,
                    }
                )
            )
        return SpanExportResult.SUCCESS


provider = TracerProvider()
provider.add_span_processor(SimpleSpanProcessor(SafeConsole()))
tracer = provider.get_tracer("domproof")


def span(rid, name):
    """Reconnect spans to the same durable trace after redelivery or approval."""
    ctx = trace.SpanContext(int(rid, 16), 1, True, trace.TraceFlags(1))
    return tracer.start_as_current_span(
        name,
        context=trace.set_span_in_context(trace.NonRecordingSpan(ctx)),
        record_exception=False,
        set_status_on_exception=False,
    )
