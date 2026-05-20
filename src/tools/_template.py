"""
Function Tool 実装のテンプレート（Hosted Agent 用）。

Hosted Agent は Foundry が runtime をホストする。Function Tool については
- ツール「定義」は agents.create_agent(tools=[{"type":"function","function":{...}}])
  に含めて Foundry に登録する
- ツール「実装」は別途、クライアント側ハンドラとして Foundry からの
  function call を処理する

このファイルは「実装」側のテンプレート。tools の宣言（JSON Schema）は
`src/tool_builder.py` の `_action_to_tool` が mapping から自動生成する。

ファイル命名・関数命名規約:
  - ファイル名: snake_case の action 名
  - 関数名:    snake_case の action 名（function.name と一致）
  - docstring: 目的・引数・戻り値を明記（LLM のツール選択に影響）
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ExampleInput(BaseModel):
    query: str = Field(..., description="ユーザーが指定した検索キーワード")
    top_k: int = Field(5, description="返す件数。1〜20")


class ExampleOutput(BaseModel):
    results: list[str]
    total: int


def example_tool(arguments: dict[str, Any]) -> dict[str, Any]:
    """
    Foundry の Run から function call が来たときに呼ばれるハンドラ。

    引数:
        arguments: function call の arguments（JSON で展開済）

    戻り値:
        Foundry に返す出力 dict。`submit_tool_outputs` の output に渡す。
    """
    payload = ExampleInput(**arguments)
    # TODO: 実装。Copilot Studio 側の Power Automate Flow / Custom Connector の
    # ロジックをここに移植するか、Logic Apps へ HTTP 呼び出しする。
    raise NotImplementedError(
        "mapping.yaml の actions エントリに従い実装してください。"
    )
