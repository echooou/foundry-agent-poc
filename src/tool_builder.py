"""
Copilot Studio の actions / knowledge を Foundry Hosted Agent の tools に変換。

Foundry の `create_agent` は `tools` パラメータに次のような dict のリストを受け取る:

    [
      {"type": "code_interpreter"},
      {"type": "file_search"},
      {"type": "azure_ai_search", "azure_ai_search": {...}},
      {"type": "sharepoint_grounding", "sharepoint_grounding": {...}},
      {"type": "bing_grounding", "bing_grounding": {...}},
      {"type": "openapi", "openapi": {"name": "...", "spec": {...}, "auth": {...}}},
      {"type": "function", "function": {"name": "...", "parameters": {...}}},
    ]

SDK のバージョン差異を吸収するため、ここでは dict ベースで組み立てる。
SDK 側にヘルパー（`SharepointTool` 等）がある場合は、`create_agent` 直前で
変換しても良い。
"""

from __future__ import annotations

import os
from typing import Any

from src.cs_loader import CSAgent, _first_nonempty


def _knowledge_to_tool(k: dict[str, Any]) -> dict[str, Any] | None:
    """CS の knowledge ソース 1 件を Foundry のツール定義に変換。"""
    kind = _first_nonempty(k, "type", "kind", "sourceType").lower()
    name = _first_nonempty(k, "name", "displayName")

    if "sharepoint" in kind:
        conn = os.environ.get("SHAREPOINT_CONNECTION_ID", "")
        return {
            "type": "sharepoint_grounding",
            "sharepoint_grounding": {
                "connections": [{"connection_id": conn}] if conn else [],
                # site_url 等は接続側で管理するので、ここではメタ情報のみ
                "_cs_name": name,
            },
        }

    if kind in ("public_website", "website", "bing"):
        conn = os.environ.get("BING_CONNECTION_ID", "")
        return {
            "type": "bing_grounding",
            "bing_grounding": {
                "connections": [{"connection_id": conn}] if conn else [],
                "_cs_name": name,
            },
        }

    if kind in ("dataverse", "azure_ai_search", "search"):
        conn = os.environ.get("AZURE_AI_SEARCH_CONNECTION_ID", "")
        return {
            "type": "azure_ai_search",
            "azure_ai_search": {
                "connection_id": conn,
                "_cs_name": name,
            },
        }

    if kind in ("uploaded_file", "file"):
        return {"type": "file_search"}

    return None


def _action_to_tool(a: dict[str, Any]) -> dict[str, Any] | None:
    """
    CS の action 1 件を Foundry のツール定義に変換。

    - Custom Connector → OpenAPI Tool（swagger をそのまま渡す）
    - Power Automate Flow → Function Tool スタブ（実装は src/tools/<name>.py に手書き）
    """
    source_type = _first_nonempty(a, "sourceType", "type").lower()
    name = _first_nonempty(a, "name", "displayName", default="unnamed_action")

    if "connector" in source_type or "openapi" in source_type:
        return {
            "type": "openapi",
            "openapi": {
                "name": name,
                "description": _first_nonempty(a, "description"),
                "_cs_swagger_ref": _first_nonempty(a, "connectorId", "id"),
                # 実際の spec / auth は mapping.yaml 経由で manual に流し込む
                "spec": a.get("openApiSpec") or {},
                "auth": a.get("auth") or {"type": "anonymous"},
            },
        }

    # Power Automate Flow など、ロジックを Python に書き換える系
    snake = name.lower().replace("-", "_").replace(" ", "_")
    return {
        "type": "function",
        "function": {
            "name": snake,
            "description": _first_nonempty(a, "description") or f"Migrated from CS action: {name}",
            "parameters": a.get("inputSchema")
            or {"type": "object", "properties": {}, "required": []},
            "_cs_action_name": name,
        },
    }


def build_tools_from_cs(cs: CSAgent) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """
    CS の knowledge_sources と actions から Foundry の tools 配列を構築。
    `tool_resources`（接続バインディング等）も必要なら返す。
    """
    tools: list[dict[str, Any]] = []

    for k in cs.knowledge_sources:
        t = _knowledge_to_tool(k)
        if t is not None:
            tools.append(t)

    for a in cs.actions:
        t = _action_to_tool(a)
        if t is not None:
            tools.append(t)

    # 重複除去（同じ type で同名のものはまとめる）
    seen: set[tuple[str, str]] = set()
    dedup: list[dict[str, Any]] = []
    for t in tools:
        key = (
            t.get("type", ""),
            t.get(t.get("type", ""), {}).get("name", "")
            if isinstance(t.get(t.get("type", ""), {}), dict)
            else "",
        )
        if key in seen:
            continue
        seen.add(key)
        dedup.append(t)

    return dedup, None
