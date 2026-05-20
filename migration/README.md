# migration/

Copilot Studio → Foundry 移行の中間成果物を置く場所。

## 構成

| パス | 内容 | Git 管理 |
|---|---|---|
| `input/agent/` | `pac copilot extract-template` の出力（YAML 群） | ❌ |
| `input/flows/` | `pac flow export` の出力 | ❌ |
| `input/connectors/` | Custom Connector の swagger.json | ❌ |
| `input/.log/` | 抽出コマンドのログ | ❌ |
| `schema/mapping.schema.json` | mapping.yaml の JSON Schema | ✅ |
| `examples/mapping.example.yaml` | 参考例 | ✅ |
| `mapping.yaml` | ⭐ 解析結果（このリポジトリの中核成果物） | ✅ |
| `manual-tasks.md` | 手動対応必要項目チェックリスト | ✅ |

## ルール

- `input/` 配下は業務ロジックを含む生 YAML が混入する可能性があるため Git 管理外
- `mapping.yaml` は `schema/mapping.schema.json` に必ず準拠（CI で validate）
- 抽出は原則 GitHub Copilot Agent mode 経由（`.github/copilot-instructions.md` 参照）
- フォールバックは `python scripts/migrate.py <url>`
