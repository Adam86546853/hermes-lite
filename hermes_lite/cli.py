from __future__ import annotations

import argparse
import os
import sys

from .config import load_config, resolve_api_key, write_default_config


def doctor() -> int:
    config_path = write_default_config()
    config = load_config(config_path)
    checks = [
        ("config", config.path.exists(), str(config.path)),
        ("env", config.env_path.exists(), str(config.env_path)),
        ("api_key", bool(resolve_api_key(config)), str(config.get("model.api_key_env"))),
        ("workspace", os.path.isdir(str(config.get("workspace.root", "."))), str(config.get("workspace.root", "."))),
    ]
    code = 0
    for name, ok, detail in checks:
        print(f"{'OK' if ok else 'WARN'} {name}: {detail}")
        if name in {"api_key", "workspace"} and not ok:
            code = 1
    return code


def repl() -> int:
    from .factory import build_runtime

    config = load_config()
    if not resolve_api_key(config):
        print(f"Missing API key env: {config.get('model.api_key_env')}", file=sys.stderr)
        return 2
    runtime = build_runtime(config)
    print(f"Hermes Lite session {runtime.session_id}")
    print("Type /help for commands.")
    try:
        while True:
            try:
                text = input("> ").strip()
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print("\nInterrupted. Type /quit to exit.")
                continue
            if not text:
                continue
            if text.startswith("/"):
                if handle_command(text, runtime) == "quit":
                    break
                continue
            streamed_chunks: list[str] = []
            model_chunks: list[str] = []

            def stream_print(chunk: str) -> None:
                streamed_chunks.append(chunk)
                if not chunk.startswith("[agent] "):
                    model_chunks.append(chunk)
                print(chunk, end="", flush=True)

            try:
                result = runtime.agent.run(text, stream_callback=stream_print)
            except Exception as exc:
                print(f"Agent error: {exc}")
                continue
            if model_chunks:
                if not model_chunks[-1].endswith("\n"):
                    print()
            elif result["final_response"]:
                print(result["final_response"])
    finally:
        runtime.state.close()
    return 0


def handle_command(text: str, runtime) -> str | None:
    parts = text.split(maxsplit=1)
    cmd = parts[0].lower()
    arg = parts[1] if len(parts) > 1 else ""
    if cmd in {"/quit", "/exit"}:
        return "quit"
    if cmd == "/help":
        print("/help /tools /todo /history /memory add <text> /search <query> /quit")
    elif cmd == "/tools":
        for tool in runtime.agent.registry.list():
            print(f"- {tool['name']}: {tool['description']}")
    elif cmd == "/todo":
        for item in runtime.agent.todo_store.list(runtime.session_id):
            print(f"#{item['id']} [{item['status']}] {item['content']}")
    elif cmd == "/history":
        for msg in runtime.state.load_recent_messages(runtime.session_id, 10):
            print(f"{msg['role']}: {(msg.get('content') or '')[:300]}")
    elif cmd == "/memory" and arg.startswith("add "):
        memory_id = runtime.state.add_memory(arg[4:], tags="cli", session_id=runtime.session_id)
        print(f"memory added: {memory_id}")
    elif cmd == "/search":
        for row in runtime.state.search_messages(arg):
            print(f"{row['role']}: {(row['content'] or '')[:300]}")
    else:
        print(f"Unknown command: {cmd}")
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hermes-lite")
    parser.add_argument("command", nargs="?", default="repl", choices=["repl", "doctor"])
    args = parser.parse_args(argv)
    if args.command == "doctor":
        return doctor()
    return repl()


if __name__ == "__main__":
    raise SystemExit(main())
