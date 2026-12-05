from .config import configure_model, model_status, provider, test_model_connection
from .llm_client import RejectRedirects
from .llm_client import model_request as _raw_model_request
from .nlu_zh import (
    ALL_RECOMMENDED,
    CUISINE_ALIASES,
    ORDINAL,
    extract_dish_changes,
    find_dish_mentions,
    parse_budget_yuan,
    requested_actions,
    requested_category,
)
from .orchestrator import (
    apply_current_request,
    events,
    fallback,
    history,
    last_plan,
    offered,
    respond,
    snapshot_preferences,
)
from .retrieval import check_prompt_injection, detect_ambiguous_dish_query, retrieve_relevant_menu, summarize_menu_overview
from .tools import PROMPT, TOOLS, change_draft, draft_summary, execute, extract_cuisines, preferences


def model_request(config, messages, deadline, emit):
    return _raw_model_request(config, messages, deadline, emit, TOOLS)


__all__ = [
    "ALL_RECOMMENDED",
    "CUISINE_ALIASES",
    "ORDINAL",
    "PROMPT",
    "RejectRedirects",
    "TOOLS",
    "apply_current_request",
    "change_draft",
    "check_prompt_injection",
    "configure_model",
    "detect_ambiguous_dish_query",
    "draft_summary",
    "events",
    "execute",
    "extract_cuisines",
    "extract_dish_changes",
    "fallback",
    "find_dish_mentions",
    "history",
    "last_plan",
    "model_request",
    "model_status",
    "offered",
    "parse_budget_yuan",
    "preferences",
    "provider",
    "requested_actions",
    "requested_category",
    "respond",
    "retrieve_relevant_menu",
    "snapshot_preferences",
    "summarize_menu_overview",
    "test_model_connection",
]
