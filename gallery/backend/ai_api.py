# Copyright (c) 2025 Long Hao
# Licensed under the MIT License
"""AI Agent API for AuroraView Gallery.

This module provides the backend API handlers for the AI Agent sidebar,
enabling natural language interaction with the Gallery application.
Uses the auroraview-ai package for Pydantic AI-based agent functionality.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from typing import TYPE_CHECKING, Any, Callable

from auroraview_ai import (
    AVAILABLE_MODELS,
    AgentConfig,
    AuroraAgent,
    ProviderType,
    get_models_for_provider,
)

if TYPE_CHECKING:
    from auroraview import WebView

logger = logging.getLogger(__name__)

# Global AI agent instance
_ai_agent: AuroraAgent | None = None
_ai_agent_error: str | None = None
_agent_lock = threading.Lock()


def get_ai_agent() -> AuroraAgent | None:
    """Get the global AI agent instance."""
    return _ai_agent


def _get_api_key_status() -> dict[str, bool]:
    """Check which API keys are configured."""
    return {
        "openai": bool(os.environ.get("OPENAI_API_KEY")),
        "anthropic": bool(os.environ.get("ANTHROPIC_API_KEY")),
        "gemini": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")),
        "google": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")),
        "deepseek": bool(os.environ.get("DEEPSEEK_API_KEY")),
        "groq": bool(os.environ.get("GROQ_API_KEY")),
        "ollama": bool(os.environ.get("OLLAMA_BASE_URL")),
    }


# Type alias for emit callback
EmitCallback = Callable[[str, dict[str, Any]], None]


def register_ai_apis(
    webview: "WebView", emit_callback: EmitCallback | None = None
) -> dict[str, Callable[..., Any]]:
    """Register AI Agent API handlers with WebView.

    Args:
        webview: WebView instance to register APIs with
        emit_callback: Optional emit callback for sending events to frontend.
            If None, will use webview.create_emitter() (development mode).
            In packed mode, pass the packed_emit_callback to ensure events
            are sent via stdout to the Rust CLI.

    Returns:
        Dict of API function references for cleanup
    """
    global _ai_agent, _ai_agent_error

    # Create AI agent with the WebView when a usable provider is configured.
    api_keys = _get_api_key_status()
    logger.info("API key status checked.")

    if api_keys["openai"]:
        default_model = "gpt-4o"
    elif api_keys["anthropic"]:
        default_model = "claude-3-5-sonnet-20241022"
    elif api_keys["gemini"]:
        default_model = "gemini-2.0-flash-exp"
    elif api_keys["deepseek"]:
        default_model = "deepseek-chat"
    elif api_keys["ollama"]:
        default_model = "llama3.2"
    else:
        default_model = None

    logger.info("Selected default model: %s", default_model or "none")

    # Set up event emission for development mode if no callback provided
    effective_emit_callback = emit_callback
    if effective_emit_callback is None:
        # Development mode: create thread-safe emitter once at registration time
        _thread_safe_emitter = None

        def get_emitter():
            """Get or create thread-safe emitter lazily on main thread."""
            nonlocal _thread_safe_emitter
            if _thread_safe_emitter is None:
                try:
                    _thread_safe_emitter = webview.create_emitter()
                except Exception as e:
                    logger.warning("Failed to create emitter: %s", e)
                    return None
            return _thread_safe_emitter

        # Initialize emitter on main thread
        get_emitter()

        def dev_emit_callback(event_name: str, data: dict[str, Any]) -> None:
            """Forward events to WebView via emitter in dev mode."""
            try:
                emitter = get_emitter()
                if emitter:
                    emitter.emit(event_name, data)
            except Exception as e:
                logger.debug("Failed to emit event: %s", e)

        effective_emit_callback = dev_emit_callback

    if default_model is None:
        _ai_agent_error = (
            "AI agent unavailable: configure OPENAI_API_KEY, ANTHROPIC_API_KEY, "
            "GEMINI_API_KEY, DEEPSEEK_API_KEY, or OLLAMA_BASE_URL."
        )
        logger.warning(_ai_agent_error)
    else:
        # System prompt for Gallery AI assistant
        system_prompt = """You are an AI assistant integrated into AuroraView Gallery.
