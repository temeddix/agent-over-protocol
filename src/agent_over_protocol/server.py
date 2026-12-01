# Copyright (c) 2026 Danny Kim
"""ASGI server factory for the A2A agent."""

from __future__ import annotations

from typing import TYPE_CHECKING

from a2a.server.agent_execution import SimpleRequestContextBuilder
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes.agent_card_routes import create_agent_card_routes
from a2a.server.routes.jsonrpc_routes import create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.responses import JSONResponse
from starlette.routing import Route

from agent_over_protocol.agent_card import build_agent_card
from agent_over_protocol.auth import ApiKeyMiddleware
from agent_over_protocol.context import FileInstructionProvider
from agent_over_protocol.conversation import ConversationStore, SQLiteConversationStore
from agent_over_protocol.executor import ChatAgentExecutor
from agent_over_protocol.llm import ChatBackend, OpenAICompatibleBackend
from agent_over_protocol.settings import Settings, normalize_path
from agent_over_protocol.tools import build_workspace_tools

if TYPE_CHECKING:
    from a2a.types import AgentCard
    from starlette.requests import Request
    from starlette.responses import Response


HEALTH_PATH = "/healthz"


async def _health(_: Request) -> Response:
    return JSONResponse({"status": "ok"})


def create_app(
    *,
    settings: Settings | None = None,
    backend: ChatBackend | None = None,
    conversation_store: ConversationStore | None = None,
) -> Starlette:
    """Create the A2A ASGI application."""
    resolved_settings = settings or Settings()
    resolved_backend = backend or OpenAICompatibleBackend.from_settings(
        resolved_settings
    )
    instruction_provider = FileInstructionProvider.from_settings(resolved_settings)
    resolved_conversation_store = conversation_store or SQLiteConversationStore(
        resolved_settings.agent_conversation_db_path,
        max_messages=resolved_settings.agent_conversation_max_messages,
    )
    tools = build_workspace_tools(resolved_settings)
    agent_card = build_agent_card(resolved_settings)
    task_store = InMemoryTaskStore()
    request_handler = DefaultRequestHandler(
        agent_executor=ChatAgentExecutor(
            resolved_backend,
            conversation_store=resolved_conversation_store,
            instruction_provider=instruction_provider,
            tools=tools,
        ),
        task_store=task_store,
        agent_card=agent_card,
        request_context_builder=SimpleRequestContextBuilder(
            should_populate_referred_tasks=True,
            task_store=task_store,
        ),
    )

    card_paths = _agent_card_paths(resolved_settings)
    routes = [
        Route(HEALTH_PATH, _health, methods=["GET"]),
        *_agent_card_routes(card_paths, agent_card),
        *create_jsonrpc_routes(
            request_handler=request_handler,
            rpc_url=normalize_path(resolved_settings.agent_rpc_path),
            enable_v0_3_compat=True,
        ),
    ]
    api_key_guard = Middleware(
        ApiKeyMiddleware,
        api_key=resolved_settings.aop_api_key,
        open_paths={HEALTH_PATH, *card_paths},
    )
    return Starlette(routes=routes, middleware=[api_key_guard])


def _agent_card_paths(settings: Settings) -> list[str]:
    standard_path = normalize_path(settings.agent_standard_card_path)
    candidates = (
        normalize_path(settings.agent_card_path),
        standard_path,
        _prefixed_card_path(settings.agent_rpc_path, standard_path),
    )
    return list(dict.fromkeys(candidates))


def _agent_card_routes(
    card_paths: list[str],
    agent_card: AgentCard,
) -> list[Route]:
    routes: list[Route] = []
    for card_path in card_paths:
        routes.extend(create_agent_card_routes(agent_card, card_url=card_path))
    return routes


def _prefixed_card_path(prefix: str, card_path: str) -> str:
    normalized_prefix = normalize_path(prefix).rstrip("/")
    normalized_card_path = normalize_path(card_path)
    if not normalized_prefix:
        return normalized_card_path
    return f"{normalized_prefix}{normalized_card_path}"
