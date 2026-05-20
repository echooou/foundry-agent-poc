# foundry-agent-poc

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/)

Copilot Studio エージェントを Azure AI Foundry Agent Service へ移行するための、
GitHub Copilot 連携 PoC リポジトリ。

> **ローコードのユーザーへ:** インストール不要で始められます → **[START-HERE.md](./START-HERE.md)**

## 何ができるか

VS Code の GitHub Copilot (Agent mode) に **Copilot Studio の編集 URL** を
貼り付けるだけで、以下が自動で進みます。

1. URL から環境 ID / Bot ID を抽出
2. `pac copilot extract-template` でエージェント定義を取得
3. 抽出物を解析し `migration/mapping.yaml` を生成
4. Foundry Agent Service の SDK スケルトンを `src/` 配下に生成
5. 手動対応が必要な項目を `migration/manual-tasks.md` に列挙
6. （承認後）`python -m src.agent` で Foundry にデプロイ + 履歴記録
7. （承認後）変更を `git push` で GitHub に反映

## 前提条件（初回のみ）

```bash
# Power Platform CLI
# Windows:   winget install Microsoft.PowerAppsCLI
# macOS/Linux: dotnet tool install --global Microsoft.PowerApps.CLI.Tool

pac --version

# 移行元環境への認証
pac auth create --environment https://<your-env>.crm.dynamics.com

# Azure CLI (Foundry へのデプロイで使用)
az login  # Codespaces 上では: az login --use-device-code

# Python 環境
python -m venv .venv
. .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 環境変数
cp .env.template .env  # FOUNDRY_PROJECT_ENDPOINT と AGENT_NAME を必ず設定
```

### デプロイコマンド

Hosted Agent の場合、デプロイ方式は 2 通り：

#### A. azd 方式（推奨・本番向け）

ACR にコンテナイメージを push し、Foundry がそれを実行する正式な Hosted Agent デプロイ。

```bash
# 1. Azure Developer CLI の agent 拡張をインストール（初回のみ）
azd ext install azure.ai.agents

# 2. プロジェクト初期化（対話式）— azure.yaml / infra/ / Dockerfile 生成
azd ai agent init

# 3. Azure リソースのプロビジョニング — Foundry / ACR / Managed Identity / RBAC
azd provision

# 4. デプロイ — コンテナビルド → ACR push → Foundry 実行
azd deploy
```

#### B. SDK 方式（PoC・検証向け）

```bash
# Foundry に新バージョンを登録（完了時に migration/handoff.md も自動生成）
python -m src.agent

# スモーク回帰
pytest tests/regression/ -m smoke
```

#### 共通: GitHub に反映

```bash
git add migration/mapping.yaml migration/manual-tasks.md migration/handoff.md \
        migration/.intake.json src/ tests/regression/ migration/.deploy-history.jsonl
# azd 方式なら azure.yaml infra/ Dockerfile も追加
git commit -m "deploy: <agent-name>"
git push
```

## 使い方

### A. GitHub Copilot Agent mode（推奨）

1. VS Code で本リポジトリを開く
2. Copilot Chat を Agent mode に切り替え
3. 編集 URL をそのまま貼り付ける
   ```
   https://copilotstudio.microsoft.com/environments/{envId}/bots/{botId}/...
   ```
4. Copilot が `.github/copilot-instructions.md` のルールに従い処理

### B. CLI（フォールバック）

```bash
python scripts/migrate.py "https://copilotstudio.microsoft.com/environments/{envId}/bots/{botId}/..."
```

抽出後、Copilot Chat で以下を依頼：

```
@workspace migration/input/ を解析して migration/mapping.yaml を生成し、
src/ 配下に Foundry SDK スケルトンを作成してください。
mapping のスキーマは migration/schema/mapping.schema.json に従ってください。
```

## ディレクトリ構成

```
.github/copilot-instructions.md   ← 開発標準の本体（Copilot への指示）
.vscode/                          ← VS Code タスク / 推奨設定
scripts/migrate.py                ← フォールバック CLI
migration/
  schema/mapping.schema.json      ← mapping.yaml のスキーマ
  examples/mapping.example.yaml   ← 参考例
  input/                          ← 抽出物の置き場（gitignore）
  mapping.yaml                    ← ← 解析結果（成果物）
  manual-tasks.md                 ← ← 手動対応リスト（成果物）
  handoff.md                      ← ← Azure 開発チームへの引き継ぎ書（デプロイ時自動生成）
hosted/                           ← Hosted Agent コンテナ一式
  Dockerfile                      ← コンテナイメージ定義
  main.py                         ← Responses Protocol ハンドラー
  requirements.txt                ← コンテナ用 Python 依存
  agent.yaml                      ← エージェントスキーマ定義
  tools/                          ← コンテナ内ツール実装
  prompts/instructions.md         ← コンテナ内システムプロンプト
src/
  agent.py                        ← create_agent() を呼ぶ Hosted Agent エントリ
  cs_loader.py                    ← Copilot Studio YAML ローダー
  tool_builder.py                 ← tools[] 配列ビルダー
  handoff.py                      ← migration/handoff.md 生成ロジック
  tools/                          ← Function Tool 群
  prompts/instructions.md         ← メインプロンプト
  knowledge/sources.yaml          ← Knowledge 設定
tests/
  regression/                     ← CS 由来シナリオの回帰テスト
  evaluations/                    ← Foundry Evaluations 設定
```

## Hosted Agent 既知の注意点

実際のデプロイで判明したハマりポイント：

| 項目 | 詳細 |
|------|------|
| SDK バージョン | `azure-ai-projects>=2.1.0` 必須（コンテナ内も同様） |
| `allow_preview` | `AIProjectClient(allow_preview=True)` が必須（Hosted Agents はプレビュー機能） |
| プロトコル版 | `1.0.0` を指定すること（`2025-03-26` は未サポート） |
| ツール定義形式 | Responses API はフラット形式 `{"type":"function","name":"...","parameters":{...}}`<br>Chat Completions 形式 `{"type":"function","function":{...}}` はエラーになる |
| RBAC: モデル推論 | エージェント Instance Identity に **Cognitive Services OpenAI User** ロールが必要 |
| RBAC: ACR Pull | プロジェクト Managed Identity に **AcrPull** ロールが必要 |
| RBAC: Foundry | ユーザーに **Foundry Owner** + **Foundry Project Manager** が必要<br>（Cognitive Services 系ロールや Azure AI Developer では不可） |
| 環境変数 | コンテナは `AZURE_AI_MODEL_DEPLOYMENT_NAME` を参照（`FOUNDRY_PROJECT_ENDPOINT` は自動注入） |
| ACR ビルド (Win) | 日本語コメント含むソースは `az acr build --no-logs` で UnicodeEncodeError 回避 |
| ポータル表示 | Hosted Agents はプレビューのため Foundry ポータルに表示されない（API のみ） |

## 品質ゲート

リリース前に以下を満たすこと：

- [ ] `migration/mapping.yaml` の全項目が Foundry 側にマッピング済（不明=0）
- [ ] `pytest tests/` 全通過
- [ ] 回帰シナリオで意図一致率 ≥ 90%
- [ ] Foundry Evaluations: groundedness ≥ 0.8, relevance ≥ 0.8
- [ ] 環境変数の Key Vault 化、Managed Identity 設定済
- [ ] App Insights 連携完了

詳細は `.github/copilot-instructions.md` の「品質ゲート」セクション参照。
