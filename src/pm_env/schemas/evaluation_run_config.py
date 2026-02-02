import random
from typing import Any

from pydantic import BaseModel, Field

from .http_mcp_server_config import HttpMcpServerConfig
from .websocket_config import WebSocketConfig


class EvaluationRunConfig(BaseModel):
    run_id: str
    task_id: str
    model: str
    model_api_key: str
    random_seed: int = Field(default_factory=lambda: random.randint(0, 1_000_000))
    use_hints: bool = True

    # Vertex AI configuration
    vertex_ai_project: str | None = None
    """GCP project ID for Vertex AI. Required when using vertex_ai/* models."""

    vertex_ai_location: str | None = None
    """GCP region for Vertex AI. Required when using vertex_ai/* models."""

    mcp_server_config: HttpMcpServerConfig = HttpMcpServerConfig()

    websocket_config: WebSocketConfig = WebSocketConfig()
    """Where to stream the run's progress."""

    transcript_file: str | None = None
    """Where to save the run's transcript."""

    mongodb_uri: str | None = None
    """Where to update the run's progress."""

    use_fake_model: bool = False
    """Whether to use a fake model for evaluation."""

    extra_config: dict[Any, Any] | None = None
    """Custom configuration that allows hyperparameter search on tasks without
    having to rebuild the container image."""
