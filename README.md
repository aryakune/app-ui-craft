# app-ui-craft

派手な色・絵文字・余計な情報だらけの **「AIっぽいUI」** を、LLMのセンス任せにせず **プログラムで検出してLLMが直す自動ループ** でスッキリ整えるための、AIエージェント用UI設計スキル＆ローカル視覚診断ツールです。

**Claude Code / Codex / Antigravity** に対応しています。

![適用前（スキルなし）vs 適用後（app-ui-craft）の比較](docs/images/01_before_after_ui.png)

> ※同一モデル・同一要件（1280×800 単一HTMLの管理画面）で、スキルなしで生成した画面（左：FAIL）と `app-ui-craft` を適用して自動ループ修正した画面（右：PASS）の比較です。

---

## このリポジトリでできること

1. **見づらい箇所をプログラムで数値・画像検出し、LLMへ返して自動修正する（`scripts/ui_vision_audit.py`）**
   - スクリーンショット1枚から **6要素**（レイアウト構造・全体の視認バランス・視線予測・ごちゃつき密度・文字コントラスト・色のバランス）をローカル診断
   - 診断結果を6パネル画像とJSONで出力し、AIエージェントが合格（PASS）するまで修正を回せる
   - **依存パッケージは `NumPy` と `Pillow` の2つだけ**（外部API・GPU・特殊な環境構築は不要、手元のPythonだけで完結）
2. **「AIっぽいUI」のクセを最初から抑える設計ルールを渡す（`SKILL.md` + `references/`）**
   - 派手な色・絵文字・余計な情報や重複表示の削減
   - 管理画面・業務ツール・自作アプリ向けの見やすいレイアウト設計
   - ボタン折り返し・枠線・余白・角丸の細部チェック
   - 英語環境やAndroid等で漢字が中華フォント（簡体字）に化ける問題の防止

![6要素からの診断シート例](docs/images/02_audit_github_vscode.png)

![適用前と適用後の日本語字形比較](docs/images/04_cjk_glyph_comparison.png)

---

## 導入と使い方（2通り）

### 方法 1：`skills` フォルダに置く（30秒）

#### macOS / Linux（bash / zsh）
```bash
git clone https://github.com/aryakune/app-ui-craft.git

# Claude Code
mkdir -p ~/.claude/skills
cp -r app-ui-craft ~/.claude/skills/app-ui-craft

# Codex
mkdir -p ~/.codex/skills
cp -r app-ui-craft ~/.codex/skills/app-ui-craft

# Antigravity
mkdir -p ~/.gemini/config/skills
cp -r app-ui-craft ~/.gemini/config/skills/app-ui-craft
```

#### Windows（PowerShell）
```powershell
git clone https://github.com/aryakune/app-ui-craft.git

# Claude Code
New-Item -ItemType Directory -Force "$env:USERPROFILE\.claude\skills" | Out-Null
Copy-Item -Recurse -Force .\app-ui-craft "$env:USERPROFILE\.claude\skills\app-ui-craft"

# Codex
New-Item -ItemType Directory -Force "$env:USERPROFILE\.codex\skills" | Out-Null
Copy-Item -Recurse -Force .\app-ui-craft "$env:USERPROFILE\.codex\skills\app-ui-craft"

# Antigravity
New-Item -ItemType Directory -Force "$env:USERPROFILE\.gemini\config\skills" | Out-Null
Copy-Item -Recurse -Force .\app-ui-craft "$env:USERPROFILE\.gemini\config\skills\app-ui-craft"
```

配置後は、普段のプロンプトに一言添えるだけです。

```text
app-ui-craft スキルを使って、この管理画面のUIを改善して。
改修前後のスクリーンショットを ui_vision_audit.py でチェックして報告して。
```

---

### 方法 2：GitHubのURLを伝えて頼むだけでOK

`skills` フォルダへの手動配置を省きたい場合は、チャットにリポジトリURLを貼ってそのまま指示するだけでも使えます。

```text
https://github.com/aryakune/app-ui-craft
このスキルに従ってUIを作成して。
```

---

### 視覚診断スクリプトの依存パッケージ（2つだけ）

```bash
pip install -r app-ui-craft/requirements.txt
```

必要なのは `numpy` と `Pillow` のみです。

---

## 視覚診断スクリプトを単体で試す

手元のUIスクリーンショットを1枚渡すだけで、診断シート（PNG）と判定JSONを出力します。

```bash
python scripts/ui_vision_audit.py path/to/screenshot.png \
  --profile dense-ops \
  --out-json audit.json \
  --out-sheet audit_sheet.png
```

改修前後の比較シートを出したい場合：
```bash
python scripts/ui_vision_audit.py after.png \
  --before before.png \
  --profile dense-ops \
  --out-sheet compare_sheet.png
```

選べる `--profile`：
- `dense-ops`：管理画面・一覧・進行管理・監視ツール
- `workspace`：一般的なワークスペース・開発ツール
- `editorial`：記事・ドキュメント・テキスト中心の画面
- `studio-dark`：ダークテーマの制作ツール・IDE
- `civic-form`：フォーム・申請・入力ミス防止重視の画面

※LPやポートフォリオなどのマーケティングページではなく、**Webアプリ・管理画面・業務ツール・デスクトップアプリ・モバイルアプリ**向けです。

---

## 検証・較正について

- GitHub・Tailwind・Linear・Stripe・MDN・GOV.UK・デジタル庁デザインシステムなど **公開名作UI 21画面（代表22判定・メディア領域マスク後）** で検証し、`v2.0.0` で起きていた誤FAIL 5件を解消、`v2.1.0` で **PASS 17・WARN 5・FAIL 0** に較正しました（Python 3.10 / 3.12 両環境で自動テスト122件合格）。
- 英語ロケールのAndroid AVD環境で起きていた中華フォント（簡体字）混入も、日本語書体の同梱・全経路適用で解消を確認しています。

![名作UI 21画面較正サマリー](docs/images/03_calibration_v20_to_v21.png)

> ※`ui_vision_audit.py` は「デザインの美しさ」を採点するツールではなく、**見づらさの原因（色のゴチャつき・過剰な枠や入れ子・薄い文字コントラストなど）をプログラムで機械的に見つける補助ゲート**として設計しています。

---

## ライセンス

MIT License — 個人・商用問わず自由に使ってください。
