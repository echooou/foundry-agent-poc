"""エージェント疎通のスモークテスト。

GitHub Copilot は本ファイルに加えて mapping.yaml.topics から
test_<topic>.py を topic ごとに生成すること。
"""

from __future__ import annotations

import os

import pytest

from tests.regression.conftest import ask


@pytest.mark.skipif(
    not os.environ.get("FOUNDRY_PROJECT_ENDPOINT"),
    reason="Foundry エンドポイント未設定",
)
def test_agent_responds(clients, conversation):
    _, openai = clients
    agent_name = os.environ["AGENT_NAME"]
    reply = ask(openai, conversation.id, "こんにちは", agent_name)
    assert reply, "エージェントから空の応答が返りました"
