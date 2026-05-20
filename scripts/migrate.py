"""
Copilot Studio エージェント編集 URL を入力に、pac CLI 経由でエージェント定義を抽出する
フォールバック CLI。

GitHub Copilot Agent mode が使えない環境、あるいは CI などからの自動実行用。
通常は .github/copilot-instructions.md のルールに沿って Copilot Chat 経由で実行する。

Usage:
    python scripts/migrate.py <copilot-studio-edit-url> [--force]
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = REPO_ROOT / "migration" / "input"
AGENT_DIR = INPUT_DIR / "agent"
LOG_DIR = INPUT_DIR / ".log"

URL_PATTERNS = [
    re.compile(
        r"copilotstudio\.microsoft\.com/environments/"
        r"(?P<env>[0-9a-fA-F-]{36})/bots/(?P<bot>[0-9a-fA-F-]{36})"
    ),
    re.compile(
        r"\.powerva\.microsoft\.com/[^\s]*environments/"
        r"(?P<env>[0-9a-fA-F-]{36})/bots/(?P<bot>[0-9a-fA-F-]{36})"
    ),
]


class MigrateError(RuntimeError):
    """Migration の前提条件未達 / 実行失敗を表す。"""


def parse_url(url: str) -> tuple[str, str]:
    for pat in URL_PATTERNS:
        m = pat.search(url)
        if m:
            return m["env"], m["bot"]
    raise MigrateError(
        "URL から environmentId / botId を抽出できませんでした。\n"
        "想定形式: https://copilotstudio.microsoft.com/environments/{GUID}/bots/{GUID}/..."
    )


def ensure_pac_installed() -> None:
    if shutil.which("pac") is None:
        raise MigrateError(
            "Power Platform CLI (pac) が見つかりません。\n"
            "  Windows:     winget install Microsoft.PowerAppsCLI\n"
            "  macOS/Linux: dotnet tool install --global Microsoft.PowerApps.CLI.Tool"
        )

    result = subprocess.run(
        ["pac", "--version"], capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise MigrateError(f"pac --version が失敗しました:\n{result.stderr}")


def ensure_auth(env_id: str) -> None:
    """pac auth list の出力に env_id が含まれることを確認する。"""
    result = subprocess.run(
        ["pac", "auth", "list"], capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise MigrateError(f"pac auth list が失敗しました:\n{result.stderr}")

    if env_id.lower() not in result.stdout.lower():
        raise MigrateError(
            f"環境 {env_id} への認証が見つかりません。\n"
            f"以下を実行してから再試行してください:\n"
            f"  pac auth create --environment https://<your-env>.crm.dynamics.com\n\n"
            f"現在の認証一覧:\n{result.stdout}"
        )


def check_output_dir(force: bool) -> None:
    if AGENT_DIR.exists() and any(AGENT_DIR.iterdir()):
        if not force:
            raise MigrateError(
                f"{AGENT_DIR} に既に抽出物があります。\n"
                f"上書きするには --force を付けて再実行してください。"
            )
        # force 時は中身を消す（gitignore 対象なのでバックアップ不要）
        shutil.rmtree(AGENT_DIR)


def run_extract(env_id: str, bot_id: str) -> Path:
    AGENT_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    log_path = LOG_DIR / f"extract-{timestamp}.log"

    cmd = [
        "pac", "copilot", "extract-template",
        "--environment", env_id,
        "--bot", bot_id,
        "--output", str(AGENT_DIR),
    ]
    print(f"[migrate] running: {' '.join(cmd)}")

    with log_path.open("w", encoding="utf-8") as log_file:
        log_file.write(f"# Command: {' '.join(cmd)}\n")
        log_file.write(f"# Started: {timestamp}\n\n")
        log_file.flush()
        result = subprocess.run(cmd, stdout=log_file, stderr=subprocess.STDOUT, check=False)

    if result.returncode != 0:
        tail = log_path.read_text(encoding="utf-8").splitlines()[-20:]
        raise MigrateError(
            "pac copilot extract-template が失敗しました。\n"
            f"ログ: {log_path}\n"
            f"末尾:\n  " + "\n  ".join(tail)
        )

    print(f"[migrate] extracted to {AGENT_DIR}")
    print(f"[migrate] log: {log_path}")
    return log_path


def print_next_steps() -> None:
    print(
        "\n[migrate] Next:\n"
        "  1. VS Code で本リポジトリを開き Copilot Chat (Agent mode) を起動\n"
        "  2. 以下を依頼:\n"
        "       @workspace migration/input/ を解析して migration/mapping.yaml を生成し、\n"
        "       src/ 配下に Foundry SDK スケルトンを作成してください。\n"
        "       スキーマは migration/schema/mapping.schema.json に従ってください。\n"
        "  3. 生成された migration/manual-tasks.md を確認"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Copilot Studio agent edit URL")
    parser.add_argument(
        "--force", action="store_true",
        help="既存の migration/input/agent/ を上書きする",
    )
    args = parser.parse_args(argv)

    try:
        env_id, bot_id = parse_url(args.url)
        print(f"[migrate] Detected env={env_id}, bot={bot_id}")

        ensure_pac_installed()
        ensure_auth(env_id)
        check_output_dir(args.force)
        run_extract(env_id, bot_id)
        print_next_steps()
    except MigrateError as e:
        print(f"\n[migrate] ERROR: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n[migrate] interrupted", file=sys.stderr)
        return 130

    return 0


if __name__ == "__main__":
    sys.exit(main())
