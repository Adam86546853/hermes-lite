from __future__ import annotations

import asyncio
import json
import os
import threading
from typing import Any
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import httpx

from .base import MessageEvent, MessageHandler


class FeishuAdapter:
    """Minimal Feishu webhook adapter for text messages."""

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        self.app_id = os.getenv(str(config.get("app_id_env", "FEISHU_APP_ID")), "")
        self.app_secret = os.getenv(str(config.get("app_secret_env", "FEISHU_APP_SECRET")), "")
        self.verification_token = os.getenv(str(config.get("verification_token_env", "FEISHU_VERIFICATION_TOKEN")), "")
        self.allowed_users = set(config.get("allowed_users", []))
        self.allowed_chats = set(config.get("allowed_chats", []))
        self.webhook_host = str(config.get("webhook_host", "0.0.0.0"))
        self.webhook_port = int(config.get("webhook_port", 8088))
        self.webhook_path = str(config.get("webhook_path", "/feishu/webhook"))
        self._running = False
        self._handler: MessageHandler | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._server: ThreadingHTTPServer | None = None
        self._tenant_token = ""

    async def start(self, on_message: MessageHandler) -> None:
        if not self.app_id or not self.app_secret:
            raise RuntimeError("FEISHU_APP_ID/FEISHU_APP_SECRET are required")
        self._handler = on_message
        self._loop = asyncio.get_running_loop()
        self._running = True
        self._server = self._build_server()
        thread = threading.Thread(target=self._server.serve_forever, name="hermes-lite-feishu-webhook", daemon=True)
        thread.start()
        print(f"Feishu webhook listening on http://{self.webhook_host}:{self.webhook_port}{self.webhook_path}")
        while self._running:
            await asyncio.sleep(1)

    async def stop(self) -> None:
        self._running = False
        if self._server:
            self._server.shutdown()

    async def send(self, channel_id: str, text: str, thread_id: str | None = None) -> None:
        token = await asyncio.to_thread(self._get_tenant_access_token)
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"}
        chunks = [text[i : i + 3500] for i in range(0, len(text), 3500)] or [""]
        with httpx.Client(timeout=20) as client:
            for chunk in chunks:
                body = {
                    "receive_id": channel_id,
                    "msg_type": "text",
                    "content": json.dumps({"text": chunk}, ensure_ascii=False),
                }
                response = client.post(
                    "https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=chat_id",
                    headers=headers,
                    json=body,
                )
                response.raise_for_status()

    async def _handle_text_message(self, chat_id: str, user_id: str, text: str, thread_id: str | None = None) -> None:
        if self.allowed_users and user_id not in self.allowed_users:
            return
        if self.allowed_chats and chat_id not in self.allowed_chats:
            return
        if self._handler:
            await self._handler(MessageEvent("feishu", chat_id, user_id, text, thread_id))

    def _build_server(self) -> ThreadingHTTPServer:
        adapter = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                if urlparse(self.path).path != adapter.webhook_path:
                    self._send_json({"error": "not found"}, 404)
                    return
                length = int(self.headers.get("content-length", "0"))
                raw = self.rfile.read(length)
                try:
                    payload = json.loads(raw.decode("utf-8"))
                    response = adapter._handle_webhook_payload(payload)
                    self._send_json(response)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 400)

            def log_message(self, format: str, *args: Any) -> None:
                return

            def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("content-type", "application/json; charset=utf-8")
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        return ThreadingHTTPServer((self.webhook_host, self.webhook_port), Handler)

    def _handle_webhook_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        if payload.get("type") == "url_verification":
            if self.verification_token and payload.get("token") != self.verification_token:
                raise PermissionError("invalid verification token")
            return {"challenge": payload.get("challenge", "")}

        header = payload.get("header", {}) if isinstance(payload.get("header"), dict) else {}
        event = payload.get("event", {}) if isinstance(payload.get("event"), dict) else {}
        if self.verification_token and header.get("token") and header.get("token") != self.verification_token:
            raise PermissionError("invalid event token")
        if header.get("event_type") != "im.message.receive_v1":
            return {"code": 0, "msg": "ignored"}

        sender = event.get("sender", {}).get("sender_id", {})
        user_id = sender.get("union_id") or sender.get("user_id") or sender.get("open_id") or ""
        message = event.get("message", {})
        chat_id = message.get("chat_id", "")
        thread_id = message.get("thread_id") or message.get("root_id") or message.get("message_id")
        text = self._extract_text(message)
        if text and self._loop:
            asyncio.run_coroutine_threadsafe(self._handle_text_message(chat_id, user_id, text, thread_id), self._loop)
        return {"code": 0, "msg": "ok"}

    def _extract_text(self, message: dict[str, Any]) -> str:
        raw = message.get("content") or "{}"
        try:
            content = json.loads(raw) if isinstance(raw, str) else raw
        except json.JSONDecodeError:
            return str(raw)
        if isinstance(content, dict):
            return str(content.get("text") or content.get("title") or "").strip()
        return str(content).strip()

    def _get_tenant_access_token(self) -> str:
        if self._tenant_token:
            return self._tenant_token
        response = httpx.post(
            "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
            json={"app_id": self.app_id, "app_secret": self.app_secret},
            timeout=20,
        )
        response.raise_for_status()
        data = response.json()
        token = data.get("tenant_access_token")
        if not token:
            raise RuntimeError(f"Failed to fetch tenant_access_token: {data}")
        self._tenant_token = str(token)
        return self._tenant_token
