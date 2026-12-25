import json
from typing import Any, AsyncGenerator, Optional
import httpx
from pydantic import BaseModel

from tools import TOOLS_SCHEMA, execute_tool

DEFAULT_SYSTEM_PROMPT = (
    "You are Glimmer Agent, an autonomous, highly capable AI coding and task assistant "
    "built to work with Muse Glimmer 1.5. You have full access to workspace tools "
    "(list_files, read_file, write_file, edit_file, search_files, run_command, fetch_url). "
    "Plan carefully, use tools step-by-step to verify your work, recover from errors, and "
    "deliver complete, accurate results. Respond in the same language the user uses "
    "(including Roman Urdu, Urdu, Hindi, or English)."
)


class AgentConfig(BaseModel):
    base_url: str = "http://localhost:11434/v1"
    api_key: str = "ollama"
    model: str = "muse-glimmer-1.5-uncensored"
    reasoning_effort: str = "high"  # low, medium, high, xhigh, or none
    temperature: float = 0.6
    max_tokens: int = 8192
    max_steps: int = 15
    enable_tools: bool = True
    system_prompt: str = DEFAULT_SYSTEM_PROMPT


async def _call_chat_completion_stream(
    client: httpx.AsyncClient,
    config: AgentConfig,
    messages: list[dict[str, Any]],
) -> AsyncGenerator[dict[str, Any], None]:
    url = config.base_url.rstrip("/") + "/chat/completions"
    headers = {
        "Content-Type": "application/json",
    }
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"

    payload: dict[str, Any] = {
        "model": config.model,
        "messages": messages,
        "temperature": config.temperature,
        "max_tokens": config.max_tokens,
        "stream": True,
    }
    if config.enable_tools:
        payload["tools"] = TOOLS_SCHEMA
        payload["tool_choice"] = "auto"

    if config.reasoning_effort and config.reasoning_effort != "none":
        payload["reasoning_effort"] = config.reasoning_effort

    async with client.stream("POST", url, headers=headers, json=payload) as resp:
        if resp.status_code == 400 and "reasoning_effort" in payload:
            # Retry without reasoning_effort for backends that do not support the field
            await resp.aread()
            payload.pop("reasoning_effort", None)
            async with client.stream("POST", url, headers=headers, json=payload) as retry_resp:
                if retry_resp.status_code >= 400:
                    body = await retry_resp.aread()
                    raise RuntimeError(
                        f"Model API error ({retry_resp.status_code}): {body.decode('utf-8', 'replace')}"
                    )
                async for line in retry_resp.aiter_lines():
                    if line:
                        yield {"raw_line": line}
                return

        if resp.status_code >= 400:
            body = await resp.aread()
            raise RuntimeError(
                f"Model API error ({resp.status_code}): {body.decode('utf-8', 'replace')}"
            )

        async for line in resp.aiter_lines():
            if line:
                yield {"raw_line": line}


async def run_agent_stream(
    config: AgentConfig,
    history: list[dict[str, Any]],
    user_text: str,
    image_data_url: Optional[str] = None,
) -> AsyncGenerator[dict[str, Any], None]:
    """Run the multi-step agent loop and yield SSE-friendly event dicts."""
    if image_data_url:
        user_content: Any = [
            {"type": "text", "text": user_text},
            {"type": "image_url", "image_url": {"url": image_data_url}},
        ]
    else:
        user_content = user_text

    history.append({"role": "user", "content": user_content})

    async with httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=15.0)) as client:
        for step in range(1, config.max_steps + 1):
            yield {"type": "status", "step": step, "message": f"Step {step}: Thinking..."}

            messages = [{"role": "system", "content": config.system_prompt}] + history

            assistant_text = ""
            reasoning_text = ""
            tool_calls_map: dict[int, dict[str, Any]] = {}

            try:
                async for chunk_wrap in _call_chat_completion_stream(client, config, messages):
                    line = chunk_wrap["raw_line"]
                    if not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue

                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}

                    # Reasoning tokens (OpenAI/Unsloth/llama.cpp/DeepSeek style)
                    r_chunk = delta.get("reasoning_content") or delta.get("reasoning") or ""
                    if r_chunk:
                        reasoning_text += r_chunk
                        yield {"type": "thinking", "delta": r_chunk}

                    # Normal assistant text
                    c_chunk = delta.get("content") or ""
                    if c_chunk:
                        assistant_text += c_chunk
                        yield {"type": "content", "delta": c_chunk}

                    # Tool calls accumulation
                    for tc in delta.get("tool_calls") or []:
                        idx = tc.get("index", 0)
                        if idx not in tool_calls_map:
                            tool_calls_map[idx] = {
                                "id": tc.get("id") or f"call_{step}_{idx}",
                                "type": "function",
                                "function": {"name": "", "arguments": ""},
                            }
                        if tc.get("id"):
                            tool_calls_map[idx]["id"] = tc["id"]
                        fn = tc.get("function") or {}
                        if fn.get("name"):
                            tool_calls_map[idx]["function"]["name"] += fn["name"]
                        if fn.get("arguments"):
                            tool_calls_map[idx]["function"]["arguments"] += fn["arguments"]

            except httpx.ConnectError:
                yield {
                    "type": "error",
                    "message": (
                        f"Cannot connect to model server at {config.base_url}. "
                        "Make sure Ollama, LM Studio, or llama.cpp is running, or update Base URL in Settings."
                    ),
                }
                return
            except Exception as exc:
                yield {"type": "error", "message": str(exc)}
                return

            ordered_tool_calls = [tool_calls_map[k] for k in sorted(tool_calls_map.keys())]

            if not ordered_tool_calls:
                history.append({"role": "assistant", "content": assistant_text})
                yield {"type": "done"}
                return

            # Append assistant message with tool_calls
            history.append(
                {
                    "role": "assistant",
                    "content": assistant_text or None,
                    "tool_calls": ordered_tool_calls,
                }
            )

            # Execute each tool call
            for tc in ordered_tool_calls:
                fn_name = tc["function"]["name"]
                raw_args = tc["function"]["arguments"]
                try:
                    parsed_args = json.loads(raw_args) if raw_args.strip() else {}
                except json.JSONDecodeError:
                    parsed_args = {}

                yield {
                    "type": "tool_call",
                    "id": tc["id"],
                    "name": fn_name,
                    "arguments": parsed_args,
                }

                result = execute_tool(fn_name, parsed_args)

                yield {
                    "type": "tool_result",
                    "id": tc["id"],
                    "name": fn_name,
                    "result": result,
                }

                history.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "name": fn_name,
                        "content": result,
                    }
                )

        yield {
            "type": "error",
            "message": f"Reached max_steps ({config.max_steps}). You can increase Max Steps in Settings.",
        }
