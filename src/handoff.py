"""
Foundry Hosted Agent 作成後に、Azure 開発チームへの引き継ぎ書
`migration/handoff.md` を自動生成する。

想定読者:
  - Copilot Studio で作成 → Foundry への移行は完了したが、
    まだ機能要件が満たせない部分を Azure 開発チームに開発を依頼する
    Copilot Studio 利用者
  - その依頼を受ける Azure 開発チーム

書き出される内容:
  1. デプロイされた Hosted Agent の基本情報（ID / 名前 / Foundry Portal URL）
  2. 自動移行された要素（成功項目）
  3. 手動設定が必要な要素（Key Vault / Connection / RBAC など）
  4. 自動移行できなかった要素（Adaptive Card / 特定 Topic ロジック等）
  5. レビュー推奨項目（翻訳済みだが要確認）
  6. 推奨される次のアクション（Azure 開発チーム向け）
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.cs_loader import CSAgent, _first_nonempty

REPO_ROOT = Path(__file__).resolve().parent.parent
HANDOFF_PATH = REPO_ROOT / "migration" / "handoff.md"


@dataclass
class Section:
    auto_migrated: list[str] = field(default_factory=list)
    manual_required: list[str] = field(default_factory=list)
    not_migrated: list[str] = field(default_factory=list)
    review_needed: list[str] = field(default_factory=list)


def _repo_url() -> str:
    try:
        url = subprocess.check_output(
            ["git", "remote", "get-url", "origin"],
            cwd=REPO_ROOT,
            stderr=subprocess.DEVNULL,
        ).decode().strip()
        return url.replace(".git", "")
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""


def _foundry_portal_url(agent_name: str) -> str:
    endpoint = os.environ.get("FOUNDRY_PROJECT_ENDPOINT", "")
    if not endpoint:
        return ""
    # endpoint 例: https://<res>.services.ai.azure.com/api/projects/<proj>
    # Portal 例:  https://ai.azure.com/build/agents?wsid=...
    return f"https://ai.azure.com/  (Project: {endpoint})"


def _classify_knowledge(cs: CSAgent, sec: Section) -> None:
    for k in cs.knowledge_sources:
        kind = _first_nonempty(k, "type", "kind", "sourceType").lower()
        name = _first_nonempty(k, "name", "displayName", default="(unnamed)")

        if "sharepoint" in kind:
            sec.auto_migrated.append(f"Knowledge: SharePoint「{name}」→ `sharepoint_grounding` ツール登録")
            if not os.environ.get("SHAREPOINT_CONNECTION_ID"):
                sec.manual_required.append(
                    f"**SharePoint Connection 未作成**: 「{name}」を実際に検索可能にするには、"
                    "Foundry Portal → Connections で SharePoint 接続を作成し、"
                    "Connection ID を `.env` の `SHAREPOINT_CONNECTION_ID` に設定する必要あり。"
                )
        elif "bing" in kind or "website" in kind or "public" in kind:
            sec.auto_migrated.append(f"Knowledge: Web「{name}」→ `bing_grounding` ツール登録")
            if not os.environ.get("BING_CONNECTION_ID"):
                sec.manual_required.append(
                    f"**Bing Grounding Connection 未作成**:「{name}」用に "
                    "Foundry Portal で Bing Search 接続を作成し `BING_CONNECTION_ID` に設定。"
                )
        elif kind in ("dataverse", "azure_ai_search", "search"):
            sec.manual_required.append(
                f"**Dataverse → Azure AI Search 再インデックス**: 「{name}」は Foundry には "
                "直接読めない。Azure AI Search にインデックスを作り直し、`AZURE_AI_SEARCH_CONNECTION_ID` を設定する必要あり。"
            )
        elif kind in ("uploaded_file", "file"):
            sec.auto_migrated.append(f"Knowledge: ファイル「{name}」→ `file_search` ツール登録")
            sec.manual_required.append(
                f"**ファイル再アップロード**: 「{name}」の元ファイルは CS 側にあり、"
                "Foundry の Vector Store にアップロードし直す必要あり。"
            )
        else:
            sec.not_migrated.append(
                f"**未知の Knowledge 種別**: 「{name}」（type=`{kind}`）は自動マッピング対象外。"
            )


def _classify_actions(cs: CSAgent, sec: Section) -> None:
    for a in cs.actions:
        source_type = _first_nonempty(a, "sourceType", "type").lower()
        name = _first_nonempty(a, "name", "displayName", default="(unnamed)")
        snake = name.lower().replace("-", "_").replace(" ", "_")

        if "connector" in source_type or "openapi" in source_type:
            sec.auto_migrated.append(f"Action: Custom Connector「{name}」→ `openapi` ツール登録")
            sec.review_needed.append(
                f"**OpenAPI 認証設定**: 「{name}」の auth が `anonymous` で出力されている可能性。"
                "実際の API キー / OAuth 設定は手動で `tools[].openapi.auth` に追加が必要。"
            )
        elif "flow" in source_type or "power_automate" in source_type:
            sec.auto_migrated.append(
                f"Action: Power Automate Flow「{name}」→ `function` ツール **定義** のみ登録"
            )
            sec.manual_required.append(
                f"**Flow ロジックの Python 実装**: `src/tools/{snake}.py` の "
                f"`NotImplementedError` を Azure 開発チームが実装する必要あり。"
                f"Flow 内の各アクション（承認者ルーティング / メール送信 / DB 更新等）を Python で再実装、"
                "もしくは Logic Apps に移植して HTTP 呼び出しに置き換える。"
            )
        elif "ai_builder" in source_type:
            sec.not_migrated.append(
                f"**AI Builder モデル**: 「{name}」は Foundry に直接の対応物がない。"
                "Azure AI Foundry の独自モデル / Azure ML / OpenAI 微調整での置き換えを検討。"
            )
        else:
            sec.not_migrated.append(
                f"**未知の Action 種別**: 「{name}」（type=`{source_type}`）。Azure 開発チームによる個別対応が必要。"
            )


def _classify_topics(cs: CSAgent, sec: Section) -> None:
    if not cs.topics:
        return
    sec.auto_migrated.append(
        f"Topics: {len(cs.topics)} 件を `instructions` に集約（Generative Orchestration が分岐を担当）"
    )

    # 複雑な Topic は要レビュー
    complex_topics = []
    for t in cs.topics:
        name = _first_nonempty(t, "displayName", "name", default="(unnamed)")
        nodes = t.get("nodes") or t.get("actions") or []
        node_count = len(nodes) if isinstance(nodes, list) else 0
        has_card = "adaptiveCard" in str(t).lower() or "AdaptiveCard" in str(t)

        if node_count > 5:
            complex_topics.append(f"「{name}」(node数={node_count})")
        if has_card:
            sec.not_migrated.append(
                f"**Adaptive Card 含み Topic**:「{name}」は Adaptive Card による応答前提。"
                "Foundry はテキスト応答のため、UI 側（Teams / Web）で Card レンダリングを再実装する必要あり。"
            )

    if complex_topics:
        sec.review_needed.append(
            f"**複雑な Topic のレビュー**: {', '.join(complex_topics)} は元のロジックが "
            "instructions の自然言語だけで再現できているか確認が必要。"
            "場合により Function Tool または Sub-Agent への分離を検討。"
        )


def _classify_env_vars(cs: CSAgent, sec: Section) -> None:
    """環境変数 / シークレットの扱いを分類。"""
    # CS YAML から直接シークレットの一覧は取れないため、actions / knowledge から推定
    has_external_call = any(
        _first_nonempty(a, "sourceType", "type").lower() in ("custom_connector", "power_automate_flow")
        for a in cs.actions
    )

    if has_external_call:
        sec.manual_required.append(
            "**Key Vault セットアップ**: 外部 API 呼び出しがあるため、API キー / 接続文字列を "
            "Azure Key Vault に保存し、Foundry の Managed Identity からアクセスする設定が必要。"
            "\n   - Key Vault 作成 + シークレット登録\n"
            "   - Foundry の Managed Identity に Key Vault Secrets User ロール付与\n"
            "   - `.env` のシークレット値は **本番では使わない**（開発時のみ）"
        )

    sec.manual_required.append(
        "**Managed Identity 設定**: 本番運用では `DefaultAzureCredential` が Managed Identity を "
        "使うよう、Foundry プロジェクトに System-assigned MI を有効化し、必要なロール（Key Vault / Storage / Cognitive Services）を付与。"
    )


def _channels_and_misc(cs: CSAgent, sec: Section) -> None:
    sec.not_migrated.append(
        "**チャネル統合**: Copilot Studio の Teams / Web チャネル設定は Foundry に引き継がれない。"
        "Azure Bot Service 経由で Teams 接続を構築するか、Web ホスティング側で "
        "Foundry の Conversations / Responses API を呼ぶフロントエンドを実装する必要あり。"
    )

    if any("greeting" in _first_nonempty(t, "name", "displayName").lower() for t in cs.topics):
        sec.auto_migrated.append("Greeting / Fallback Topic は Foundry の生成オーケストレーションで自動対応（drop 戦略）")

    sec.review_needed.append(
        "**回帰テスト**: `tests/regression/test_<topic>.py` は雛形のみ。"
        "元の Copilot Studio で動作確認していたシナリオを 1 Topic につき 3-5 件追加し、"
        "意図一致率 ≥ 90% を達成しているか確認。"
    )

    sec.review_needed.append(
        "**コスト試算**: Hosted Agent は Conversations / Tool 呼び出しごとに課金。"
        "Copilot Studio のメッセージ単価と異なるため、想定利用量から月額を試算し直す。"
    )


def build_handoff(
    cs: CSAgent,
    agent_id: str,
    agent_name: str,
    model: str,
    tool_count: int,
) -> str:
    """ハンドオフ Markdown を組み立てて返す。"""
    sec = Section()

    _classify_knowledge(cs, sec)
    _classify_actions(cs, sec)
    _classify_topics(cs, sec)
    _classify_env_vars(cs, sec)
    _channels_and_misc(cs, sec)

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    repo = _repo_url()
    portal = _foundry_portal_url(agent_name)

    lines: list[str] = []
    lines.append(f"# Foundry 移行 ハンドオフ資料")
    lines.append("")
    lines.append(f"_生成日時: {timestamp}_")
    lines.append("")
    lines.append("> このドキュメントは、Copilot Studio で作成したエージェントを")
    lines.append("> Azure AI Foundry に **半自動移行した直後** に生成されたものです。")
    lines.append("> 機能追加・本番化のために Azure 開発チームに **追加で対応してほしい項目** を")
    lines.append("> 優先度付きで整理しています。")
    lines.append("")

    lines.append("## 0. クイック情報")
    lines.append("")
    lines.append("| 項目 | 値 |")
    lines.append("|---|---|")
    lines.append(f"| Agent name | `{agent_name}` |")
    lines.append(f"| Agent ID | `{agent_id}` |")
    lines.append(f"| Model | `{model}` |")
    lines.append(f"| Tools 登録数 | {tool_count} |")
    lines.append(f"| Topics 集約数 | {len(cs.topics)} |")
    lines.append(f"| Actions 元数 | {len(cs.actions)} |")
    lines.append(f"| Knowledge 元数 | {len(cs.knowledge_sources)} |")
    if repo:
        lines.append(f"| Repo | {repo} |")
    if portal:
        lines.append(f"| Foundry Portal | {portal} |")
    lines.append("| mapping.yaml | `migration/mapping.yaml` |")
    lines.append("| デプロイ履歴 | `migration/.deploy-history.jsonl` |")
    lines.append("")

    lines.append("## 1. ✅ 自動移行できた要素")
    lines.append("")
    lines.append("以下は Foundry に作成済み。動作確認は Azure チームで実施してください。")
    lines.append("")
    if sec.auto_migrated:
        for item in sec.auto_migrated:
            lines.append(f"- {item}")
    else:
        lines.append("- （該当なし）")
    lines.append("")

    lines.append("## 2. 🛠 手動設定が必要な要素（Azure 開発チームに依頼）")
    lines.append("")
    lines.append("**ここが今回の主な引き継ぎ事項です。** 以下を実施しないと本番運用できません。")
    lines.append("")
    if sec.manual_required:
        for i, item in enumerate(sec.manual_required, 1):
            lines.append(f"{i}. {item}")
            lines.append("")
    else:
        lines.append("- （該当なし）")
        lines.append("")

    lines.append("## 3. ❌ 自動移行できなかった要素")
    lines.append("")
    lines.append("Foundry に対応する仕組みがない、または抽出物から復元不可能だった項目。")
    lines.append("代替設計の検討が必要です。")
    lines.append("")
    if sec.not_migrated:
        for item in sec.not_migrated:
            lines.append(f"- {item}")
    else:
        lines.append("- （該当なし）")
    lines.append("")

    lines.append("## 4. 🔍 レビュー推奨（自動翻訳済だが要確認）")
    lines.append("")
    if sec.review_needed:
        for item in sec.review_needed:
            lines.append(f"- {item}")
    else:
        lines.append("- （該当なし）")
    lines.append("")

    lines.append("## 5. 推奨されるアクション順序")
    lines.append("")
    lines.append("Azure 開発チームへの推奨ステップ:")
    lines.append("")
    lines.append("1. **接続リソースの確立** — Key Vault / SharePoint / Bing / Azure AI Search 接続")
    lines.append("2. **Function Tool 実装** — `src/tools/*.py` の `NotImplementedError` を Power Automate Flow ロジックから書き直し")
    lines.append("3. **認証 / MI 設定** — System-assigned Managed Identity 有効化、RBAC 付与")
    lines.append("4. **チャネル統合** — Teams なら Azure Bot Service、Web ならフロントエンド実装")
    lines.append("5. **回帰テスト充実** — `tests/regression/` に元の CS シナリオを 1 Topic あたり 3-5 件追加")
    lines.append("6. **監視 / App Insights** — 失敗 Run、ツール呼び出し失敗、応答レイテンシの監視")
    lines.append("7. **コスト試算** — Conversations API + Tool 呼び出しの想定量を集計")
    lines.append("")

    lines.append("## 6. 参照ファイル")
    lines.append("")
    lines.append("- `migration/mapping.yaml` — Copilot Studio → Foundry の対応表（このファイルの元データ）")
    lines.append("- `migration/manual-tasks.md` — チェックリスト形式の手動対応リスト")
    lines.append("- `.github/copilot-instructions.md` — 本リポジトリの開発標準（コード規約 / 禁止事項）")
    lines.append("- `src/agent.py` — Hosted Agent 作成エントリ。`--dry-run` でパラメータ確認可能")
    lines.append("- `src/tool_builder.py` — CS YAML → Foundry tools 変換ロジック")
    lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("_このファイルは `python -m src.agent` のデプロイ完了時に自動生成されました。_")
    lines.append("_内容に過不足があれば編集して構いません（次回デプロイで上書きされます）。_")

    return "\n".join(lines) + "\n"


def write_handoff(
    cs: CSAgent,
    agent_id: str,
    agent_name: str,
    model: str,
    tool_count: int,
) -> Path:
    """ハンドオフ Markdown を `migration/handoff.md` に書き出してパスを返す。"""
    md = build_handoff(
        cs=cs,
        agent_id=agent_id,
        agent_name=agent_name,
        model=model,
        tool_count=tool_count,
    )
    HANDOFF_PATH.parent.mkdir(parents=True, exist_ok=True)
    HANDOFF_PATH.write_text(md, encoding="utf-8")
    return HANDOFF_PATH
