from __future__ import annotations

import json
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx


class NvidiaConfig:
    def __init__(self) -> None:
        self.api_key: str = os.environ.get("NVIDIA_API_KEY", "").strip()
        self.base_url: str = os.environ.get("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1").rstrip("/")
        self.model: str = os.environ.get("NVIDIA_MODEL", "meta/llama-3.3-70b-instruct")
        self.temperature: float = 0.2
        self.max_tokens: int = 4096
        self.timeout_seconds: float = 90.0
        self.verified: bool = False
        self.last_latency_ms: Optional[float] = None
        self.last_tokens: Optional[Dict[str, int]] = None
        self.last_status_detail: str = "Not configured" if not self.api_key else "Configured (untested)"

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def masked_key(self) -> str:
        if not self.api_key:
            return ""
        if len(self.api_key) <= 10:
            return "•" * len(self.api_key)
        return f"{self.api_key[:6]}{'•' * 8}{self.api_key[-4:]}"


class NvidiaClient:
    """Secure NVIDIA NIM API client with latency, token tracking, and deterministic JSON extraction."""

    def __init__(self, config: Optional[NvidiaConfig] = None) -> None:
        self.config = config or NvidiaConfig()

    def update_config(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        timeout_seconds: Optional[float] = None,
    ) -> None:
        if api_key is not None and api_key.strip() and "•" not in api_key:
            self.config.api_key = api_key.strip()
            self.config.verified = False
            self.config.last_status_detail = "Configured (untested)"
        elif api_key == "":
            self.config.api_key = ""
            self.config.verified = False
            self.config.last_status_detail = "Not configured"
        if model:
            self.config.model = model.strip()
        if base_url:
            self.config.base_url = base_url.strip().rstrip("/")
        if temperature is not None:
            self.config.temperature = float(temperature)
        if max_tokens is not None:
            self.config.max_tokens = int(max_tokens)
        if timeout_seconds is not None:
            self.config.timeout_seconds = float(timeout_seconds)

    def test_connection(self) -> Dict[str, Any]:
        if not self.config.is_configured:
            self.config.verified = False
            self.config.last_status_detail = "API key missing"
            return {
                "ok": False,
                "status_code": None,
                "latency_ms": None,
                "model": self.config.model,
                "tokens": None,
                "detail": "NVIDIA_API_KEY is not set.",
            }

        t0 = time.perf_counter()
        url = f"{self.config.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": "Reply with exactly: FORGE-MIND-OK"},
                {"role": "user", "content": "Health check."},
            ],
            "temperature": 0.0,
            "max_tokens": 16,
        }
        try:
            with httpx.Client(timeout=min(self.config.timeout_seconds, 30.0)) as client:
                resp = client.post(url, headers=headers, json=payload)
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            self.config.last_latency_ms = latency_ms
            if resp.status_code == 200:
                data = resp.json()
                usage = data.get("usage") or {}
                tokens = {
                    "prompt_tokens": int(usage.get("prompt_tokens", 0)),
                    "completion_tokens": int(usage.get("completion_tokens", 0)),
                    "total_tokens": int(usage.get("total_tokens", 0)),
                }
                self.config.last_tokens = tokens
                self.config.verified = True
                self.config.last_status_detail = f"Connected ({latency_ms} ms)"
                content = (
                    data.get("choices", [{}])[0]
                    .get("message", {})
                    .get("content", "")
                    .strip()
                )
                return {
                    "ok": True,
                    "status_code": 200,
                    "latency_ms": latency_ms,
                    "model": self.config.model,
                    "tokens": tokens,
                    "response_preview": content[:120],
                    "detail": f"Connected to {self.config.model} in {latency_ms} ms",
                }
            self.config.verified = False
            err_text = resp.text[:300]
            self.config.last_status_detail = f"HTTP {resp.status_code}"
            return {
                "ok": False,
                "status_code": resp.status_code,
                "latency_ms": latency_ms,
                "model": self.config.model,
                "tokens": None,
                "detail": f"NVIDIA API error HTTP {resp.status_code}: {err_text}",
            }
        except Exception as exc:
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            self.config.verified = False
            self.config.last_latency_ms = latency_ms
            self.config.last_status_detail = f"Connection failed: {type(exc).__name__}"
            return {
                "ok": False,
                "status_code": None,
                "latency_ms": latency_ms,
                "model": self.config.model,
                "tokens": None,
                "detail": f"Connection failed: {exc}",
            }

    def chat_completion(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        if not self.config.is_configured:
            raise RuntimeError("NVIDIA API key is not configured.")

        t0 = time.perf_counter()
        url = f"{self.config.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature if temperature is not None else self.config.temperature,
            "max_tokens": max_tokens if max_tokens is not None else self.config.max_tokens,
        }
        with httpx.Client(timeout=self.config.timeout_seconds) as client:
            resp = client.post(url, headers=headers, json=payload)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        self.config.last_latency_ms = latency_ms

        if resp.status_code != 200:
            raise RuntimeError(f"NVIDIA API returned HTTP {resp.status_code}: {resp.text[:400]}")

        data = resp.json()
        usage = data.get("usage") or {}
        tokens = {
            "prompt_tokens": int(usage.get("prompt_tokens", 0)),
            "completion_tokens": int(usage.get("completion_tokens", 0)),
            "total_tokens": int(usage.get("total_tokens", 0)),
        }
        self.config.last_tokens = tokens
        self.config.verified = True
        self.config.last_status_detail = f"OK ({latency_ms} ms)"
        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        meta = {
            "model": self.config.model,
            "latency_ms": latency_ms,
            "tokens": tokens,
        }
        return content, meta

    def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> Tuple[Any, Dict[str, Any]]:
        raw, meta = self.chat_completion(system_prompt, user_prompt, temperature, max_tokens)
        cleaned = raw.strip()
        # Strip <think>...</think> blocks if reasoning model like deepseek-r1 is selected
        cleaned = re.sub(r"<think>.*?</think>", "", cleaned, flags=re.DOTALL).strip()
        fence = re.search(r"```(?:json)?\s*(.*?)```", cleaned, flags=re.DOTALL)
        if fence:
            cleaned = fence.group(1).strip()
        parsed = json.loads(cleaned)
        return parsed, meta
