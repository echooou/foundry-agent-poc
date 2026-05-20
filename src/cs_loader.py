"""
Copilot Studio が `pac copilot extract-template` で出力した YAML 群を読み、
Foundry Hosted Agent 作成に必要なパラメータ（instructions / tools / metadata）に
正規化するローダー。

抽出物の構造（pac の実装により多少ブレるので、ファイル存在チェックは defensive に）:

    migration/input/agent/
      bot.yaml                 ← agent メタ情報（名前 / 説明 / モデル / メインプロンプト）
      topics/*.yaml            ← Topic 定義
      actions/*.yaml           ← Action（Power Automate Flow / Custom Connector 参照）
      knowledge/*.yaml         ← Knowledge ソース
      entities/*.yaml          ← Entity
      settings.yaml            ← オーケストレーション設定
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class CSAgent:
    """Copilot Studio から読み取った正規化済みエージェント定義。"""

    name: str
    display_name: str
    description: str
    model: str
    main_instructions: str
    topics: list[dict[str, Any]] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)
    knowledge_sources: list[dict[str, Any]] = field(default_factory=list)
    entities: list[dict[str, Any]] = field(default_factory=list)
    orchestration_mode: str = "generative"
    raw_files: list[Path] = field(default_factory=list)


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data if isinstance(data, dict) else {}


def _load_all_yaml(directory: Path) -> list[dict[str, Any]]:
    if not directory.exists():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(directory.rglob("*.yaml")):
        data = _load_yaml(p)
        if data:
            data["_source_file"] = str(p)
            out.append(data)
    return out


def _first_nonempty(d: dict[str, Any], *keys: str, default: str = "") -> str:
    for k in keys:
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return default


def _build_instructions(bot: dict[str, Any], topics: list[dict[str, Any]]) -> str:
    """
    Foundry の instructions は単一の文字列。
    CS の main prompt に topic ごとの方針を追記してまとめる。
    Topic 個別ロジックは別途 Function Tool として export されるため、
    ここではあくまで「分岐方針」を伝える。
    """
    parts: list[str] = []

    main = _first_nonempty(bot, "instructions", "mainInstructions", "systemPrompt")
    if main:
        parts.append(main)

    if topics:
        parts.append("\n## 対応可能なトピック")
        for t in topics:
            name = _first_nonempty(t, "displayName", "name", default="(unnamed)")
            desc = _first_nonempty(t, "description")
            triggers = t.get("triggers") or t.get("triggerPhrases") or []
            line = f"- **{name}**"
            if desc:
                line += f": {desc}"
            if triggers:
                trig_str = ", ".join(str(x) for x in triggers[:5])
                line += f"  (例: {trig_str})"
            parts.append(line)

    return "\n".join(parts).strip()


def load_cs_agent(input_dir: Path) -> CSAgent:
    """`migration/input/agent/` を読み、正規化された CSAgent を返す。"""
    if not input_dir.exists():
        raise FileNotFoundError(
            f"{input_dir} が存在しません。先に `pac copilot extract-template` を実行してください。"
        )

    bot = _load_yaml(input_dir / "bot.yaml")
    if not bot:
        bot = _load_yaml(input_dir / "agent.yaml")
    settings = _load_yaml(input_dir / "settings.yaml")

    topics = _load_all_yaml(input_dir / "topics")
    actions = _load_all_yaml(input_dir / "actions")
    knowledge = _load_all_yaml(input_dir / "knowledge")
    entities = _load_all_yaml(input_dir / "entities")

    raw_files = [Path(t["_source_file"]) for t in (topics + actions + knowledge + entities)]

    return CSAgent(
        name=_first_nonempty(bot, "name", "schemaName", default="unnamed-agent"),
        display_name=_first_nonempty(bot, "displayName", "name", default="Unnamed Agent"),
        description=_first_nonempty(bot, "description"),
        model=_first_nonempty(bot, "model", "modelName", default="gpt-4.1"),
        main_instructions=_build_instructions(bot, topics),
        topics=topics,
        actions=actions,
        knowledge_sources=knowledge,
        entities=entities,
        orchestration_mode=_first_nonempty(
            settings, "orchestration", "orchestrationMode", default="generative"
        ),
        raw_files=raw_files,
    )
