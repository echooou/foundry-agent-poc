"""
Foundry Agent 定義のエントリポイント。

GitHub Copilot は migration/mapping.yaml を読み、本ファイルの TOOLS 配列と
build_definition() の中身を埋めること。
"""

from __future__ import annotations

import os
from pathlib import Path

from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import (
    CodeInterpreterTool,
    PromptAgentDefinition,
)
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()

REPO_ROOT = Path(__file__).resolve().parent.parent
INSTRUCTIONS_PATH = REPO_ROOT / "src" / "prompts" / "instructions.md"

AGENT_NAME = os.environ.get("AGENT_NAME", "unnamed-agent")
MODEL = os.environ.get("FOUNDRY_MODEL", "gpt-4.1")
PROJECT_ENDPOINT = os.environ["FOUNDRY_PROJECT_ENDPOINT"]


def load_instructions() -> str:
    if not INSTRUCTIONS_PATH.exists():
        raise FileNotFoundError(
            f"{INSTRUCTIONS_PATH} が見つかりません。"
            f"先に migration/mapping.yaml から生成してください。"
        )
    return INSTRUCTIONS_PATH.read_text(encoding="utf-8")


def build_tools() -> list:
    """
    GitHub Copilot はここを mapping.yaml.actions と knowledge_sources から組み立てる。

    例:
        from src.tools.request_leave import request_leave_tool
        return [
            request_leave_tool(),
            SharePointTool(connection_id=os.environ["SHAREPOINT_CONNECTION_ID"]),
        ]
    """
    return [
        CodeInterpreterTool(),  # 初期値。mapping.yaml に従い置換すること
    ]


def build_definition() -> PromptAgentDefinition:
    return PromptAgentDefinition(
        model=MODEL,
        instructions=load_instructions(),
        tools=build_tools(),
    )


def get_clients() -> tuple[AIProjectClient, object]:
    """
    project: agents.create_version 等のエージェント定義操作用
    openai:  conversations / responses 用
    """
    project = AIProjectClient(
        endpoint=PROJECT_ENDPOINT,
        credential=DefaultAzureCredential(),
    )
    openai = project.get_openai_client()
    return project, openai


def deploy() -> None:
    """エージェントの新バージョンを作成して Foundry に登録する。"""
    project, _ = get_clients()
    agent = project.agents.create_version(
        agent_name=AGENT_NAME,
        definition=build_definition(),
    )
    print(f"Deployed: {agent.id} (version {agent.version})")


if __name__ == "__main__":
    deploy()
