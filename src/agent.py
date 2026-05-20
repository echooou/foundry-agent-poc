"""
Foundry Hosted Agent の作成エントリポイント。

Copilot Studio の YAML（migration/input/agent/ 以下）または
正規化済み mapping.yaml を入力として、Foundry にホスト型エージェントを作成する。

Foundry の Hosted Agent は `project.agents.create_agent(...)` で生成し、
状態管理（Thread / Run またはそれ相当）は Foundry 側でホストされる。
ローカルで PromptAgentDefinition を組まないことに注意。

実行:
    python -m src.agent              # CS YAML から直接作成
    python -m src.agent --dry-run    # API は呼ばずパラメータを表示
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

from src.cs_loader import CSAgent, load_cs_agent
from src.handoff import write_handoff
from src.tool_builder import build_tools_from_cs

load_dotenv()

REPO_ROOT = Path(__file__).resolve().parent.parent
CS_INPUT_DIR = REPO_ROOT / "migration" / "input" / "agent"
INSTRUCTIONS_PATH = REPO_ROOT / "src" / "prompts" / "instructions.md"
DEPLOY_HISTORY_PATH = REPO_ROOT / "migration" / ".deploy-history.jsonl"

AGENT_NAME = os.environ.get("AGENT_NAME", "")
MODEL = os.environ.get("FOUNDRY_MODEL", "gpt-4.1")
PROJECT_ENDPOINT = os.environ.get("FOUNDRY_PROJECT_ENDPOINT", "")


HOSTED_AGENT_REGIONS = {
    "eastus2", "northcentralus", "swedencentral", "canadacentral",
    "southeastasia", "westus", "westus3", "japaneast", "australiaeast",
}


def _project_client() -> AIProjectClient:
    if not PROJECT_ENDPOINT:
        raise RuntimeError("FOUNDRY_PROJECT_ENDPOINT が未設定。.env を確認してください。")
    # allow_preview=True で Foundry-Features: HostedAgents=V1Preview ヘッダが付与される
    return AIProjectClient(
        endpoint=PROJECT_ENDPOINT,
        credential=DefaultAzureCredential(),
        allow_preview=True,
    )


def _infer_region_from_endpoint(endpoint: str) -> str | None:
    """エンドポイントのホスト名からリージョン名を推定する（ベストエフォート）。"""
    import re
    m = re.search(r"//([^.]+)\.services\.ai\.azure\.com", endpoint)
    if not m:
        return None
    host = m.group(1).lower()
    for region in HOSTED_AGENT_REGIONS:
        if region in host:
            return region
    return None


def _preflight_checks() -> None:
    """
    deploy() 実行前のガード。Hosted Agent 環境が整っていなければ早期に停止する。
    .github/copilot-instructions.md の Section 0.4 と対応。
    """
    errors: list[str] = []

    if not PROJECT_ENDPOINT:
        errors.append("FOUNDRY_PROJECT_ENDPOINT が未設定 (.env を確認)")
    if not AGENT_NAME:
        errors.append("AGENT_NAME が未設定 (.env を確認)")

    if PROJECT_ENDPOINT:
        region = _infer_region_from_endpoint(PROJECT_ENDPOINT)
        if region is None:
            print(
                "WARNING: エンドポイントからリージョンを判定できません。"
                "Hosted Agent 対応リージョンか確認してください。",
                file=sys.stderr,
            )
        elif region not in HOSTED_AGENT_REGIONS:
            errors.append(
                f"プロジェクトのリージョン '{region}' は Hosted Agent 非対応。"
                f"対応リージョン: {sorted(HOSTED_AGENT_REGIONS)}"
            )

    if errors:
        msg = "Preflight checks failed:\n  - " + "\n  - ".join(errors)
        raise RuntimeError(msg)


def get_clients() -> tuple[AIProjectClient, object]:
    """
    project: agents.* / models.* 等の Foundry 操作用
    openai:  conversations / responses 用（Hosted Agent 呼び出し）
    """
    project = _project_client()
    openai = project.get_openai_client()
    return project, openai


def resolve_instructions(cs: CSAgent) -> str:
    """
    `src/prompts/instructions.md` があればそちらを優先、
    なければ CS YAML から組み立てた main_instructions を使う。
    """
    if INSTRUCTIONS_PATH.exists():
        text = INSTRUCTIONS_PATH.read_text(encoding="utf-8").strip()
        if text:
            return text
    return cs.main_instructions


def build_agent_params(cs: CSAgent | None = None) -> dict[str, Any]:
    """Foundry `agents.create_agent` に渡す kwargs を組み立てる。"""
    if cs is None:
        cs = load_cs_agent(CS_INPUT_DIR)

    agent_name = AGENT_NAME or cs.name
    model = MODEL or cs.model

    tools, tool_resources = build_tools_from_cs(cs)

    params: dict[str, Any] = {
        "model": model,
        "name": agent_name,
        "description": cs.description or None,
        "instructions": resolve_instructions(cs),
        "tools": tools,
    }
    if tool_resources:
        params["tool_resources"] = tool_resources
    return params


def _strip_internal_keys(params: dict[str, Any]) -> dict[str, Any]:
    """`_cs_*` で始まる補助キーを再帰的に取り除く（Foundry に送信する前のクリーンアップ）。"""

    def clean(obj: Any) -> Any:
        if isinstance(obj, dict):
            return {k: clean(v) for k, v in obj.items() if not k.startswith("_cs_")}
        if isinstance(obj, list):
            return [clean(v) for v in obj]
        return obj

    return clean(params)


def _git_sha() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, stderr=subprocess.DEVNULL
        ).decode().strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def _instructions_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _record_deploy(agent_id: str, params: dict[str, Any]) -> None:
    DEPLOY_HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "agent_name": params.get("name"),
        "agent_id": agent_id,
        "model": params.get("model"),
        "git_sha": _git_sha(),
        "instructions_sha256": _instructions_sha256(params.get("instructions", "")),
        "tool_count": len(params.get("tools") or []),
    }
    with DEPLOY_HISTORY_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def deploy(dry_run: bool = False) -> None:
    """CS YAML を読み、Foundry に Hosted Agent を作成する。"""
    cs = load_cs_agent(CS_INPUT_DIR)
    params = build_agent_params(cs)

    if dry_run:
        preview = {**params, "instructions": params["instructions"][:400] + "..."}
        print(json.dumps(preview, ensure_ascii=False, indent=2, default=str))
        print(f"\n(dry-run) tools={len(params.get('tools') or [])} "
              f"topics={len(cs.topics)} actions={len(cs.actions)}")
        return

    if not params.get("name"):
        raise RuntimeError("AGENT_NAME が未設定で CS YAML にも名前がありません。")

    # 環境が整っているか確認（リージョン / 必須変数 / 認証など）
    _preflight_checks()

    project, _ = get_clients()
    # _cs_* で始まる補助キーは Foundry に渡さない
    clean_params = _strip_internal_keys(params)
    try:
        agent = project.agents.create_agent(**clean_params)
    except Exception as exc:
        print(f"ERROR: create_agent failed: {exc}", file=sys.stderr)
        raise

    _record_deploy(agent_id=str(agent.id), params=params)
    print(f"Deployed Hosted Agent: id={agent.id} name={params['name']}")
    print(f"History recorded: {DEPLOY_HISTORY_PATH.relative_to(REPO_ROOT)}")

    handoff_path = write_handoff(
        cs=cs,
        agent_id=str(agent.id),
        agent_name=params["name"],
        model=params["model"],
        tool_count=len(params.get("tools") or []),
    )
    print(f"Handoff doc generated: {handoff_path.relative_to(REPO_ROOT)}")
    print("→ Azure 開発チームに共有してください。")


def main() -> None:
    parser = argparse.ArgumentParser(description="Create Foundry Hosted Agent from CS YAML")
    parser.add_argument("--dry-run", action="store_true", help="API を呼ばずパラメータのみ表示")
    args = parser.parse_args()
    deploy(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
