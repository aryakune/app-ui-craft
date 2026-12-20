# 設計根拠・視覚科学論文・Grok X 検証済み一次ポスト・2026年11〜12月調査出典一覧

> **エージェント向け注意事項（メンテナンス・根拠監査専用 / 通常時は読み込み禁止）**
> 本ファイルは `app-ui-craft` v2〜v3 の各設計公理・6大造形アーキタイプ・`scripts/ui_vision_audit.py` の数理アルゴリズム・v3 の情報契約と R01〜R10（第 7 節）・v4 の造形クラフト（第 8 節）・v5 の日本語の字形保証と細部のマイクロクラフト（第 9 節）に対する一次出典・実測検証ログ・未再取得範囲を記録した**保守・監査専用ドキュメント**です。
> **通常のアプリUI実装・改修タスク実行時にはコンテキスト節約のため読み込まないでください**。スキルの改訂、数値根拠の監査、または出典確認を求められた場合のみ参照してください。

---

## 0. 出典の検証区分と未再取得範囲に関する誠実性開示（Provenance Disclosure）

捏造・誇張を排除するため、本一覧に含まれる情報源の直接確認範囲を以下の通り明記する。

1. **ローカル実測・直接確認済みデータ**：
   - **APCA W3 `0.0.98G-4g`** は `scripts/ui_vision_audit.py` の実装を公開テストベクタ 8 組（誤差 0）と黒白の極値で、**Oklab / OKLCH（2021-01-25 改訂行列）** は CSS Color 4 の既知色（赤・緑・青・白・黒）と往復変換で検算した（第 6 節）。
   - M1〜M7 の実画面での挙動は、同じアプリの実スクリーンショット 4 枚（`before.png`［`882×852`］、`after_live_preview.png`［`882×852`］、`after_mock_all_cards.png`［`882×1372`］、`restored_mock.png`［`882×852`］）で確かめた。名作 UI（X・YouTube・Muse・Linear 等）の採寸は未実施。
   - `references/theme-archetypes.md` のトークン注記（OKLCH・WCAG 比・APCA `Lc`）は 2026-12-15 に再計算し、誤記 3 件を直した。`Yu Gothic UI` の数字の送り幅は同日に Windows 11 同梱フォントと Tk で実測した（第 4 節）。
   - 第2節の X（旧Twitter）一次ポストは、2026-12-15 実行の Grok X 検索レポート2本（`fxtwitter_verified` 検証通過ログ付き）および 2026-12-14 直接確認済みの `@nmdev_v` 投稿・添付比較画像（`1668×2032px`）に基づく。
2. **調査レポート経由の参照・未再取得範囲**：
   - 第3節の2025年11月〜2026年12月の外部技術記事・GitHubリポジトリ群は、2026-12-14〜12-15 に作成された先行調査レポート4本の検証記録に基づくものであり、本パッケージ原稿の統合執筆時に外部Web原典の再クロール（再取得）は行っていない。各項目で当時未取得・未確認であった範囲はそのまま正直に併記している。

---

## 1. 視覚科学・計算視覚心理学・HCI・色彩/コントラスト規格の一次出典（M1〜M7 根拠）

1. **Hou, X., & Zhang, L. (2007).** *"Saliency Detection: A Spectral Residual Approach."* Proceedings of the 2007 IEEE Conference on Computer Vision and Pattern Recognition (CVPR), pp. 1–8. DOI: `10.1109/CVPR.2007.383267`
   - **採用箇所**：`M2` マルチチャネル視覚的顕著性マップの高速フーリエ対数振幅スペクトル残差アルゴリズム（本スキルでは OKLab の $L, a, b$ 3チャネルへ拡張適用）。
2. **Itti, L., Koch, C., & Niebur, E. (1998).** *"A Model of Saliency-Based Visual Attention for Rapid Scene Analysis."* IEEE Transactions on Pattern Analysis and Machine Intelligence, 20(11), 1254–1259. / **Itti, L., & Koch, C. (2000).** *"A saliency-based search mechanism for overt and covert shifts of visual attention."* Vision Research, 40(10–12), 1489–1506.
   - **採用箇所**：`M2` 明度＋反対色チャネル統合によるボトムアップ前注意ポップアウトと初期サッカード競合の理論根拠。
3. **Rosenholtz, R., Li, Y., & Nakano, L. (2007).** *"Measuring Visual Clutter."* Journal of Vision, 7(2):17, 1–22. DOI: `10.1167/7.2.17`
   - **採用箇所**：`M3` 局所特徴共分散楕円体体積による **Feature Congestion**（色・輝度コントラスト・方位の3特徴3スケール最大値統合）および多重スケール **Subband Entropy**（輝度 `0.84`・色度各 `0.08` 重み）の算出アルゴリズム。
4. **Somers, A. / Myndex Perception Research & W3C Accessibility Guidelines Working Group (AGWG) (2021–2022).** *"Accessible Perceptual Contrast Algorithm (APCA) Base Algorithm Version `0.0.98G-4g` (`apca-w3`)."* W3C Silver / WCAG 3.0 Visual Contrast Candidate Specification.
   - **採用箇所**：`M4` スクリーン実効輝度変換、暗部フレア補正（`blkThrs = 0.022`, 指数 `1.414`）、明暗極性別の知覚べき乗コントラスト $L_c$ 算出式、および本文快読基準（$|L_c| \ge 75$）と Mud Zone（$20 \le |L_c| < 45$）階層分離基準。
5. **Ottosson, B. (2020-12-23, matrix updated 2021-01-25).** *"A perceptual color space for image processing (Oklab / OKLCH)."* Adopted in **W3C CSS Color Module Level 4** (`oklab()`, `oklch()`).
   - **採用箇所**：`M1`〜`M6` の知覚明度 $L$・彩度 $C$・色相角 $h^\circ$ 変換行列、および6大アーキタイプの低〜中彩度（`C <= 0.145`）色相分離トークン設計。
