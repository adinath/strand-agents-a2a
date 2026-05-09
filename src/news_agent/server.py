"""A2A server wiring."""

from __future__ import annotations

import structlog
from strands.multiagent.a2a import A2AServer

from . import __version__
from .agent import build_news_agent
from .config import Settings, load_sources
from .models import build_model
from .pipeline import Pipeline

_log = structlog.get_logger(__name__)


def build_server(settings: Settings) -> A2AServer:
    sources = load_sources(settings.sources_file)
    model = build_model(settings)
    pipeline = Pipeline(sources=sources, model=model, settings=settings)
    agent = build_news_agent(model=model, pipeline=pipeline)

    _log.info(
        "server.built",
        provider=settings.model_provider.value,
        sources=[s.name for s in sources],
        host=settings.server_host,
        port=settings.server_port,
    )

    return A2AServer(
        agent=agent,
        host=settings.server_host,
        port=settings.server_port,
        version=__version__,
    )


def run_server(settings: Settings) -> None:
    server = build_server(settings)
    server.serve()
