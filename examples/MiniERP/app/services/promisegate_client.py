"""Bounded server-side client for the existing PromiseGate ticket API."""
from __future__ import annotations

import httpx

from ..config import PROMISEGATE_BASE_URL, PROMISEGATE_PROJECT_ID, PROMISEGATE_SUPPORT_TOKEN, promisegate_tenant_map
from ..policies import MiniERPError


class PromiseGateClient:
    def __init__(self, *, base_url: str = PROMISEGATE_BASE_URL, token: str | None = PROMISEGATE_SUPPORT_TOKEN, transport=None):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.transport = transport

    def _request(self, method: str, path: str, **kwargs):
        if not self.token:
            raise MiniERPError("PromiseGate support integration is not configured")
        headers = {"Authorization": f"Bearer {self.token}", "X-Correlation-ID": kwargs.pop("correlation_id", "minierp-support")}
        try:
            with httpx.Client(base_url=self.base_url, timeout=5.0, transport=self.transport) as client:
                response = client.request(method, path, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise MiniERPError("PromiseGate support service is unavailable") from exc
        if response.status_code >= 500:
            raise MiniERPError("PromiseGate support service is unavailable")
        if response.status_code >= 400:
            try:
                payload = response.json()
                detail = payload.get("detail") or payload.get("message")
                if isinstance(detail, dict):
                    detail = detail.get("message") or detail.get("code")
                if not detail and isinstance(payload.get("error"), dict):
                    detail = payload["error"].get("message") or payload["error"].get("code")
            except ValueError:
                detail = None
            suffix = f": {detail}" if detail else ""
            raise MiniERPError(f"PromiseGate support request rejected ({response.status_code}){suffix}")
        return response.json()

    def tenant_id(self, tenant_code: str) -> str:
        mapped = promisegate_tenant_map().get(tenant_code)
        if not mapped:
            raise MiniERPError("MiniERP tenant is not mapped to PromiseGate")
        return mapped

    def create_ticket(self, tenant_code: str, payload: dict, *, correlation_id: str) -> dict:
        body = {**payload, "tenant_id": self.tenant_id(tenant_code)}
        if PROMISEGATE_PROJECT_ID:
            body["project_id"] = PROMISEGATE_PROJECT_ID
        return self._request("POST", "/api/v1/tickets", json=body, correlation_id=correlation_id).get("data", {})

    def list_tickets(self, tenant_code: str, *, correlation_id: str) -> dict:
        result = self._request("GET", "/api/v1/tickets", correlation_id=correlation_id)
        expected = self.tenant_id(tenant_code)
        rows = [row for row in result.get("data", []) if str(row.get("tenant_id")) == expected]
        return {"data": rows, "pagination": result.get("pagination", {})}

    def get_ticket(self, tenant_code: str, ticket_id: str, *, correlation_id: str) -> dict:
        item = self._request("GET", f"/api/v1/tickets/{ticket_id}", correlation_id=correlation_id).get("data", {})
        if str(item.get("tenant_id")) != self.tenant_id(tenant_code):
            raise MiniERPError("Ticket not found")
        return item

    def add_message(self, tenant_code: str, ticket_id: str, message: str, *, correlation_id: str) -> dict:
        item = self.get_ticket(tenant_code, ticket_id, correlation_id=correlation_id)
        if not item:
            raise MiniERPError("Ticket not found")
        return self._request("POST", f"/api/v1/tickets/{ticket_id}/messages", json={"message": message}, correlation_id=correlation_id).get("data", {})
