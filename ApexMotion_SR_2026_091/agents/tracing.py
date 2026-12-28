"""LangSmith tracing. LangGraph uploads runs itself when LANGSMITH_TRACING=true.

Off by default: a trace sends the prompts, tool results and supplier text to LangSmith.
"""
import os


def trace_config(run_id, incident, versions):
    return {"run_id": run_id, "run_name": f"{incident} investigation", "recursion_limit": 15,
            "tags": ["apexmotion", incident], "metadata": {"incident": incident, "audit_run_id": str(run_id), **versions}}


def trace_info(run_id):
    enabled = os.getenv("LANGSMITH_TRACING", "").lower() == "true"
    if enabled and not os.getenv("LANGSMITH_API_KEY"):
        return {"enabled": False, "reason": "LANGSMITH_TRACING is true but LANGSMITH_API_KEY is empty"}
    if not enabled:
        return {"enabled": False, "reason": "LANGSMITH_TRACING is not true"}
    return {"enabled": True, "project": os.getenv("LANGSMITH_PROJECT", "default"), "trace_id": str(run_id)}


def flush():
    """Wait for background uploads; needed before a short-lived script exits."""
    from langchain_core.tracers.langchain import wait_for_all_tracers
    wait_for_all_tracers()