You help users explore and run code examples, understand AuroraView features,
and provide guidance on WebView development.

Available capabilities:
- Run Python examples from the gallery
- Explain code and concepts
- Help with AuroraView API usage
- Answer questions about WebView development

Be concise and helpful. When referencing code examples, mention them by name."""

        config = AgentConfig(
            model=default_model,
            system_prompt=system_prompt,
        )

        if api_keys["deepseek"] and default_model.startswith("deepseek-"):
            config.api_key = os.environ.get("DEEPSEEK_API_KEY")

        try:
            with _agent_lock:
                _ai_agent = AuroraAgent(
                    config=config,
                    webview=webview,
                    emit_callback=effective_emit_callback,
                    auto_discover_apis=True,
                )
                _ai_agent_error = None

            _ai_agent.set_emit_callback(effective_emit_callback)
            tool_count = _ai_agent.discover_tools()
            logger.info("AI Agent initialized with %d tools discovered", tool_count)
        except Exception as e:
            with _agent_lock:
                _ai_agent = None
                _ai_agent_error = str(e)
            logger.warning("AI Agent disabled: %s", e)

    # ==================== API Handlers ====================

    @webview.bind_call("ai.chat")
    def ai_chat(message: str, session_id: str | None = None) -> dict[str, Any]:
        """Send a message to the AI agent.

        Args:
            message: User message text
            session_id: Optional session ID for conversation continuity

        Returns:
            Dict with status and response or error
        """
        if not _ai_agent:
            return {"status": "error", "message": _ai_agent_error or "AI agent not initialized"}

        try:
            response = _ai_agent.chat_sync(message, session_id=session_id)
            return {"status": "ok", "response": response}
        except ImportError as e:
            return {
                "status": "error",
                "message": f"Missing AI package: {e}. Install with: pip install pydantic-ai-slim[openai]",
            }
        except Exception as e:
            logger.exception("Error in ai.chat")
            return {"status": "error", "message": str(e)}

    @webview.bind_call("ai.chat_stream")
    def ai_chat_stream(message: str, session_id: str | None = None) -> dict[str, Any]:
        """Send a message with streaming response.

        The response will be streamed via AG-UI events (agui:text_message_content).

        Args:
            message: User message text
            session_id: Optional session ID

        Returns:
            Dict with status (streaming is handled via events)
        """
        if not _ai_agent:
            return {"status": "error", "message": _ai_agent_error or "AI agent not initialized"}

        async def stream_chat():
            try:
                async for _ in _ai_agent.chat_stream(message, session_id=session_id):
                    pass  # Events are emitted via callback
            except Exception as e:
                logger.exception("Error in streaming chat")
                # Emit error via callback
                if effective_emit_callback:
                    effective_emit_callback("agui:run_error", {"message": str(e)})

        def run_async():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(stream_chat())

        # Run in background thread
        thread = threading.Thread(target=run_async, daemon=True)
        thread.start()

        return {"status": "streaming"}

    @webview.bind_call("ai.get_config")
    def ai_get_config() -> dict[str, Any]:
        """Get current AI configuration.

        Returns:
            Dict with model, temperature, provider, etc.
        """
        if not _ai_agent:
            return {
                "status": "error",
                "message": _ai_agent_error or "AI agent not initialized",
                "model": default_model or "unavailable",
                "provider": "none",
            }

        return {
            "model": _ai_agent.config.model,
            "temperature": _ai_agent.config.temperature,
            "max_tokens": _ai_agent.config.max_tokens,
            "provider": _ai_agent.config.infer_provider().value,
        }

    @webview.bind_call("ai.set_config")
    def ai_set_config(
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        system_prompt: str | None = None,
    ) -> dict[str, Any]:
        """Update AI configuration.

        Args:
            model: New model name
            temperature: New temperature (0.0 - 2.0)
            max_tokens: New max tokens
            system_prompt: New system prompt

        Returns:
            Updated configuration
        """
        if not _ai_agent:
            return {"status": "error", "message": _ai_agent_error or "AI agent not initialized"}

        if model is not None:
            # Set provider-specific API key BEFORE switching models
            # This ensures the new agent is created with correct credentials
            if model.startswith("deepseek-"):
                api_key = os.environ.get("DEEPSEEK_API_KEY")
                if not api_key:
                    return {
                        "status": "error",
                        "message": "DEEPSEEK_API_KEY environment variable not set",
                    }
                _ai_agent.config.api_key = api_key
            else:
                _ai_agent.config.api_key = None
            # Update model - this recreates the internal agent with new config
            _ai_agent.model = model
        if temperature is not None:
            _ai_agent.config.temperature = max(0.0, min(2.0, temperature))
        if max_tokens is not None:
            _ai_agent.config.max_tokens = max_tokens
        if system_prompt is not None:
            _ai_agent.config.system_prompt = system_prompt

        return ai_get_config()

    @webview.bind_call("ai.get_models")
    def ai_get_models(provider: str | None = None) -> list[dict[str, Any]]:
        """Get available AI models.

        Args:
            provider: Optional provider filter (openai, anthropic, etc.)

        Returns:
            List of model info dicts
        """
        api_keys = _get_api_key_status()

        if provider:
            try:
                ptype = ProviderType(provider)
                models = get_models_for_provider(ptype)
            except ValueError:
                models = []
        else:
            models = AVAILABLE_MODELS

        return [
            {
                "id": m.id,
                "name": m.name,
                "provider": m.provider.value,
                "description": m.description,
                "context_window": m.context_window,
                "supports_vision": m.supports_vision,
                "supports_tools": m.supports_tools,
                "available": api_keys.get(m.provider.value, False),
            }
            for m in models
        ]

    @webview.bind_call("ai.get_api_keys")
    def ai_get_api_keys() -> dict[str, bool]:
        """Check which API keys are configured.

        Returns:
            Dict mapping provider name to availability
        """
        return _get_api_key_status()

    @webview.bind_call("ai.get_tools")
    def ai_get_tools() -> list[dict[str, Any]]:
        """Get available AI tools.

        Returns:
            List of tool definitions
        """
        if not _ai_agent:
            return []

        return [
            {
                "name": t.name,
                "description": t.description,
                "parameters": t.get_schema(),
            }
            for t in _ai_agent.get_tools()
        ]

    @webview.bind_call("ai.get_session")
    def ai_get_session(session_id: str | None = None) -> dict[str, Any]:
        """Get session information.

        Args:
            session_id: Optional specific session ID

        Returns:
            Session info with messages
        """
        if not _ai_agent:
            return {"status": "error", "message": _ai_agent_error or "AI agent not initialized"}

        sid = _ai_agent.get_session(session_id)
        messages = _ai_agent._sessions.get(sid, [])
        return {
            "id": sid,
            "messages": messages,
        }

    @webview.bind_call("ai.clear_session")
    def ai_clear_session(session_id: str | None = None) -> dict[str, Any]:
        """Clear chat session.

        Args:
            session_id: Optional specific session ID

        Returns:
            Status dict
        """
        if not _ai_agent:
            return {"status": "error", "message": _ai_agent_error or "AI agent not initialized"}

        _ai_agent.clear_session(session_id)
        return {"status": "ok"}

    @webview.bind_call("ai.discover_tools")
    def ai_discover_tools() -> dict[str, Any]:
        """Re-discover tools from bound APIs.

        Returns:
            Number of tools discovered
        """
        if not _ai_agent:
            return {"status": "error", "message": _ai_agent_error or "AI agent not initialized"}

        count = _ai_agent.discover_tools()
        return {"status": "ok", "count": count}

    logger.info("Registered AI Agent APIs")

    return {
        "ai_chat": ai_chat,
        "ai_get_config": ai_get_config,
        "ai_set_config": ai_set_config,
        "ai_get_models": ai_get_models,
        "ai_get_tools": ai_get_tools,
    }


def cleanup_ai_agent() -> None:
    """Cleanup AI agent resources."""
    global _ai_agent
    with _agent_lock:
        _ai_agent = None
    logger.info("AI Agent cleaned up")
