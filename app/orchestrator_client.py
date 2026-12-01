from __future__ import annotations

from typing import Any

import httpx


class OrchestratorError(RuntimeError):
    pass


class OrchestratorClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout_seconds: float = 600.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = httpx.Timeout(timeout_seconds, connect=45.0)
        self.transport = transport

    async def execute(self, prompt: str, worker: str) -> dict[str, Any]:
        if not self.api_key:
            raise OrchestratorError("Orchestrator API key is not configured")

        payload = {"objective": prompt, "worker": worker}
        headers = {
            "X-Orchestrator-Key": self.api_key,
            "Accept": "application/json",
        }
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
                transport=self.transport,
                follow_redirects=True,
            ) as client:
                response = await client.post(
                    f"{self.base_url}/v1/orchestrate",
                    json=payload,
                    headers=headers,
                )
        except httpx.TimeoutException as exc:
            raise OrchestratorError("Orchestrator request timed out") from exc
        except httpx.HTTPError as exc:
            raise OrchestratorError(f"Orchestrator connection failed: {exc}") from exc

        if response.status_code >= 400:
            detail = response.text.strip().replace("\n", " ")[:500]
            raise OrchestratorError(
                f"Orchestrator returned HTTP {response.status_code}: {detail}"
            )

        try:
            data = response.json()
        except ValueError:
            data = {"status": "completed", "content": response.text}

        if isinstance(data, dict):
            return data
        return {"status": "completed", "result": data}

    async def health(self) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(20.0, connect=10.0),
                transport=self.transport,
                follow_redirects=True,
            ) as client:
                response = await client.get(f"{self.base_url}/health")
            response.raise_for_status()
            data = response.json()
            if isinstance(data, dict):
                return data
            return {"status": "unknown", "response": data}
        except Exception as exc:  # health endpoint must remain diagnostic
            return {"status": "unreachable", "error": str(exc)}
