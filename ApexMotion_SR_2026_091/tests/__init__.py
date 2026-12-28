"""Tests never upload traces and never call EURI unless RUN_LIVE_EURI=1."""
import os

os.environ["LANGSMITH_TRACING"] = "false"
