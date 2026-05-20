"""pytest 共通フィクスチャ。

GitHub Copilot は mapping.yaml.topics から tests/regression/test_<topic>.py を生成する。
各テストは本ファイルの conversation フィクスチャを使うこと。
"""

from __future__ import annotations

import os

import pytest

pytestmark = pytest.mark.asyncio


@pytest.fixture(scope="session")
def clients():
    """Foundry へ実接続するためのクライアント。CI では skip 推奨。"""
    if not os.environ.get("FOUNDRY_PROJECT_ENDPOINT"):
        pytest.skip("FOUNDRY_PROJECT_ENDPOINT 未設定のためスキップ")

    from src.agent import get_clients

    project, openai = get_clients()
    return project, openai


@pytest.fixture
def conversation(clients):
    """テストごとに新しい conversation を作成。"""
    _, openai = clients
    conv = openai.conversations.create(items=[], metadata={"test": "regression"})
    yield conv
    # 後始末（Foundry の TTL に任せる場合は省略可）
    try:
        openai.conversations.delete(conv.id)
    except Exception:
        pass


def ask(openai_client, conversation_id: str, message: str, agent_name: str) -> str:
    """ヘルパー: エージェントに 1 ターン尋ねて応答テキストを返す。"""
    response = openai_client.responses.create(
        input=message,
        conversation=conversation_id,
        extra_body={
            "agent_reference": {
                "name": agent_name,
                "type": "agent_reference",
            }
        },
    )
    for item in response.output:
        if item.type == "message" and item.role == "assistant":
            for content in item.content:
                if content.type == "output_text":
                    return content.text
    return ""
