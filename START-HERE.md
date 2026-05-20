# はじめに（ローコードユーザー向け）

ようこそ。このページの手順だけで、Copilot Studio エージェントを
Azure AI Foundry に移行できます。**インストール作業は不要**です。

所要時間：初回 約15分／2回目以降 約5分

---

## 全体像（イメージ）

```
[あなたの Copilot Studio エージェント]
            │
            │  編集ページの URL をコピー
            ▼
[ブラウザで開いた Codespaces]   ← この画面で全部完結
            │
            │  Copilot Chat に URL を貼る
            ▼
[ Foundry 用ファイル一式が生成される ]
```

---

## ステップ 1：Codespaces を開く（1回だけ）

1. このリポジトリの **緑色の「Code」ボタン** をクリック
2. 「Codespaces」タブを選び、**「Create codespace on main」** をクリック
3. ブラウザに VS Code 画面が開きます（**3分ほど待つ**）

   セットアップが終わると、画面下のターミナルに
   ```
   Setup complete!
   ```
   と表示されます。

> Codespaces は GitHub アカウントがあれば無料枠で動きます。
> 何もインストールせず、すべてブラウザで完結します。

---

## ステップ 2：Power Platform にログイン（1回だけ）

画面下のターミナルに、以下を貼り付けて Enter：

```bash
pac auth create --environment https://<あなたの環境>.crm.dynamics.com
```

`<あなたの環境>` の部分は、Copilot Studio を使っている環境の URL です。
わからなければ管理者に聞いてください。

ブラウザで Microsoft のログイン画面が出るので、いつもの ID で入る。

---

## ステップ 3：URL を貼り付ける

1. Copilot Studio で移行したいエージェントの **編集画面** を開く
2. ブラウザのアドレスバーから URL をコピー
   ```
   https://copilotstudio.microsoft.com/environments/.../bots/.../...
   ```
3. Codespaces の VS Code で、**Copilot Chat** を開く
   （右上のチャットアイコン、または `Ctrl/Cmd + Alt + I`）
4. チャットの右下のメニューで **「Agent」** モードに切り替え
5. コピーした URL をそのまま貼って Enter

あとは Copilot が自動で動きます。  
完了すると、左のファイル一覧に以下が増えています：

- `migration/mapping.yaml` ← 移行内容のまとめ
- `migration/manual-tasks.md` ← 手で対応が必要なリスト
- `src/` 配下 ← Foundry 用の Python コード

---

## ステップ 4：確認

Copilot Chat にこう聞いてみてください：

> 生成された mapping.yaml の内容を要約して、
> 手動対応が必要な項目を一覧にしてください。

Copilot が日本語で要約を返します。

---

## ステップ 5：Foundry にデプロイする

mapping.yaml を確認して問題なければ、Foundry にエージェントを作成します。

1. **Azure にログイン**（ターミナルで1回だけ）
   ```bash
   az login --use-device-code
   ```
   表示されたコードをブラウザに入れてログイン。

2. **`.env` を編集**（左のファイル一覧から `.env` を開く）
   - `FOUNDRY_PROJECT_ENDPOINT` に Foundry Portal の Library endpoint を貼る
   - `AGENT_NAME` に好きな名前（例: `hr-faq-agent`）

3. **Copilot Chat に依頼**
   > Foundry にデプロイしてください

   Copilot が事前チェックを行い、問題なければ
   `python -m src.agent` を実行する許可を求めてきます。承認すると、
   - 新しい Agent バージョンが Foundry に登録され
   - `migration/.deploy-history.jsonl` にデプロイ履歴が追記され
   - `migration/handoff.md` に **Azure 開発チーム向けの引き継ぎ書** が自動生成され
   - 軽い回帰テストが走ります

4. **Azure 開発チームへ共有する（機能追加が必要な場合）**
   `migration/handoff.md` をそのまま Azure 開発チームに渡します。
   - ✅ 自動移行できた部分
   - 🛠 手動で設定が必要な部分（Key Vault / Connection / RBAC など）
   - ❌ 自動では移行できなかった部分（Adaptive Card / AI Builder 等）
   - 🔍 翻訳済みだがレビューが必要な部分

   が一目で分かるので、依頼内容の説明に時間をかけずに済みます。

5. **結果を共有する**
   作業内容を残したい場合は、Copilot Chat に：
   > 変更を GitHub に push してください

   とお願いすると、コミットメッセージを作って push してくれます。

---

## よくある質問

**Q. Codespaces が起動しない／エラーが出る**  
A. ブラウザを再読み込みしてもう一度 Create してください。
それでもダメなら、IT 部門に「Codespaces が使えるか」を確認してください。

**Q. `pac auth create` で環境 URL がわからない**  
A. Copilot Studio の右上「環境」表示の名前を管理者に伝えると教えてもらえます。  
URL は通常 `https://orgXXXX.crm.dynamics.com` の形です。

**Q. Copilot Chat に Agent モードが出てこない**  
A. VS Code 左下「Copilot」アイコンを確認し、サインインされているか見てください。
組織で GitHub Copilot Business / Enterprise の割り当てが必要です。

**Q. URL を貼ったのに何も起きない**  
A. Chat が Ask モードのままかもしれません。右下メニューで **Agent** に切り替えてください。

**Q. 作業を中断したい／続きから再開したい**  
A. Codespaces はブラウザを閉じても保存されます。
GitHub の「Codespaces」一覧から再開できます。

---

## もっと詳しく知りたい方へ

- 開発者向けの詳細：`README.md`
- 自動処理のルール：`.github/copilot-instructions.md`
- 生成物のスキーマ：`migration/schema/mapping.schema.json`
