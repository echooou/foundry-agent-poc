"""
Dataverse FunctionTool - Azure AI Foundry Agent Service 用
cr19f_hcma_tests テーブル（HCMA_test）への見積検索クエリ
"""
from __future__ import annotations

import json
import os

import msal
import requests


def get_dataverse_token() -> str:
    """Dataverse アクセストークンを取得する"""
    tenant_id = os.environ["DATAVERSE_TENANT_ID"]
    client_id = os.environ["DATAVERSE_CLIENT_ID"]
    client_secret = os.environ["DATAVERSE_CLIENT_SECRET"]
    dataverse_url = os.environ["DATAVERSE_URL"]

    authority = f"https://login.microsoftonline.com/{tenant_id}"
    scope = [f"{dataverse_url}/.default"]

    app = msal.ConfidentialClientApplication(
        client_id, authority=authority, client_credential=client_secret
    )
    result = app.acquire_token_for_client(scopes=scope)
    if "access_token" not in result:
        raise RuntimeError(f"Token取得失敗: {result.get('error_description', 'Unknown error')}")
    return result["access_token"]


def query_dataverse(
    table_name: str,
    filter_expression: str = "",
    select_fields: str = "",
    top: int = 200,
    order_by: str = "",
) -> str:
    """
    Dataverse テーブルをクエリする。

    Args:
        table_name: テーブル論理名（複数形）。例: cr19f_hcma_tests
        filter_expression: OData $filter 式。例: contains(cr19f_column03,'CustomerName')
        select_fields: カンマ区切りの取得フィールド
        top: 取得件数上限（デフォルト200）
        order_by: ソート条件。例: cr19f_column03 asc

    Returns:
        JSON形式のクエリ結果
    """
    dataverse_url = os.environ["DATAVERSE_URL"]
    token = get_dataverse_token()

    url = f"{dataverse_url}/api/data/v9.2/{table_name}"
    params: dict[str, str] = {}
    if filter_expression:
        params["$filter"] = filter_expression
    if select_fields:
        params["$select"] = select_fields
    if top:
        params["$top"] = str(top)
    if order_by:
        params["$orderby"] = order_by

    headers = {
        "Authorization": f"Bearer {token}",
        "OData-MaxVersion": "4.0",
        "OData-Version": "4.0",
        "Accept": "application/json",
        "Prefer": "odata.include-annotations=*",
    }

    response = requests.get(url, headers=headers, params=params)
    response.raise_for_status()
    data = response.json()
    return json.dumps(data.get("value", []), ensure_ascii=False, indent=2)


# Foundry FunctionTool 定義
DATAVERSE_FUNCTION_DEFINITIONS = [
    {
        "name": "query_dataverse",
        "description": (
            "Dataverse テーブルに対して OData クエリを実行し、レコードを取得する。"
            "主に cr19f_hcma_tests テーブルで Potential Customer（cr19f_column03）を検索し、見積データを取得する。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "table_name": {
                    "type": "string",
                    "description": "Dataverse テーブルの論理名（複数形）。例: cr19f_hcma_tests",
                },
                "filter_expression": {
                    "type": "string",
                    "description": "OData $filter 式。例: contains(cr19f_column03,'CustomerName')",
                },
                "select_fields": {
                    "type": "string",
                    "description": "取得するフィールドのカンマ区切りリスト。例: cr19f_column03,cr19f_column04,cr19f_column06,cr19f_column07,cr19f_column08,cr19f_column09,cr19f_column14",
                },
                "top": {
                    "type": "integer",
                    "description": "取得するレコードの最大件数。デフォルト200件。",
                },
                "order_by": {
                    "type": "string",
                    "description": "ソート条件。例: cr19f_column03 asc",
                },
            },
            "required": ["table_name"],
        },
    }
]