6. **Oulasvirta, A., De Pascale, S., Koch, J., Langerak, T., Jokinen, J., Todi, K., Laine, M., Kristhombuge, M., Zhu, Y., Miniukovich, A., Palmas, G., & Weinkauf, T. (2018).** *"Aalto Interface Metrics (AIM): A Service and Codebase for Computational GUI Evaluation."* Adjunct Proceedings of the 31st Annual ACM Symposium on User Interface Software and Technology (UIST '18 Adjunct), pp. 16–19. DOI: `10.1145/3266037.3266087`
   - **採用箇所**：GUIスクリーンショットに対する計算視覚メトリクス統合評価の全体フレームワーク。
7. **Miniukovich, A., & De Angeli, A. (2014).** *"Quantification of Interface Visual Complexity."* Proceedings of AVI '14, pp. 153–160. DOI: `10.1145/2598153.2598173` / **(2015).** *"Computation of Interface Aesthetics."* Proceedings of ACM CHI '15, pp. 1163–1172. DOI: `10.1145/2702123.2702575`
   - **採用箇所**：`M3` 輪郭過密・エッジ密度、色数支配性、`M6` グリッド整列と余白比率によるGUI第一印象美観モデル。
8. **Palmer, S., & Rock, I. (1994).** *"Rethinking Perceptual Organization: The Role of Uniform Connectedness."* Psychonomic Bulletin & Review, 1(1), 29–55.
   - **採用箇所**：`M1` 閉じた枠線・塗り領域（Uniform Connectedness）が近接則に先んじて知覚単位を強制結合するため、Card-in-Card やピル枠乱用がチャンク認識を破壊する理論根拠。
9. **Oliva, A., & Torralba, A. (2006).** *"Building the gist of a scene: the role of global image features in recognition."* Progress in Brain Research, 155, 23–36. / **Lindgaard, G., Fernandes, G., Dudek, C., & Brown, J. (2006).** *"Attention Web Designers: You Have 50 Milliseconds to Make a Good First Impression!"* Behaviour & Information Technology, 25(2), 115–126.
   - **採用箇所**：`M1` 最初の 50〜200ms における低空間周波数（周辺視 Squint ぼかし $\sigma = W/40$）での図地チャンク分離評価。
10. **Levi, D. M. (2008).** *"Crowding—An Essential Bottleneck for Object Recognition: A Mini-Review."* Vision Research, 48(5), 635–654. / **Cowan, N. (2001).** *"The magical number 4 in short-term memory."* Behavioral and Brain Sciences, 24(1), 87–114.
    - **採用箇所**：周辺視クラウディング干渉窓の設定と、初期視覚ホットスポット・チャンク上限管理。
11. **Ngo, D. C. L., Teo, L. S., & Byrne, J. G. (2003).** *"Modelling Interface Aesthetics."* Information Sciences, 152, 25–46. DOI: `10.1016/S0020-0255(02)00404-8` / **Hasler, D., & Süsstrunk, S. E. (2003).** *"Measuring Colourfulness in Natural Images."* Proc. SPIE Vol. 5007, pp. 87–96. / **Reinecke, K., et al. (2013).** Proc. ACM CHI '13, pp. 2049–2058.
    - **採用箇所**：`M5` 彩度負荷、およびドメイン別の期待複雑度（プロファイル分離）。`M6` 整列は v1 で Simplicity 型の `1 − (Nx + Ny) / 2M` を使ったが、行数で値が揺れるため v2 で「主要レールに乗る箱の割合」へ置き換えた（第 5 節）。
12. **Hick, W. E. (1952).** *Q. J. Exp. Psychol.*, 4(1), 11–26. / **Hyman, R. (1953).** *J. Exp. Psychol.*, 45(3), 188–196. / **Fitts, P. M. (1954).** *J. Exp. Psychol.*, 47(6), 381–391. / **Sears, A. (1993).** *IEEE Trans. Softw. Eng.*, 19(7), 707–719.
    - **採用箇所**：`M7` 枠付き視覚ボックス密度・ピル増殖密度による選択反応時間および狭小ターゲット操作コストの定量化。

---

## 2. Grok X 検証済み一次ポスト（2026年10月31日〜12月15日）

### 2.1 デザイン言語・`DESIGN.md`・評価エンジン検収に関する実務一次ポスト
（出典レポート：`20261215-221316-388_practitioner_knowhow_AI_slop_UI_脱却_一貫したテーマ_デザイン言語_DESIGN_md_s.md`、2026-12-15 13:13 UTC 実行、`fxtwitter_verified`）

- **`@RKela`（2026-12-15 04:23 UTC）**：`https://x.com/RKela/status/2132693022567805204`
  - *要点*：「58 patterns of AI design slop」体系整理。3〜4カード均等対称、全要素同一サイズ、主アクセント色の多義乱用、Over-boxing（余白ではなく1pxカード枠ですべてを囲む癖）、カード左/上端の3〜4pxカラーストライプ、未変更の `shadcn/ui`・Tailwind デフォルト流用、大小問わない同一角丸の無差別適用、無意味な常時点滅ステータスドット等を列挙。
- **`@enhanced_jp`（2026-12-15 01:01 UTC）**：`https://x.com/enhanced_jp/status/2132642237620289823`（参照記事：`https://zenn.dev/aishift/articles/e45a31793aa649`）
  - *要点*：AI Shift によるコーディングエージェント向けデザインシステム再設計の知見。`DESIGN.md` に文章で「アクセントカラーは通常ボタンに使わない」と書いても、コンポーネント側にそのバリアント（選択肢）が残っているとエージェントは選択肢を使ってしまう。文章の禁止リストではなく**「禁止した選択肢を選べない閉じたトークン/ルール構造」＋「エージェントの自己申告に頼らない評価エンジンでの機械判定」**が必要であることを報告（※Zenn記事全文はX投稿要約経由の参照であり未再取得）。
- **`@enhanced_jp`（2026-12-15 11:02 UTC）**：`https://x.com/enhanced_jp/status/2132793302248497233`（参照記事：`https://zenn.dev/port_inc/articles/f6839f1945d8ea`）
  - *要点*：Port デザイン組織の振り返り。AI出力の成否を分けるのは「守るべきルールと方向性、および出力を評価する仕組みが先にあるかどうか」であり、機械的な合格/不合格基準と人間側の最終意味判断を分担する重要性を指摘（※Zenn記事全文は未再取得）。
- **`@sakimyto`（2026-12-15 05:28 UTC）**：`https://x.com/sakimyto/status/2132709354214465899`（OSS：`https://github.com/sakimyto/kiku`）
  - *要点*：初期DOMの静的トークンlintだけでは動的UI欠陥（固定ヘッダーによるTabフォーカス隠蔽＝WCAG 2.2 Focus Not Obscured違反、モーダルのフォーカストラップ/Escape復帰漏れ、操作後の実描画コントラスト崩れ、複数ビューポート崩れ）の9割を見逃すことをベンチマーク（静的1/10 vs 実ブラウザ10/10）で報告。`DESIGN.md` コントラクト連携に対応。
- **`@NkaNkOMG`（2026-12-15 08:57 UTC）**：`https://x.com/NkaNkOMG/status/2132762072220139618`（OSS：`https://github.com/dembrandt/dembrandt`）
  - *要点*：既存URLから色・書体・余白・角丸トークンを抽出して `DESIGN.md` を生成する `Dembrandt` の実測と限界（DOMベースのため Canvas/WebGL サイトは抽出不可、ダークモードは `--dark-mode` 手動指定が必要）。
- **`@ashishgowdamj`（2026-12-15 03:51 UTC）**：`https://x.com/ashishgowdamj/status/2132684934523605030` / **`@ai_yorozuya`（2026-12-15 00:11 UTC）**：`https://x.com/ai_yorozuya/status/2132629614694629384` / **`@lokidotdev`（2026-12-14 15:49 UTC）**：`https://x.com/lokidotdev/status/2132503314940231867`
  - *要点*：Google Stitch `DESIGN.md` / `extract-design-md`（`https://github.com/google-labs-code/stitch-skills`）、Vercel `web-design-guidelines`（`https://github.com/vercel-labs/agent-skills`）、実在製品（Cursor, Raycast, Wise 等）からのトークン抽出の定着。

### 2.2 Squint Test・APCA・Visual Clutter 定量チェックに関する実務一次ポストと空白領域
（出典レポート：`20261215-221637-107_practitioner_knowhow_UI_saliency_map_visual_clutter_squint_te.md`、2026-12-15 13:16 UTC 実行、`fxtwitter_verified`）

- **`@MomenBuilds`（2026-12-14）**：`https://x.com/MomenBuilds/status/2132516709747642625`
  - *要点*：エージェント生成UIの仕上げ検収として、スクリーンショットへの **Squint Test**（「目を細めて何も際立たなければプライマリが存在しない」）と **Swap Test**（「同カテゴリの別アプリにそのまま使えそうなら意思決定ではなくデフォルト逃避」）、最悪ケースデータ投入、1プライマリボタン制限、4pxグリッドを提示。
- **`@Sujay__Raj`（2026-11-19）**：`https://x.com/Sujay__Raj/status/2123453871876194467`
  - *要点*：`heydamir/unslop`（`https://github.com/heydamir/unslop`）における72ルールのUI craft engineおよび **APCA コントラスト計算** とスタジオプリセットの組み合わせを紹介。
- **`@sinanyorulmazz`（2026-10-31）**：`https://x.com/sinanyorulmazz/status/2116531845839851723`
  - *要点*：APIキー不要の70ルール定量チェッカー（4pxグリッド逸脱、フォントスケール外、グラデボタン、絵文字アイコン検出）によりダッシュボードの 266 findings を 0 に収束させた実測報告。
- **`@ghuubear`（2026-12-12）**：`https://x.com/ghuubear/status/2131718604257472821`
  - *要点*：3種類を超えるフォントサイズ/スタイル/ウェイトと無秩序なラベル配置が、AI生成画面の Visual Clutter を急増させる主要因であるという実務指摘。
- **未確認・一次投稿不在領域の明記**：2026-09-16〜2026-12-15 のX検索において、Saliency Map・Rosenholtz Feature Congestion・APCAストローク核抽出・OKLCH色相エントロピーを1本の自動評価ツールに統合してエージェント閉ループを回した既存のX実務投稿は確認されなかった（該当条件での一次投稿0件）。したがって `scripts/ui_vision_audit.py` の統合アルゴリズムは第 1 節の論文・規格から、失格しきい値と参考帯は設計仕様の表と同じアプリの実画面 4 枚・合成の対照画像から導いた仮説であり、製品横断の実測分布ではない。

---

## 3. 脱AIスロップ・デザインエンジニアリング調査出典（2025年11月〜2026年12月）

1. **`@nmdev_v`（にどね氏）の脱AIスロップ5点修正（2026-12-14 JST 直接確認）**
   - URL：`https://x.com/nmdev_v/status/2132237376357294383`（引用元：`https://x.com/nmdev_v/status/2132187374180618739`、`https://nemuiasa-fonts.pages.dev/`）
   - 採用とv2での位置づけ：「無駄な罫線削除・余白拡大・角丸統一・ロゴ重複副題の削除・分裂した3操作箱の1デッキ統合・言語×書体2軸9チップの2ドロップダウン圧縮・`tabular-nums`」を不変衛生規則として継承。一方、同事例の「ニュートラルグレー背景＋枠線なし白カード」を全業務アプリの単一フォールバックにしたことで v1 の第2次分布収束（`progress_tool.py` 改修画面で白 `#FFFFFF` 49.5〜54.2%＋薄灰 `#F4F4F5` 29.9〜30.6%＋8色パステルピル化）が起きた反省から、v2では6大アーキタイプと非カード骨格へ発展させた（※返信・引用本文および修正版別URL有無は未確認）。
2. **Anthropic, *"Improving frontend design through Skills"*（2025-11-12）＆ `anthropics/skills`（`skills/frontend-design/SKILL.md`、既存DS分岐 PR #1561［2026-08］）**
   - URL：`https://github.com/anthropics/skills/tree/main/skills/frontend-design`
   - 採用要点：分布収束（Distributional Convergence）のメカニズム、被写体ドメインの物理メタファーへのグラウンディング、既存デザインシステム有無の厳格分岐（※原典記事は先行調査レポート経由・未再取得）。
3. **DIXI Agency（Ignat）, *"Why Do AI-Built Websites All Look the Same? 2026 Data and How to Make Yours Look Like You"*（2026-11-17）**
   - URL：`https://www.dixi.agency/blog/why-ai-websites-look-the-same`
   - 採用要点：HTTP Archive クロール分析（2024-01〜2026-10）および Adrian Krebs Show HN 1,590サイト分析に基づく `shadcn/ui`（`+192%`）・Tailwind デフォルト未変更出荷による第2世代スロップ化データ、および Squint / Five-Second / Logo Swap テスト（※未再取得）。
4. **Paul Bakaus『Impeccable』（`pbakaus/impeccable` `v4.9.2`〜`v4.13.1`、2026-11〜12-05）＆ 2026年12月比較検証群**
   - URL：`https://github.com/pbakaus/impeccable` / `https://impeccable.style/slop/` / Velox Themes（Widya Bayu W, 2026-12-01）：`https://veloxthemes.com/blog/impeccable-vs-taste-skill` / Rams 15ペア実験（2026-12-06）：`https://www.rams.ai/guides/impeccable-skill` / 技術評論社（2026-06-24）
   - 採用要点：コード着手前に明確な造形メタファーを固定する手法の優位性、重量級ブラウザ巡回スキルのトークンコスト課題に対する段階的開示設計、および **Rams 実験で実証された「`prefers-reduced-motion` で `transform: none` 等を強制するとドロワー開閉が壊れる（5画面中4画面破損）」事故を防ぐCSS変数式フォールバック**（※未再取得）。
5. **Karri Saarinen（Linear）, *"How we redesigned the Linear UI"*（2024-03）＆ Pawel Klasa 分析（2026-06-15）**
   - 採用要点：手動カラー変数の乱立を廃し、知覚均等色空間（LCH / OKLCH）上で基底・単一主役アクセント・コントラスト階層から一貫したクロームを導出する設計原理（※未再取得）。
6. **Google Labs `google-labs-code/design.md`（2026-03〜04公開）、`VoltAgent/awesome-design-md`（2026-03-31公開）、yoshihiko555『デザインハーネスを個人開発で組んだ』（Zenn, 2026-10-11）、『Software Design 2026年12月号』第2特集（技術評論社, 2026-11-18）**
   - URL：`https://github.com/google-labs-code/design.md` / `https://github.com/VoltAgent/awesome-design-md` / `https://gihyo.jp/magazine/SD/archive/2026/202612`
   - 採用要点：Tailwind標準パレットの直書きを封じて役割トークン（`@theme` / `:root`）のみに閉じ込める「デザインハーネス」原則と、機械検査×人間判断の分担（※商用誌面の本文詳細図表はWeb非公開のため未確認、他は未再取得）。
7. **2026年11〜12月の主要アンチスロップOSS・調査群**
   - **BIREP / Taylor Finley**, *"LLM UI Smells & How to Avoid Them"*（2026-12-06〜12-14、`https://gist.github.com/birep/bb865b2799d3f86d55fde62d7911afbb`、HN `https://news.ycombinator.com/item?id=50783703`、GIGAZINE 2026-12-08 `https://gigazine.net/news/20261208-llm-ui-smells/`）：Context Leakage、偽テレメトリ点滅、第2世代オートミール背景トラップ、自明構造実況キャプションの排除（※＠IT Deep Insider 2026-12-10 記事本文はクローラ制限により未取得）。
   - **Erkam Yaman 他** `erkamyaman/unslop-anything`（`v3.3.1`〜`v4.0.0`, 2026-11-30〜12-12、`https://github.com/erkamyaman/unslop-anything`）：機能保全最優先原則、端カラーバー・カウントアップ・アプリ内パンくず・隠しホバー操作の禁止（※未再取得）。
   - **Felipe Basurto** `felipebasurto/unslop-ui`（`v1.0.2`, 2026-11-25、`https://github.com/felipebasurto/unslop-ui`）：`U1`〜`U25`（色付きアイコン箱削除、Tufteチャート原則、親コンテナでのエッジ整列 `U25`）（※未再取得）。
   - **Leo Stehlik** `LeoStehlik/no-slop-ui`（`v0.8.3`, 2026-12-13、`https://github.com/LeoStehlik/no-slop-ui`）：UI専用トリガー境界、既存DS優先、`1280×800` 業務一覧密度、常時上 `<label>`、`PASS / REVISE / ESCALATE` 判定（※一部サブファイル全文は当時ブラウズ制限で未取得）。
   - **Damir Sokolovsky** `heydamir/unslop`（同リポジトリ内の CJK 規則ファイルを含む。本スキルのファイルではない）（2026-11〜12-11、`https://github.com/heydamir/unslop`）：5%アクセント予算、抽象形容詞禁止、日本語 `<html lang="ja">`・ウェイト `600〜700`・`italic` 禁止・`line-break: strict`（※未再取得）。
   - **Google Gemini DemoLab** `gemini-frontend-design`（2026-11-10/24、`https://github.com/google-gemini/demolab/blob/main/skills/gemini-frontend-design/SKILL.md`、第三者検証 2026-12-02 / 12-12）：最大2書体・`tabular-nums`・文字サイズ3〜4段ロック・管理画面Hero禁止（※Google README記載の選好率元データは非公開のため未確認・不採用）。
   - **Emil Kowalski** `emilkowalski/skills`（`https://github.com/emilkowalski/skills`, 2026-11-25〜12-14）、**`oil-oil/oil-ui`**（`v0.35.4`, `https://github.com/oil-oil/oil-ui`, 2026-12-14 ※外部 `ui.oiloil.org` 詳細表は未閲覧）、**Base44 JP**（2026-12-08, `https://note.com/base44/n/nf52b4effb23b`）、**bodybeat**（2026-12-05, `https://note.com/bodybeat/n/n052cf269e1d5`）：高頻度操作 `0ms` 無アニメ原則、割り込み安全性、極端データ破壊テスト、確定小改修の早期終了、ブラウザ未検証時の正直申告、日本語行長 `35〜45字` と不自然体言止め排除。

---

## 4. ローカル環境スキル（`design-taste-frontend` / `astryx`）およびデスクトップ実戦検収との整合記録

- **`design-taste-frontend`**（`~/.codex/skills/design-taste-frontend/SKILL.md`）：LP・ポートフォリオ・マーケティング画面専用であり、高密度ダッシュボード・管理画面・データテーブル・多段ウィザード・エディタ・ネイティブモバイル・リアルタイム業務UIを対象外（Out of scope）と定義している。`app-ui-craft` v2 はその相補スキルとして相互境界を完全に維持した。
- **`astryx`**（`@astryxdesign`）：新規 React Web アプリ（分岐C）および導入済み環境（分岐A）では Astryx のテンプレート・部品・トークン基盤を最優先し、異種UIライブラリの混在を禁じるルールを継承した。
- **Windows / Python Tkinter 実戦知見（2026-12-14〜12-15 ローカル動画進行管理ツール検収）**：
  - 業務状態で引き算をやりすぎて識別ラベルや色相分離を消すと見落とし事故が起きるため、「低〜中彩度の色相分離＋省略しない識別ラベル＋非ピル構造（トラック/固定列）」へ定式化した。
  - `Yu Gothic UI` の Regular 以外のウェイトで半角数字がプロポーショナル幅になるトラップ（原稿の「Semibold だけ」は下の実測で訂正）、自前大角丸描画の四隅AAジャギーと `ttk` 部品分裂、Win32 ウィジェット破棄 45ms/個コスト、子要素除去後の親 `Frame` 残留高さによる空白バグ、`PrintWindow` 非対応による実画面キャプチャ必須、およびデスクトップ3条件（既定／最小 `minsize`／高DPI）検証を本スキル v2 の標準規約として組み込んだ。
- **Windows のフォント実測（2026-12-15）**：`C:\Windows\Fonts` の `YuGothM.ttc` / `YuGothB.ttc` を Pillow で 100px にして半角数字の送り幅を測ると、`Yu Gothic UI` Regular は全数字 54px で等幅、Bold と Semibold は「1」40px・「4」58px・「7」54px・他 56px でプロポーショナル、Light と Semilight もプロポーショナルだった。`Yu Gothic`（UI なし）の Medium と Bold は等幅。Tk の `font.measure` でも `("Yu Gothic UI", 40, "bold")` の「0・1・4・7」は 29・21・31・28px、`"normal"` は全て 29px だった。v2 原稿の「Regular / Bold は等幅、Semibold だけ非等幅」は誤りとして直した。

---

## 5. 5 者協議（2026-12-15）と v2 で採った決定

原稿の作成後、採否の方式を 5 系統で協議した。意見書はローカルに保存されており、本パッケージの決定はその合意に従う。

| 系統 | 記録 | 主な指摘と採否 |
| :--- | :--- | :--- |
| GPT-6.3 Astra | `v2_council/astra63_opinion.md` | 総合点と一律合格点の廃止（採用）。M6 の `1 − (Nx + Ny) / 2M` は縦一列でも 3 行 0.33・10 行 0.45 と揺れる（採用：主要レール比へ）。顕著性の窓端・ゼロ分散チャネルの偽ピーク（採用：外周 2px の置換と端 3% の減衰、ゼロ分散チャネルは v1 から除外済み）。マスクは黒塗りせず原画で検出して近傍ごと除く（採用）。ROI は面積比と捕捉率を併記し注視率と呼ばない（採用）。画像由来の APCA で WCAG 適合を出さない（採用：粗い下限として扱い、要素別の確認を別に求める） |
| MCP GPT | `v2_council/v2_reference_calibration_council_gpt_…_回答.md` | 名作 UI の値に合わせない、前後比較＋DNA を骨格に参照帯は警報の校正に（採用）。役割マスク（chrome / data / media / signal）と役割別の彩度（一部採用：`--mask` によるクロームの分離まで。役割別の集計は未実装）。`calibrate` サブコマンドと参照帯 JSON（未実装：名作 UI の採寸が未実施のため） |
| MCP Carbon | `v2_council/v2_reference_calibration_council_neon_…_回答.md` | 枠線を消した淡色塗りピルに Canny が盲目（採用：色差の平坦面クラスタによるピル・スープ検出）。`overall_score` 廃止と赤信号ゼロでの即通過（採用）。修正は最大 1〜2 回（採用）。ROI は DOM から取り目測しない（採用）。DPR の論理画素正規化、`--allowed-hues`、P10〜P90 の名作帯（未実装：現要件外か採寸が前提） |
| Opus 実測 | `v2_build/calibration_report.md` | v1 ツールで `after_live_preview.png` が総合 100 点 PASS になった実測（総合点廃止の根拠）。NumPy と Pillow だけでの実装と 4 枚の較正 |
| Grok X | 第 2 節の 2 レポート | 実務での Squint Test・APCA・クラッター検査の一次投稿と、統合ツールの先行投稿が無いこと |

協議意見書が引用した外部資料で、本パッケージの作成時に再取得していないもの：W3C WCAG 2.2（`https://www.w3.org/TR/WCAG22/`、1.4.3 コントラスト最低限・2.5.8 ターゲットサイズ最低限）と Understanding 1.4.3（`https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html`）、WCAG 3.0 草案（`https://www.w3.org/TR/wcag3/`）、Putkonen ら「Understanding visual search in graphical user interfaces」（Aalto、`https://acris.aalto.fi/ws/portalfiles/portal/177471983/Understanding_visual_search_in_graphical_user_interfaces.pdf`、自由観察と目標探索で注視の偏りが違う）、Linear「How we redesigned the Linear UI (part II)」（2024-03-28、`https://linear.app/now/how-we-redesigned-the-linear-ui`）、Rosenholtz ら（2007）の PubMed・著者実装の頁。

---

## 6. v2 ツールの検証記録（2026-12-15〜16）

- **自動テスト**：`v2_build/test_ui_vision_audit.py` 95 件が、システム Python 3.10.7（NumPy 2.2.6、Pillow 12.0.0）と別プロジェクトの `.venv`（Python 3.12.10、NumPy 2.5.4、Pillow 13.0.0、SciPy・OpenCV なし）の両方で全件合格（`-W error::DeprecationWarning`）。内訳は数式の検算、総合点が JSON に無いこと、白・黒・ノイズ・巨大黒箱の 5 種×5 プロファイルが失格になること、枠付きピルと枠を消したピルがどちらもピル・スープになること（Goodhart 対策）、連続トラックと進捗バーの溝をピルにしないこと、縦一列の整列が 3 行でも 10 行でも 1.0 になること、上端の暗い帯で v1 が角に出していた偽の視線ピークが出ないこと、写真を `--mask` すると彩度が写真なしの値に戻り新しい罫線を作らないこと、ROI を広げても濃縮度が上がらないこと、`--before` の改善・悪化・状態色消失の判定、`--reference` が判定を変えないこと、CLI の終了コード、極端な画像サイズ、実画面 4 枚の判定。
- **実画面での判定（`--profile dense-ops`）**：before は `border_overload` で FAIL、restored_mock は `chroma_neon_overload` で FAIL、v1 で総合 100 点 PASS だった after_live_preview と after_mock_all_cards は `pill_soup`（塊 5 と 7、最大 13 個）で WARN。2 つの Python で JSON の値は完全に一致した。
- **速度**：882×852 で解析 0.9〜1.0 秒、882×1372 で約 1.6 秒。

---

## 7. v3（2026-12-16）認知負荷・情報設計の出典（`references/cognitive-load-ia.md` の根拠）

### 7.1 検証区分

- 下の 7.2〜7.4 は、MCP `web-consult` の ChatGPT High による調査回答（2026-12-16、ローカル保存：`v3_cognitive_load/cognitive_load_ui_theory_designer_perspective_gpt_…_回答.md`）が公開ウェブ上の原典・公式資料・本人の記事を確認したと記録したもの。書籍は著者・所蔵機関の公開書誌での確認で、全文の読了ではない。v3 の統合執筆時に Opus は原典を再取得していない。
- R01〜R10 の分類と情報契約の書式は上記回答の設計提案を採用したもので、利用者実験で効果を実証したものではない（「認知負荷スロップ」は便宜的な呼び名）。
- 7.5 の X ポストは 2026-12-16 の Grok X 検索（`fxtwitter_verified`）による。

### 7.2 学術研究・認知心理学・情報設計

1. **Sweller, J., van Merriënboer, J. J. G., & Paas, F. (2019).** "Cognitive Architecture and Instructional Design: 20 Years Later." *Educational Psychology Review*, 31, 261–292. DOI: `10.1007/s10648-019-09465-5`
   - **採用箇所**：内在的・外在的負荷の区別、冗長性効果（Chandler & Sweller の自己完結図＋同内容文の実験）、分割注意効果。germane を加算する独立負荷としない 2019 年の再整理に従う。
2. **Paas, F., & Sweller, J. (2020).** "Cognitive-Load Theory: Methods to Manage Working Memory Load in the Learning of Complex Tasks." *Current Directions in Psychological Science*. DOI: `10.1177/0963721420922183`
3. **Tufte, E. R. (1983; 2nd ed. 2001).** *The Visual Display of Quantitative Information.* Graphics Press.（著者公式 `https://www.edwardtufte.com/book/the-visual-display-of-quantitative-information/`、章構成 `https://www.si.edu/object/siris_sil_851589`）
   - **採用箇所**：Data-Ink Ratio と冗長なデータインクの削除。画素比率の最適化規則としては使わない。
4. **Nielsen, J.** "10 Usability Heuristics for User Interface Design"（#1・#5・#6・#8）`https://www.nngroup.com/articles/ten-usability-heuristics/` / "Progressive Disclosure"（2006）`https://www.nngroup.com/articles/progressive-disclosure/` / NN/g "Information Scent" `https://www.nngroup.com/articles/information-scent/` / "F-Shaped Pattern of Reading"（2017）`https://www.nngroup.com/articles/f-shaped-pattern-reading-web-content/` / "The Layer-Cake Pattern of Scanning"（2019）`https://www.nngroup.com/articles/layer-cake-pattern-scanning/`
5. **Pirolli, P., & Card, S. (1999).** "Information foraging." *Psychological Review*, 106(4), 643–675. DOI: `10.1037/0033-295X.106.4.643`
6. **Norman, D. (2013).** *The Design of Everyday Things, Revised and Expanded Edition*（`https://jnd.org/preface-design-of-everyday-things-revised-edition/`）/ **Norman, D. (2008).** "Signifiers, not affordances." *Interactions*, ACM（`https://jnd.org/signifiers-not-affordances/`）
   - **採用箇所**：固定の章列・濃い一色の「次に開く章」・対応する操作の組で対象を伝える（説明文を足さない）。選択と次の推奨を同じ表現にしない。
7. **W3C (2023).** WCAG 2.2 Understanding SC 1.4.1 Use of Color. `https://www.w3.org/WAI/WCAG22/Understanding/use-of-color`
   - **採用箇所**：色と記号の併用は有用な重複（例外 3・4）。状態語を全セルに反復する規定ではない。

### 7.3 デザイナーの実務・公式ガイドライン

- **Apple Human Interface Guidelines**：Design principles `https://developer.apple.com/design/human-interface-guidelines/design-principles/`、Writing `…/writing`、Buttons `…/buttons`、Labels `…/labels`（簡潔な語・行為を表すボタン・理解できる文脈）。
- **Saarinen, K., Gillet, Y.-E., Cascino, R., & Eldh, A. (2024).** "How we redesigned the Linear UI (part II)." `https://linear.app/now/how-we-redesigned-the-linear-ui` / Linear Method "Manage design projects" `https://linear.app/method/manage-design-projects`・"Build with users" `https://linear.app/method/build-with-users`
- **Rams, D.** "Ten principles for good design"（Vitsœ 公式）`https://www.vitsoe.com/us/about/good-design`
- **Zhuo, J.** Intercom インタビュー `https://www.intercom.com/blog/podcasts/podcast-julie-zhuo-on-product-design`（原則はチームの優先判断をそろえるため）
- **Hobday, A.** "Visual design"（Quick start）`https://anthonyhobday.com/sideprojects/quickstart/visualdesign` / **Kennedy, E. D.** "7 Rules for Creating Gorgeous UI – Part 2"（2024 更新）`https://www.learnui.design/blog/7-rules-for-creating-gorgeous-ui-part-2.html` / **Freiberg, R. (2023).** "Invisible Details of Interaction Design" `https://rauno.me/craft/interaction-design`
  - 視覚階層の実務知見であり、CLT の実験的根拠と同列に扱わない。Freiberg は冗長ラベル禁止を提唱した資料ではない（操作の細部の観察として参照）。

### 7.4 LLM の書式・長さの偏り（UI 生成の原因を直接実証する資料ではない）

- "From Lists to Emojis: How Format Bias Affects Model Alignment", ACL 2025. `https://aclanthology.org/2025.acl-long.1308/`
- "Beyond Excess and Deficiency: Adaptive Length Bias Mitigation in Reward Models for RLHF", Findings of NAACL 2025. `https://aclanthology.org/2025.findings-naacl.169/`
- 採否：これらから「UI 生成でも同じ理由で冗長になる」とは断定しない。v3 は原因の推定ではなく、表示しないものを情報契約で確定する方式を採る。

### 7.5 Grok X 検証済み一次ポスト（2026-12-16 実行、`practitioner_knowhow`、2026-11-01〜12-16、ja/en）

（実務家ポストの一次調査メモより要約）

- **`@UnscriptApp`（2026-12-07 11:22 UTC）**：`https://x.com/UnscriptApp/status/2129899414047408227`
  - *要点*：HN で話題の "LLM UI Smells & How to Avoid Them"（`https://gist.github.com/birep/bb865b2799d3f86d55fde62d7911afbb`）の診断を紹介。静的な要素に点滅する `LIVE` バッジ、プロンプトや構成の画面への漏れ（context leakage）などを、状態伝達に寄与しない装飾として削る。
- **`@jonathonvargas`（2026-12-08 22:20 UTC、参考枠）**：`https://x.com/jonathonvargas/status/2130427216915796477`
  - *要点*：同 gist の "If a design choice only exists to announce that the creator knew how to make it, delete it." を引き、LLM 以前からの原則だと指摘（`R03`・`R07` の判断基準と一致）。
- **`@ehsangazar`（2026-12-10 20:15 UTC、参考枠）**：`https://x.com/ehsangazar/status/2131120678770213364`
  - *要点*：AI が作った UI は依頼文の内容を見出しに漏らすことがあり、gist を 1 画面の監査に使う運用（`R07` 先回り説明）。
- **`@RKela`（2026-12-15 04:23 UTC）**：`https://x.com/RKela/status/2132693022567805204`（第 2.1 節で既出）
  - *要点*：58 パターンの中にカードの左・上端の 3〜4px カラーストライプ、Over-boxing。単独では人の作にも現れ、理由なく複数が重なることが AI らしさだと述べる（左帯を「独立した意味があるときだけ」とする v3 の規定の実務側の裏付け）。
- **負の所見**：業務ツールで「件数の二重表示・対象番号の連呼・左帯＋状態語の三重強調・全セルの状態語反復・選択カテゴリ名の反復」を設計者が具体的に削った一次ポストは、期間内に見つからなかった（Grok の報告）。削りすぎによるアクセシビリティ・誤操作の限界を論じた投稿も無かった。これらは v3 では WCAG 1.4.1 と Nielsen #5 に基づいて規定した。
- gist 本文と Simon Willison の解説（`https://simonwillison.net/2026/Dec/7/llm-ui-smells/`）は未取得（X 投稿の要約経由の参照）。

### 7.6 v3 で直した自己矛盾

- `SKILL.md` §3.2 記入例と §4.2 原則 2・Tier 1、`references/non-card-and-signals.md` §2.2 と NG→OK コード例・変換表・モバイル Row、`references/theme-archetypes.md` の ARCH-01・02・03・06 と比較表、`references/vision-audit-guide.md` の警告表（`pill_soup`）と修正対応表（`pill_soup`・`chroma_hi_pct`）、`scripts/ui_vision_audit.py` の助言文（`pill_soup_clusters`・`chroma_hi_pct`・`filled_pill_density_mpx`）が、通常行への左 2〜3px 帯や `★確認 12章 · 先頭 S02` 型の件数サマリの常設を勧めていた。v3 で、左帯は選択・フォーカス・`role="alert"` の異常ブロックなど独立した意味を持つときだけ、件数サマリは全章が見えないときなど §2.1 の例外に当たるときだけに改めた（指標の定義は変えていないので `TOOL_VERSION` は 2.1.1 のまま）。

---

## 8. v4（2026-12-16）造形クラフト・プロポーションの出典（`references/proportions-and-craft.md` の根拠）

### 8.1 検証区分

- 一次確認：ChatGPT High（Web 版）が公式サイト・公式ソースを取得して確かめた値だけを規定の数値に使った。M3 の仕様ページ（`m3.material.io`）は JavaScript 必須で仕様図を読めず、同じ値を AndroidX Compose Material3 の公式ソースと API 資料で確認した。
- 補完：Gemini Carbon（Web 版）の調査は構成と論点の補完に使い、一次確認と食い違う値・未照合の値（Primer のサイズ別の上下余白、「横の余白は縦の 2 倍」などの普遍比率、Refactoring UI の書籍例）は採らなかった。

### 8.2 公式デザインシステム・プラットフォーム

- **AndroidX Compose Material3（Google 公式）**
  - `ButtonDefaults`（MinWidth 58dp・MinHeight 40dp・ContentPadding 24/8dp・TextButtonContentPadding 12/8dp）：`https://android.googlesource.com/platform/frameworks/support/+/c31a9d2b59c26db78677d8d5f6abfe72d6a249b7/compose/material3/material3/src/commonMain/kotlin/androidx/compose/material3/Button.kt`
  - FilledButtonTokens の変更履歴（高さ 40dp・CornerFull）：`https://android.googlesource.com/platform/frameworks/support/+/b938e956bf69813b8ea5d044523af0968d39cb28%5E%21/`
  - IconButtonTokens（状態レイヤー 40dp）：`https://android.googlesource.com/platform/frameworks/support/+/09ce45acb12b97453dae2852c8ab98372b54de4e/compose/material3/material3/src/commonMain/kotlin/androidx/compose/material3/tokens/IconButtonTokens.kt` / IconButton API（タッチターゲット 48×48dp）：`https://developer.android.com/reference/kotlin/androidx/compose/material3/IconButton.composable`
  - SegmentedButton：`https://android.googlesource.com/platform/frameworks/support/+/bfecafdc169b12e2839b920a90617ed7be02b061/compose/material3/material3/src/commonMain/kotlin/androidx/compose/material3/SegmentedButton.kt` / OutlinedSegmentedButtonTokens（高さ 40dp・枠 1dp）：`https://android.googlesource.com/platform/frameworks/support/+/bacd394bc5be186756fbef533089f6bed368a526/compose/material3/material3/src/commonMain/kotlin/androidx/compose/material3/tokens/OutlinedSegmentedButtonTokens.kt`
  - ListTokens（1/2/3 行 56/72/88dp）：`https://raw.githubusercontent.com/androidx/androidx/androidx-main/compose/material3/material3/src/commonMain/kotlin/androidx/compose/material3/tokens/ListTokens.kt` / ListItem：`https://android.googlesource.com/platform/frameworks/support/+/c56776e9c22de0f9db99f9ed73bdf6c4305f4c2f/compose/material3/material3/src/commonMain/kotlin/androidx/compose/material3/ListItem.kt`
  - M3 仕様ページ（取得はできたが仕様図は JS 必須で未読）：`https://m3.material.io/components/buttons/specs`・`https://m3.material.io/components/icon-buttons/specs`・`https://m3.material.io/components/segmented-buttons/specs`・`https://m3.material.io/components/lists/specs`
- **Apple Human Interface Guidelines**
  - Buttons（ヒット領域 44×44pt・隣接ボタンの大きさの統一）：`https://developer.apple.com/design/human-interface-guidelines/buttons` / square buttons の記載を含む版：`https://developer.apple.com/design/human-interface-guidelines/buttons?changes=latest_1`
  - Accessibility（iOS 推奨 44×44pt・最小 28×28pt）：`https://developer.apple.com/design/human-interface-guidelines/accessibility`
  - Lists and tables：`https://developer.apple.com/design/human-interface-guidelines/lists-and-tables` / Layout：`https://developer.apple.com/design/human-interface-guidelines/layout` / Playing video：`https://developer.apple.com/design/human-interface-guidelines/playing-video`
  - 同心角丸：WWDC23 “Design for spatial user interfaces”（6:55 付近）`https://developer.apple.com/videos/play/wwdc2023/10076/` / SwiftUI concentric corner style `https://developer.apple.com/documentation/swiftui/edge/corner/style/concentric`
- **GitHub Primer**：Size（`control-medium-size` 2rem・水平余白 0.75rem）`https://primer.style/product/primitives/size/` / Button `https://primer.style/product/components/button/` / IconButton `https://primer.style/product/components/icon-button/`
- **Microsoft Fluent 2**：Button Usage（主操作 1 つ・Split / Menu button）`https://fluent2.microsoft.design/components/web/react/core/button/usage` / React Button のスタイル（`minWidth: 96px`）`https://github.com/microsoft/fluentui/blob/master/packages/react-components/react-button/library/src/components/Button/useButtonStyles.styles.ts`
- **Shopify Polaris**（現行の実寸は未確認。余白をトークンで統一する方針のみ）：`https://shopify.dev/docs/api/polaris` / 旧 React 版の余白トークン資料 `https://github.com/Shopify/polaris-react-archive/blob/main/polaris.shopify.com/content/design/layout/layout-tokens.mdx`

### 8.3 デザイナーの実務知見（規定の数値には使わない）

- **Hobday, A.** "Visual design rules you can safely follow every time"（入れ子の角の例：外 30px・間隔 20px・内 10px）`https://anthonyhobday.com/sideprojects/saferules/` / "Quick start guide: Layout" `https://anthonyhobday.com/sideprojects/quickstart/layout`
- **Wathan, A. & Schoger, S.** *Refactoring UI* `https://refactoringui.com/`（書籍本文の余白の例は未照合）
- **Kennedy, E. D.** "7 Rules for Creating Gorgeous UI" Part 1 `https://medium.com/@erikdkennedy/7-rules-for-creating-gorgeous-ui-part-1-559d4e805cda`
- **Freiberg, R.** "What will you ship?" `https://rauno.me/craft/vercel`
- **Rams, D.** "Ten principles for good design" `https://www.vitsoe.com/us/about/good-design`
- 採否：C01〜C07 は上の考え方を UI の検収に変換した本スキル独自の分類で、著者が提唱した分類ではない。

### 8.4 有名アプリの公式操作説明（行高・件数の実測ではない）

- GitHub Mobile `https://docs.github.com/en/get-started/using-github/github-mobile` / Linear Inbox `https://linear.app/docs/inbox` / Gmail Android `https://support.google.com/mail/answer/6576?co=GENIE.Platform%3DAndroid` / YouTube の再生速度 `https://support.google.com/youtube/answer/7509567?co=GENIE.Platform%3DAndroid` / Apple Podcasts `https://support.apple.com/guide/iphone/play-podcasts-on-iphone-iph3a22707a5/ios`
- 採否：一覧の判断対象を選ぶ面と作業面を分ける、速度は独立したメニュー、時間移動は左右の対称な 1 組、の構造だけを参照した。同一端末での行高・完全表示件数の実測は未実施。

### 8.5 v4 で直した記述

- `SKILL.md` §5 のモバイルの「タップ領域は 44×44pt/dp 以上」を「iOS 推奨 44pt / Android 48dp（可視面とタッチ領域は分離して設計する）」に改めた（pt と dp を同じ値として扱わない）。
- `scripts/ui_vision_audit.py` の判定ロジックは変えていない（`TOOL_VERSION` 2.1.1 のまま）。造形の判定は契約・UI ツリー・目視の `CRAFT_REVIEW` で行う。

---

## 9. v5（2026-12-16）日本語の字形保証と細部のマイクロクラフトの出典（`references/japanese-typography-cjk.md`・`references/micro-craft-checklist.md` の根拠）

### 9.1 検証区分と採らなかった値

- 調査レポート 6 本（ローカル保存：`v5_typography_cjk/`・`v5_micro_craft/` の `_回答.md`）。ChatGPT High（Web 版）の 3 本が公式サイト・公式ソース・公開配布物を確認したと記録した値を【一次】に使った。Gemini（Web 版。ファイル名は neon）の 3 本は構成と論点の補完に使い、一次確認と食い違う値・未照合の値は規定にしなかった。統合時に Opus は原典を再取得していない。
- 採らなかった・訂正した値：
  - 「Noto Sans JP は `tnum` に対応」（Gemini 稿）→ Google Fonts 配布の `NotoSansJP[wght].ttf` の GSUB に `tnum` は無い（9.5 の実測）。数字は同じウェイトの中で既定から等幅。
  - 「Android 17 QPR1／QPR2 で地域サブタグから地域の漢字を推定する」（Gemini 稿）→ 未確認のため不採用。
  - Primer のサイズ別の上下・左右の余白の表、「アイコン側の余白を 25〜33% 削る」「単位は 75〜85%」「横の余白は縦の 2〜3 倍」などの比率（Gemini 稿）→ 一次の照合が無いので規定の数値にせず、必要な所だけ [経験則] と明記した。
  - デジタル庁デザインシステム（DADS）の行間の区分（Dense・Std 等の数値）→ 両稿が参照するが本統合で原典を確かめていないので、用途別の行送りは開始値の目安として書き、DADS の規定値としては書かない。
- Grok X の実務家の知見 2 件（`@maxdanilovdsgn` のセグメントの同心角丸 内 7・余白 2・外 9、`@Riyvir` による `@LunagraphHQ` のサイドバーの 32px の行・24px のボタン・間 4px で幾何の 6−4=2px ではなく 4px を選んだ例）は、事前の X 調査の要約として受け取ったもので、投稿の原文・URL・日時は本統合時に確認していない。
- 外部 AI による納品前のレビューは監督側が行う前提で、本統合では実施していない。

### 9.2 CJK の字形・日本語タイポグラフィ（ChatGPT 稿が確認した一次資料）

- Unicode FAQ：`https://www.unicode.org/faq/han_cjk.html`・`https://www.unicode.org/faq/font_keyboard.html`・`https://www.unicode.org/faq/vs.html` / Adobe LOCL Test `https://github.com/adobe-fonts/locl-test/`
- Android：Compose `TextStyle` `https://developer.android.com/reference/kotlin/androidx/compose/ui/text/TextStyle` / `LocaleList` `https://developer.android.com/reference/kotlin/androidx/compose/ui/text/intl/LocaleList` / AOSP Android 11 `fonts.xml` `https://android.googlesource.com/platform/frameworks/base/+/refs/tags/android-cts-11.0_r8/data/fonts/fonts.xml` / Minikin `FontCollection.cpp` `https://android.googlesource.com/platform/frameworks/minikin/+/refs/heads/main/libs/minikin/FontCollection.cpp` / フォントのカスタマイズ `https://source.android.com/docs/core/fonts/custom-font-fallback` / アプリ単位の言語 `https://developer.android.com/guide/topics/resources/app-languages` / Compose のフォント `https://developer.android.com/develop/ui/compose/text/fonts` / `FontVariation` `https://developer.android.com/reference/kotlin/androidx/compose/ui/text/font/FontVariation` / APK Analyzer `https://developer.android.com/studio/debug/apk-analyzer` / `TextRunShaper`・`PositionedGlyphs`（API 31 以上の描画フォントの確認）
- 書体の配布：Google Fonts `ofl/notosansjp`（`https://github.com/google/fonts/blob/main/ofl/notosansjp/METADATA.pb`、OFL・wght 100–900）/ Noto CJK `https://github.com/notofonts/noto-cjk/blob/main/Sans/README.md` / BIZ UD Gothic `https://github.com/googlefonts/morisawa-biz-ud-gothic` / IBM Plex `https://github.com/IBM/plex` / 源ノ角ゴシック `https://github.com/adobe-fonts/source-han-sans`
- Web / Windows：W3C CSS Fonts 4 `https://www.w3.org/TR/css-fonts-4/` / Windows 11 のフォント一覧 `https://learn.microsoft.com/en-us/typography/fonts/windows_11_font_list` / Yu Gothic `https://learn.microsoft.com/ja-jp/typography/font-list/yu-gothic` / WebView2 のローカルの内容 `https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/working-with-local-content` / CDP `CSS.getPlatformFontsForNode` `https://chromedevtools.github.io/devtools-protocol/tot/CSS/#method-getPlatformFontsForNode`
- 組版・ガイドライン：W3C JLREQ `https://www.w3.org/TR/jlreq/` / WCAG 2.2 Understanding 1.4.12 `https://www.w3.org/WAI/WCAG22/Understanding/text-spacing.html` / OpenType 機能 `https://learn.microsoft.com/en-us/typography/opentype/spec/features_pt` / Apple HIG Typography `https://developer.apple.com/design/human-interface-guidelines/typography` / Fluent 2 Typography `https://fluent2.microsoft.design/typography/` / モリサワ UD の研究 `https://www.morisawa.co.jp/fonts/udfont/study/`

### 9.3 細部のマイクロクラフト（ChatGPT 稿が確認した一次資料）

- タッチ領域：Compose `minimumInteractiveComponentSize` `https://developer.android.com/reference/kotlin/androidx/compose/material3/minimumInteractiveComponentSize.modifier`・Accessibility API defaults `https://developer.android.com/develop/ui/compose/accessibility/api-defaults` / Android の 48dp `https://developer.android.com/guide/topics/ui/accessibility/apps` / Apple HIG Buttons・Accessibility / WCAG 2.2（1.4.3・1.4.11・1.4.12・2.5.5・2.5.7・2.5.8）`https://www.w3.org/TR/WCAG22/` / DADS ボタン（44 CSS px）`https://design.digital.go.jp/dads/components/button/usage/`
- 選択と部品：Apple HIG Segmented controls `https://developer.apple.com/design/human-interface-guidelines/segmented-controls` / Compose Segmented button `https://developer.android.com/develop/ui/compose/components/segmented-button` / MDC Android `Chip.md`・`ToggleButtonGroup.md`・`CommonButton.md`・`button/res/values/dimens.xml`（`https://github.com/material-components/material-components-android`）/ AndroidX `Button.kt`（`ButtonDefaults`）/ Apple HIG Sliders / Compose `Slider` `https://developer.android.com/reference/kotlin/androidx/compose/material3/Slider.composable` / APG Slider・Dialog
- 枠・角丸・影：W3C CSS Backgrounds and Borders 3 `https://www.w3.org/TR/css-backgrounds-3/` / SwiftUI `concentricCornerRadii(in:)` / Primer Theme Reference・Color usage・Label（`https://primer.style/`）/ Fluent 2 Badge・Layout（`https://fluent2.microsoft.design/`）
- シート：AndroidX Material3 `SheetBottomTokens.kt`（コミット `bacd394b…`、32×4dp・CornerExtraLargeTop）/ `SheetDefaults.kt`（コミット `4cdf2d35…`、DragHandleVerticalPadding 22dp）/ `ShapeTokens.kt`（28dp）/ `ModalBottomSheet` API / Apple HIG Sheets・`PresentationDetent`
- 文字・整列：CSS Fonts 4 の `font-variant-numeric` / CSS Text 3 / CSS Overflow 3 / Compose の `alignByBaseline`・Style paragraph（`includeFontPadding`・`LineHeightStyle`）/ DADS タイポグラフィ・余白
- 実務者（規定の数値にはしない）：Hobday, A. "Visual design rules you can safely follow every time"・"Every visual design concept"・"Quick start guide"（`https://anthonyhobday.com/sideprojects/`）/ Kowalski, E. "7 Practical Animation Tips"（押下の `scale(0.97)`）`https://emilkowal.ski/ui/7-practical-animation-tips` / Lucide design principles（24 キャンバス・線 2px）`https://lucide.dev/contribute/icons/design-principles`

### 9.4 ローカルの実測（2026-12-16）

- **書体ファイル**（fontTools 4.61.0）：`NotoSansJP[wght].ttf` は 9,589,900 バイト・Git blob `cdd8f083c1f5928ff3361f8cda4d3fc9462cbe89`（ChatGPT 稿の記録と一致）・SHA-256 `c2f3b4d4…`。可変軸 `wght` 100〜900・既定値 100。GSUB の機能は `aalt ccmp dlig fwid hist hwid jp78 jp83 jp90 liga locl nlck pwid ruby vert vrt2`（`tnum` なし）。数字の送り幅は 400：555、500：570、600：580、700：590（各ウェイトの中で 0〜9 が同じ）。`:` と `.` は 400 で 278、`U+00B7` は 561、`U+2026` と `U+FF1F` は 1000。hhea は 1160／−288。
- **字形の実証**（自作 Android 検収アプリ、英語ロケール Android AVD・API 34・`en_US`・1080×1920・420dpi）：参照に Noto Sans SC 可変 TTF（Google Fonts、17,772,300 バイト、SHA-256 `a3041811…`。比較の参照だけでアプリには入れていない）を使い、画面の漢字を SC と JP で描いた不一致率は 編 0.62・齢 0.51・比 0.49・極 0.47・窓 0.45・社 0.41・残 0.40・続 0.39・細 0.37・認 0.36・済 0.35（全体の中央値 0.08）。実機の字を 1 字ずつ切り出した IoU で、SC と JP の差が出る字は v4＝SC 7/7、v5＝JP 8/8（同形・切り出しの失敗は除外）。
- **和文の太字の幅**：Edge（ヘッドレス）で `Yu Gothic UI` の 500→600 の切り替えを和文だけのラベル（すべて・Web基盤・分析基盤・控え台帳・完了履歴）で測り、幅の差は 0。この条件に限った結果で、書体ファイルの `hmtx` では「すべて」が Regular 4870・Semibold 4991（2048 単位/em）と異なる（2026-12-16 再測。`japanese-typography-cjk.md` §3）。
- **容量**：同梱した書体は APK の中で deflate 5,852,098 バイト。デバッグ APK 全体は 34,014,435 → 40,591,083 バイト（差分ビルド。dex の分割と ZIP の差を含む）。
- **Compose**：UI 1.7.8（BOM 2025.02.00）で `Font(resId, weight, variationSettings)` は `@ExperimentalTextApi`。AVD で 400 と 600 の描き分けを確かめた。

### 9.5 v5 で直した記述

- `references/non-card-and-signals.md` §3.1：`<html lang="ja">` と `font-synthesis-style: none` で「中華フォント字形フォールバックを遮断」としていた記述を、`lang` は手がかり・`font-synthesis-style` は偽イタリックの遮断で、字形の保証は `japanese-typography-cjk.md` に従う、に改めた。
- `references/proportions-and-craft.md` §4 の記入例と §7：速度のひな形を 5×2 の枠から薄い溝のセグメント 2 段（v5）へ更新した。
- `scripts/ui_vision_audit.py` は変更していない（`TOOL_VERSION` 2.1.1、SHA-256 `6b2147b3…` のまま）。
