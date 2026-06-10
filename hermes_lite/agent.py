from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from .approval import ApprovalManager
from .compression import ConversationCompressor
from .context_files import load_context_files
from .memory import MemoryStore
from .messages import assistant_message_from_openai, parse_tool_calls, tool_result_message
from .model import ModelClient
from .sandbox import Sandbox
from .state import StateStore
from .todo import TodoStore
from .tools.registry import ToolRegistry
from .usage import merge_usage


StreamCallback = Callable[[str], None]


class Agent:
    def __init__(
        self,
        *,
        model: ModelClient,
        registry: ToolRegistry,
        state: StateStore,
        approval: ApprovalManager,
        sandbox: Sandbox,
        memory: MemoryStore,
        compressor: ConversationCompressor,
        todo_store: TodoStore,
        session_id: str,
        workspace: Path,
        config: dict[str, Any],
    ) -> None:
        self.model = model
        self.registry = registry
        self.state = state
        self.approval = approval
        self.sandbox = sandbox
        self.memory = memory
        self.compressor = compressor
        self.todo_store = todo_store
        self.session_id = session_id
        self.workspace = workspace
        self.config = config
        self.max_iterations = int(config.get("agent", {}).get("max_iterations", 20))

    def run(self, user_message: str, stream_callback: StreamCallback | None = None) -> dict[str, Any]:
        system_prompt = str(self.config.get("agent", {}).get("system_prompt", "You are a helpful coding agent."))
        project_context = load_context_files(self.config.get("context_files", {}), self.workspace)
        memory_context = self.memory.recall(user_message)
        history = self.compressor.prepare_context(self.session_id)

        system_parts = [system_prompt]
        if self.config.get("todo", {}).get("enabled", True):
            system_parts.append(self._planning_guidance())
        if project_context:
            system_parts.append(project_context)
        if memory_context:
            system_parts.append(memory_context)
        todo_note = self.todo_store.review_note(self.session_id)
        if todo_note:
            system_parts.append(todo_note)

        messages: list[dict[str, Any]] = [{"role": "system", "content": "\n\n".join(system_parts)}]
        messages.extend(history)
        user_msg = {"role": "user", "content": user_message}
        messages.append(user_msg)
        new_messages: list[dict[str, Any]] = [user_msg]
        tool_outputs: list[dict[str, Any]] = []
        tool_calls_seen: list[dict[str, Any]] = []
        usage_total: dict[str, int] = {}
        final_response = ""

        for index in range(self.max_iterations):
            response = self.model.chat(messages, tools=self.registry.schemas(), stream_callback=stream_callback)
            usage_total = merge_usage(usage_total, getattr(response, "usage", None))
            choice = response.choices[0]
            assistant_raw = choice.message
            assistant = assistant_message_from_openai(assistant_raw)
            messages.append(assistant)
            new_messages.append(assistant)

            calls = parse_tool_calls(assistant_raw)
            if not calls:
                final_response = assistant.get("content") or ""
                break

            for call_index, call in enumerate(calls, start=1):
                tool_calls_seen.append({"id": call.id, "name": call.name, "arguments": call.arguments})
                decision = self.approval.check(call.name, call.arguments, self.sandbox)
                if decision.requires_user:
                    decision = self.approval.ask_user(decision, call.name, call.arguments)
                if not decision.allowed:
                    result = self.approval.denied_result(decision)
                else:
                    if stream_callback:
                        stream_callback(self._tool_progress_start(call.name, call.arguments, call_index, len(calls)))
                    result = self.registry.dispatch(call.name, call.arguments)
                    if stream_callback:
                        stream_callback(self._tool_progress_done(call.name, result, call_index, len(calls)))
                tool_outputs.append({"tool_name": call.name, "content": result, "preview": result[:1000]})
                tool_msg = tool_result_message(call.id, call.name, result)
                messages.append(tool_msg)
                new_messages.append(tool_msg)

            review_every = int(self.config.get("todo", {}).get("review_every_tool_calls", 5))
            if review_every > 0 and (index + 1) % review_every == 0:
                note = self.todo_store.review_note(self.session_id)
                if note:
                    messages.append({"role": "system", "content": note})
        else:
            final_response = "Reached max_iterations before producing a final answer."

        self.state.persist_turn(self.session_id, new_messages, tool_outputs, usage_total, model=self.model.model)
        if not any(call["name"] == "memory_add" for call in tool_calls_seen):
            self.memory.maybe_store_turn(self.session_id, user_message, final_response)
        self.compressor.maybe_update_summary(self.session_id)
        return {
            "final_response": final_response,
            "messages": messages,
            "tool_calls": tool_calls_seen,
            "usage": usage_total,
        }

    def _tool_progress_start(self, tool_name: str, args: dict[str, Any], call_index: int, total_calls: int) -> str:
        return f"[agent] {call_index}/{total_calls} 正在执行 {tool_name}: {self._summarize_tool_args(tool_name, args)}\n"

    def _planning_guidance(self) -> str:
        return (
            "Planning workflow:\n"
            "- For multi-step tasks, code changes, debugging, or validation work, call update_plan early with concise steps.\n"
            "- Keep exactly one in_progress item at a time.\n"
            "- Mark a step done before starting the next meaningful step.\n"
            "- Use todo_review periodically on longer tasks to re-check active work.\n"
            "- Before the final answer, summarize completed plan items and mention any remaining pending items."
        )

    def _tool_progress_done(self, tool_name: str, result: str, call_index: int, total_calls: int) -> str:
        return f"[agent] {call_index}/{total_calls} 已完成 {tool_name}: {self._summarize_tool_result(tool_name, result)}\n"

    def _summarize_tool_args(self, tool_name: str, args: dict[str, Any]) -> str:
        if tool_name == "web_fetch":
            return f"抓取 {args.get('url', '')}"
        if tool_name == "web_search":
            return f"搜索 {args.get('query', '')}"
        if tool_name == "weather_lookup":
            return f"查询天气 {args.get('location', '')}"
        if tool_name == "rg_search":
            return f"搜索代码 {args.get('query', '')}"
        if tool_name == "read_many_files":
            return f"读取 {len(args.get('paths', []))} 个文件"
        if tool_name == "count_files":
            return f"统计 {args.get('path', '.')}"
        if tool_name == "apply_patch":
            return "应用补丁"
        if tool_name == "shell":
            command = str(args.get("command", ""))
            return command[:120]
        return json.dumps(args, ensure_ascii=False)[:120]

    def _summarize_tool_result(self, tool_name: str, result: str) -> str:
        try:
            data = json.loads(result)
        except Exception:
            return result[:120]
        if not isinstance(data, dict):
            return str(data)[:120]
        if not data.get("success", True):
            return f"失败: {data.get('error', 'unknown')}"
        if tool_name == "web_fetch":
            return f"status={data.get('status_code')}，内容 {len(str(data.get('content', '')))} 字符"
        if tool_name == "web_search":
            return f"{len(data.get('results', []))} 条结果"
        if tool_name == "weather_lookup":
            current = data.get("current", {})
            temperature = current.get("temperature_2m")
            if temperature is not None:
                return f"{data.get('location', {}).get('name', '')} {temperature}°"
            return "天气数据已返回"
        if tool_name == "rg_search":
            return f"{len(data.get('matches', []))} 条命中"
        if tool_name == "read_many_files":
            return f"{len(data.get('files', []))} 个文件"
        if tool_name == "count_files":
            return f"{data.get('file_count')} 个文件 ({data.get('engine')})"
        if tool_name == "apply_patch":
            return f"修改 {len(data.get('changed', []))} 个文件"
        if tool_name == "shell":
            return f"exit={data.get('exit_code')}，stdout {len(str(data.get('stdout', '')))} 字符"
        return "success"
