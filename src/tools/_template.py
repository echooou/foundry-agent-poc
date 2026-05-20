"""
Function Tool のテンプレート。

GitHub Copilot は mapping.yaml の actions[].foundry_tool = FunctionTool エントリごとに
本ファイルをコピーして src/tools/<snake_case_name>.py を作成すること。

ファイル命名・関数命名規約:
  - ファイル名: snake_case の action 名
  - 関数名:    snake_case の action 名
  - docstring: LLM がツール選択に使うため、目的・引数・戻り値を必ず明記
  - 型:        pydantic.BaseModel または primitive 型
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ExampleInput(BaseModel):
    """Tool の入力スキーマ。pydantic で定義することで Foundry に自動転送される。"""

    query: str = Field(..., description="ユーザーが指定した検索キーワード")
    top_k: int = Field(5, description="返す件数。1〜20")


class ExampleOutput(BaseModel):
    """Tool の出力スキーマ。"""

    results: list[str]
    total: int


def example_tool(input: ExampleInput) -> ExampleOutput:
    """
    例: 社内 FAQ を検索する。

    引数:
        input.query: 検索キーワード
        input.top_k: 返す件数

    戻り値:
        results: ヒットした FAQ タイトル一覧
        total:   ヒット総数

    エラー:
        外部 API が失敗した場合は RuntimeError を送出する。
    """
    # TODO: 実装。Copilot Studio 側の Power Automate Flow / Custom Connector の
    # ロジックをここに移植するか、Logic Apps へ HTTP 呼び出しする。
    raise NotImplementedError(
        "mapping.yaml の actions エントリに従い実装してください。"
    )
