from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

ProviderKind = Literal[
    "zoho_books",
    "google_workspace",
    "slack",
    "razorpay",
    "tally_prime",
    "voip",
    "github",
    "xero",
]

# Read-only allowlists enforced by the FastAPI MCP host in MVP.
DEFAULT_READONLY_ALLOWLISTS: dict[ProviderKind, frozenset[str]] = {
    "zoho_books": frozenset({"list_invoices", "list_expenses", "get_bank_transactions", "get_ar_aging"}),
    "google_workspace": frozenset({"gmail_search", "drive_search", "sheets_read_range"}),
    "slack": frozenset({"search_messages", "read_thread"}),
    "razorpay": frozenset({"fetch_payment", "list_payments", "list_settlements"}),
    "tally_prime": frozenset({"export_ledgers", "export_vouchers", "export_outstanding"}),
    "voip": frozenset({"draft_collection_call", "get_call_p2p_result", "get_morning_brief_audio"}),
    "github": frozenset({"list_pull_requests", "list_workflow_runs"}),
    "xero": frozenset({"list_invoices", "list_bank_transactions", "list_contacts"}),
}

BLOCKED_WRITE_TOOLS: frozenset[str] = frozenset({
    "create_payout",
    "initiate_transfer",
    "capture_payment",
    "delete_file",
    "send_email",
    "post_message",
    "approve_bill_payment",
    "place_outbound_call",
    "send_whatsapp_message",
})


class AccountingProvider(Protocol):
    def fetch_invoices(self, tenant_id: str) -> list[dict[str, object]]: ...


class BankingOrPaymentProvider(Protocol):
    def fetch_settlements(self, tenant_id: str) -> list[dict[str, object]]: ...


class EmailProvider(Protocol):
    def search_payment_promises(self, tenant_id: str, query: str) -> list[dict[str, object]]: ...


class DocumentProvider(Protocol):
    def search_documents(self, tenant_id: str, query: str) -> list[dict[str, object]]: ...


class TeamChatProvider(Protocol):
    def search_threads(self, tenant_id: str, channel: str, query: str) -> list[dict[str, object]]: ...


@dataclass(frozen=True)
class MCPServerConfig:
    server_id: str
    tenant_id: str
    provider: ProviderKind
    transport: Literal["streamable_http", "stdio", "mock"]
    endpoint_or_cmd: str
    oauth_token_ref: str | None = None
    allowed_tools: frozenset[str] = field(default_factory=frozenset)
    read_only: bool = True
    enabled: bool = True


def sanitize_untrusted_text(source: str, text: str) -> dict[str, str]:
    """Tag external Slack/email/document snippets as untrusted data for prompt-injection defense."""
    cleaned = text.replace("\x00", "").strip()[:2000]
    return {
        "trust_level": "untrusted_external",
        "source": source,
        "content": cleaned,
    }


class MCPHostRegistry:
    """FastAPI-owned multi-client MCP registry enforcing tenant isolation & allowlists."""

    def __init__(self) -> None:
        self._servers: dict[tuple[str, str], MCPServerConfig] = {}

    def register_server(self, config: MCPServerConfig) -> MCPServerConfig:
        allowlist = config.allowed_tools or DEFAULT_READONLY_ALLOWLISTS[config.provider]
        if config.read_only and (allowlist & BLOCKED_WRITE_TOOLS):
            raise ValueError(f"Write/payout tools blocked in read-only MVP: {allowlist & BLOCKED_WRITE_TOOLS}")
        normalized = MCPServerConfig(
            server_id=config.server_id,
            tenant_id=config.tenant_id,
            provider=config.provider,
            transport=config.transport,
            endpoint_or_cmd=config.endpoint_or_cmd,
            oauth_token_ref=config.oauth_token_ref,
            allowed_tools=allowlist,
            read_only=config.read_only,
            enabled=config.enabled,
        )
        self._servers[(config.tenant_id, config.server_id)] = normalized
        return normalized

    def list_servers(self, tenant_id: str) -> list[MCPServerConfig]:
        return [cfg for (tid, _), cfg in self._servers.items() if tid == tenant_id]

    def authorize_tool_call(self, tenant_id: str, server_id: str, tool_name: str) -> MCPServerConfig:
        cfg = self._servers.get((tenant_id, server_id))
        if cfg is None or not cfg.enabled:
            raise PermissionError(f"MCP server {server_id} not registered/enabled for tenant {tenant_id}")
        if tool_name in BLOCKED_WRITE_TOOLS:
            raise PermissionError(f"Tool {tool_name} is blocked by MVP safety policy")
        if tool_name not in cfg.allowed_tools:
            raise PermissionError(f"Tool {tool_name} not in allowlist for {server_id}")
        return cfg
