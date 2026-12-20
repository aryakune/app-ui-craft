# app-ui-craft

AIコーディング（Claude Code / Codex / Antigravity など）でアプリ画面を作るときに発生しがちな **「薄グレー背景＋白角丸カード＋パステルピルだらけ＋同じ情報の重複」** を抑え、見やすく引き締まったUIへ整えるための **エージェント用スキル＆ローカル視覚チェックツール** です。

![改修前 vs 改修後の比較](docs/images/01_before_after_ui.png)

> ※比較画像は公開用に案件名のみ架空の業務タスクへ差し替えています（構造・配色・計測ロジックは実物と同一）。

---

## このリポジトリでできること

1. **AIエージェントにUI設計・改修ルールを渡す（`SKILL.md` + `references/`）**
   - 同じ情報を何箇所も繰り返す過剰表示の削減
   - 案件一覧・管理画面・設定画面向けの非カードレイアウト設計
   - 英語環境・Android等で漢字が中華フォント（簡体字）に化ける問題の防止
   - ボタン・枠・余白・角丸の細部チェック
2. **スクリーンショット1枚からUIの見づらさをローカル診断する（`scripts/ui_vision_audit.py`）**
   - `numpy` と `Pillow` だけで動作（OpenCV・SciPy 不要）
   - GitHub・Stripe・MDN・Tailwind・Linear・GOV.UK・デジタル庁デザインシステムなど **名作UI 21画面（主較正19画面＋参考2画面）** で検証・較正済み
   - 問題のある箇所を6パネルの診断画像とJSONで出力

![GitHub実測の6パネル診断シート](docs/images/02_audit_github_vscode.png)

---

## 30秒で導入する

### 1. リポジトリを取得して、お使いのAIエージェントのスキルフォルダに置く

**macOS / Linux（bash / zsh）**
```bash
git clone https://github.com/aryakune/app-ui-craft.git

# Claude Code の場合
mkdir -p ~/.claude/skills
cp -r app-ui-craft ~/.claude/skills/app-ui-craft

# Codex の場合
mkdir -p ~/.codex/skills
cp -r app-ui-craft ~/.codex/skills/app-ui-craft
```

**Windows（PowerShell）**
```powershell
git clone https://github.com/aryakune/app-ui-craft.git

# Claude Code の場合
New-Item -ItemType Directory -Force "$env:USERPROFILE\.claude\skills" | Out-Null
Copy-Item -Recurse -Force .\app-ui-craft "$env:USERPROFILE\.claude\skills\app-ui-craft"

# Codex の場合
New-Item -ItemType Directory -Force "$env:USERPROFILE\.codex\skills" | Out-Null
Copy-Item -Recurse -Force .\app-ui-craft "$env:USERPROFILE\.codex\skills\app-ui-craft"
```

### 2. 視覚診断スクリプトの依存パッケージを入れる（任意・これだけ）
```bash
pip install -r app-ui-craft/requirements.txt
```
※ `numpy` と `Pillow` のみです。

---

## 使い方

### A. AIエージェントから使う（普段の使い方）
UIの新規作成や既存画面の改修を頼むときに、プロンプトへ一言添えるだけです。

```text
app-ui-craft スキルを使って、この管理画面のUIを改善して。
改修前後のスクリーンショットを ui_vision_audit.py でチェックして報告して。
```

※LPやポートフォリオなどのマーケティングサイトではなく、**Webアプリ・管理画面・業務ツール・デスクトップアプリ・モバイルアプリ**向けです。

### B. 視覚診断スクリプトだけ単体で試す
手元のUIスクリーンショットを1枚渡すだけで、診断シート（PNG）と判定JSONが出ます。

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

---

## 検証・較正について

- 公開名作UI 21画面（代表22判定・メディア領域はマスク後）で `v2.0.0` の誤FAIL 5件を定義修正し、`v2.1.0` で **PASS 17・WARN 5・FAIL 0** に較正（Python 3.10 / 3.12 両環境で自動テスト122件合格）。
- 英語ロケールのAndroid AVD環境で発生していた簡体字混入も、日本語書体の同梱・全経路適用で修正を確認しています。

![名作UI 21画面較正サマリー](docs/images/03_calibration_v20_to_v21.png)

![英語ロケール環境での字形比較](docs/images/04_cjk_glyph_comparison.png)

> ※`ui_vision_audit.py` は「デザインの美しさ」を自動採点するツールではなく、**見づらさの地雷（罫線過多・枠入れ子・ピル密集・文字コントラスト不足など）を機械的に見つける補助ゲート**として設計しています。

---

## ライセンス

MIT License — 個人・商用問わず自由に使ってください。
