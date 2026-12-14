"""OpenTelemetry OTLP span exporter targeting self-hosted Langfuse."""

import base64
import contextlib
import os

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.requests import RequestsInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor


class TelemetryTracer:
    """Configures OTLP GenAI tracing and records real provider token telemetry."""

    _bootstrapped: bool = False
    SERVICE_NAME = "ztpg-payment-orchestrator"

    @classmethod
    def initialize(cls, fastapi_app=None):
        if cls._bootstrapped:
            return trace.get_tracer(cls.SERVICE_NAME)

        langfuse_host = os.environ.get("LANGFUSE_URL", "http://langfuse-web:3000")
        pub_key = os.environ.get("LANGFUSE_PUBLIC_KEY", "")
        sec_key = os.environ.get("LANGFUSE_SECRET_KEY", "")
        basic_creds = base64.b64encode(f"{pub_key}:{sec_key}".encode()).decode()

        provider = TracerProvider(resource=Resource.create({"service.name": cls.SERVICE_NAME}))
        exporter = OTLPSpanExporter(
            endpoint=f"{langfuse_host}/api/public/otel/v1/traces",
            headers={
                "Authorization": f"Basic {basic_creds}",
                "x-langfuse-ingestion-version": "4",
            },
        )
        provider.add_span_processor(BatchSpanProcessor(exporter))
        trace.set_tracer_provider(provider)

        RequestsInstrumentor().instrument()
        if fastapi_app is not None:
            from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

            FastAPIInstrumentor.instrument_app(fastapi_app)

        cls._bootstrapped = True
        return trace.get_tracer(cls.SERVICE_NAME)

    @classmethod
    @contextlib.contextmanager
    def observe_model_call(cls, agent_id: str, route_alias: str, operation: str = "chat"):
        tracer = trace.get_tracer(cls.SERVICE_NAME)
        with tracer.start_as_current_span(f"{operation}:{route_alias}") as span:
            span.set_attribute("gen_ai.system", "litellm")
            span.set_attribute("gen_ai.operation.name", operation)
            span.set_attribute("gen_ai.request.model", route_alias)
            span.set_attribute("gen_ai.agent.name", agent_id)

            def attach_token_metrics(completion_obj) -> None:
                usage = getattr(completion_obj, "usage", None)
                if usage is not None:
                    span.set_attribute("gen_ai.usage.input_tokens", usage.prompt_tokens)
                    span.set_attribute("gen_ai.usage.output_tokens", usage.completion_tokens)
                actual_model = getattr(completion_obj, "model", None)
                if actual_model:
                    span.set_attribute("gen_ai.response.model", actual_model)

            yield attach_token_metrics
