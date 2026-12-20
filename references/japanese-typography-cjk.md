# 日本語 UI のタイポグラフィと CJK 字形保証（中華フォント混入の根絶）

`SKILL.md` §3.2（憲章の 6）・§4.3（日本語組版）・§5（実装）・§6.5（`JP_FONT_REVIEW`）から参照する。
英語ロケールの端末・海外 OS・ユーザーのフォント設定で日本語の漢字が簡体字（SC）の字形で描かれる「中華フォント」を、設計・実装・検収の三段で止めるための規定と、用途別の日本語タイポグラフィの開始値をまとめる。

区分の表記：
- **【一次】** 公式仕様・AOSP ソース・公式配布物で調査レポート（2026-12-16、ChatGPT High）が確認した事実。本スキルの統合時に原典は再取得していない（出典は `sources-v2-2026-12.md` §9）
- **【実測】** 本スキルの改訂時にローカルで測った値（ファイル・端末・条件を併記）
- **[経験則・要実測]** 設計の開始値。原典がその数値を規定したという意味ではない

---

## 1. 中華フォントが混ざる仕組み

### 1.1 文字コードと字形は別物
- 【一次】Unicode の漢字統合（Han Unification）で、日中韓の多くの漢字は同じコードポイントを共有する。文字列は「日本語である」情報を持たず、どの地域の字形で描くかは書体・言語の指定・OpenType の `locl`・異体字セレクタで決まる。
- 対策は描画側で行う。簡体字への変換・NFKC・漢字の置換で直さない（文字列は変えない）。

### 1.2 Android（Compose）
- 【一次】AOSP（Android 11 の `fonts.xml`）の CJK のフォールバックは `zh-Hans`（NotoSansCJK の TTC index 2）→ `zh-Hant,zh-Bopo`（3）→ `ja`（0）→ `ko`（1）の順に並ぶ。端末のロケールが `en-US` などで地域を決められないと、先に並ぶ簡体字の字形が選ばれることがある。OEM はシステムフォントとフォールバックを変更できる。
- 【一次】Compose の `TextStyle.localeList` を指定しないと、描画環境の既定のロケールが使われる。`FontFamily.SansSerif` / `Default` は日本語の書体ファイルを指す API ではない。
- 【実測】Compose で指定が抜ける 3 つの経路（自作 Android 検収アプリ v4 のコードで確認）：
  1. Material 3 の `Typography` は 15 の役を持つが、7 つだけ上書きして残り 8 つ（display・headline・titleLarge/Small）が既定のまま。
  2. `Text(style = X)` は既定のスタイル（`LocalTextStyle`）を **置き換える**。`TextStyle(fontFeatureSettings = "tnum")` だけの X を渡すと、書体・言語・禁則が剥がれる。
  3. `BasicTextField` の `textStyle` の既定は `TextStyle.Default` で、テーマの既定を継がない。
- 【実測】API 34 の AVD（`en_US`）で、v4（`FontFamily.SansSerif`・言語指定なし）の画面の字は Noto Sans SC の字形に、v5（同梱 JP 書体＋`ja`）の字は JP の字形に一致した（1 字ずつの IoU。SC と JP で形が違う字のうち v4＝SC 7/7、v5＝JP 8/8。方法は §7）。

### 1.3 Web / WebView2
- 【一次】`lang` は文書の言語で、言語別の字形の選択と改行に関わる。`font-family` は順序つきの候補で、**先に並ぶ利用可能な書体がその字を持っていればその字形が使われる**。後ろに日本語書体を書いても、前の書体（欧文に見えて漢字を持つ書体・SC 書体）が漢字を持てばそちらが勝つ。
- 【一次】`font-synthesis-style: none` は偽斜体の制御で、字形のフォールバック対策ではない。
- OS の書体だけのスタック（`Yu Gothic UI` / `Meiryo` など）は OS の言語・追加フォントの有無に依存する。非日本語の Windows まで固定するなら、日本語書体を同梱して第一指定にする。

---

## 2. 対策の強さと保証の範囲

| 方式 | 追加の容量 | 日本語の字形を保証できる範囲 |
| :--- | :--- | :--- |
| 全スタイルに言語 `ja`（OS の書体のまま） | 0 | AOSP に近い端末では改善する。OEM の書体・ユーザーのフォント変更・未収録の字は保証しない（応急処置） |
| `localeConfig` を宣言（対応言語を OS のアプリ別の言語設定に列挙する属性） | 0 | 列挙するだけで、アプリの言語は端末の言語のまま（英語端末なら英語）。言語の設定ではない |
| アプリの言語を `ja` に設定（ユーザーが OS のアプリ別の言語設定で選ぶか、アプリが `LocaleManager.setApplicationLocales`（Android 13 以上）／`AppCompatDelegate.setApplicationLocales`（AppCompat 1.6 以上）で設定） | 0 | リソースの言語。書体の存在・字形は別の問題 |
| ダウンロードフォント（GMS） | 小 | 通信・GMS・初回のオフラインに依存。起動直後からの保証には使えない |
| **日本語書体の同梱（静的・可変）＋全スタイルに `ja`** | 書体による | 同梱した書体が収録する字・アプリが描く面・検証した描画経路の範囲で固定できる（第一候補） |
| 固定文言だけのサブセット | 小 | 台本・題名・人名など動的な文字に不足する。収録の検査とセットでだけ使う |

- 「100% 保証」は、同梱書体の収録字・アプリが描く面・確かめた経路に限る。Custom Tabs・外部ブラウザ・OS の権限画面・IME の候補・外国語の原文・絵文字は対象外として明記する。
- 【実測】Google Fonts の `ofl/notosansjp/NotoSansJP[wght].ttf`（2026-12-16 取得）：9,589,900 バイト、Git blob `cdd8f083…`、可変軸 `wght` 100〜900（**既定値 100＝Thin**）、OFL 1.1。APK の中では deflate で 5,852,098 バイト（元の 61%）。デバッグ APK 全体の増分は 6,576,648 バイト（差分ビルド。dex の分割と ZIP の差を含む）。

---

## 3. Android（Compose）の実装規約

```kotlin
// 上から順に初期化されるので、参照される部品（禁則・言語・書体・土台）を先に置く
val StrictLineBreak = LineBreak.Simple.copy(strictness = LineBreak.Strictness.Strict)
val JaLocale = LocaleList("ja")

@OptIn(ExperimentalTextApi::class) // Compose UI 1.7.8（BOM 2025.02.00）では variationSettings 付きの Font(resId) が実験 API
private fun jaWeight(w: FontWeight) =
    Font(R.font.noto_sans_jp_variable, weight = w, variationSettings = FontVariation.Settings(FontVariation.weight(w.weight)))
val PortalFont = FontFamily(jaWeight(FontWeight.Normal), jaWeight(FontWeight.Medium), jaWeight(FontWeight.SemiBold), jaWeight(FontWeight.Bold))

// 実ウェイトを全部同梱したので太字も斜体も合成しない。直接渡すスタイルは必ずこれから作る
val JaBase = TextStyle(fontFamily = PortalFont, localeList = JaLocale, fontSynthesis = FontSynthesis.None,
    fontStyle = FontStyle.Normal, lineBreak = StrictLineBreak, letterSpacing = 0.sp)
val Tnum = JaBase.copy(fontFeatureSettings = "tnum")            // Text(style = Tnum) でも書体と ja が残る
val Typography15 = Typography().let { t -> Typography(displayLarge = t.displayLarge.merge(JaBase), /* …全 15 の役… */) }
BasicTextField(textStyle = JaBase.copy(fontSize = 17.sp, lineHeight = 26.sp, color = fg), /* … */)
```

- 全経路を洗い出してから直す：`rg -n 'TextStyle\(|SpanStyle\(|BasicText|BasicTextField|LocalTextStyle|Tnum|nativeCanvas|AndroidView|Typeface|Paint\(' app/src`。`SpanStyle` は親の Text の書体・言語を継ぐので、親を直せばよい。Canvas・`AndroidView`・Media3 の字幕は別に扱う。
- 【実測】可変フォントの既定値が Thin なので、ウェイトの指定が効いているかを実機で確かめる（400 と 600 が見分けられること）。
- 【実測】この Noto Sans JP（Google Fonts の可変 TTF）は GSUB に **`tnum` を持たない**。代わりに数字 0〜9 は同じウェイトの中で既定から等幅（400：555、500：570、600：580、700：590／1000em）。`tnum` の指定は効かないが害もない。**更新される数字・選択の切り替えでウェイトを変えない**（ウェイト間で数字の幅が変わる）。コロンとピリオドは数字より狭い（400 で 278）。
- 【実測】和文でも太字で幅が変わる書体がある。同梱の Noto Sans JP は和文の全角字がどのウェイトでも送り幅 1em だが、プロポーショナルな仮名を持つ書体（Windows 11 の `Yu Gothic UI` など）はウェイトで送り幅が変わる（「すべて」の合計は Regular 4870・Semibold 4991／2048 単位/em。`YuGothM.ttc` 面 1・`YuGothB.ttc` 面 2 の `hmtx`）。Edge の特定条件で幅の差が 0 だった測定は一般化しない。和文だけのラベルも安全と決めつけず、対象の書体の `hmtx` か実描画の幅で確かめる。欧文・数字を含むラベルは幅が変わる前提で扱う。
- 【実測】`U+00B7`（·）は Noto Sans JP で 561/1000em と欧文書体より広い。メタの区切り「 · 」は前後の空白込みで約 1em、見える左右の間隔は 12sp で約 5dp。`U+2026`（…）は全角（1000）で天地中央に置かれる。
- 行の高さ：Noto Sans JP の hhea は 1160／−288（1.448em）。役ごとに `lineHeight` を明示して、書体の既定の行高に任せない。

---

## 4. Web / WebView2 の実装規約

- `<html lang="ja">` を必須にする（手がかりであって保証ではない）。外国語の引用は `lang="zh-Hans"` などで分ける。
- 機種横断の固定が必要なら、日本語書体の WOFF2 を同じオリジン（WebView2 は仮想ホストのマッピングかローカルの配布物）から `@font-face` で読み、`font-family` の先頭に置く。CDN に依存しない。欧文書体を先頭に置くときは、その書体が漢字を持たないことを確かめるか、`unicode-range` で欧文の範囲に限る。
- 数字：`font-variant-numeric: tabular-nums` を使い、低水準の `font-feature-settings: "tnum"` は他の機能を上書きするので避ける。`Yu Gothic UI` は Regular 以外で数字が等幅でない（`non-card-and-signals.md` §4.2 の実測）ので、動く数字は Regular か等幅書体（Cascadia Mono / Consolas）にする。
- 字形の確認は `document.fonts.load()` の成否では足りない（読み込みの確認であって字形の証明ではない）。DevTools の Rendered Fonts か、CDP の `CSS.getPlatformFontsForNode` で実際に描いた書体を確かめる。

---

## 5. 用途別の日本語タイポグラフィ

同じ書体のまま、大きさ・行送り・太さ・数字の扱いで用途を分ける（書体を増やさない。最大 2 系統＝日本語 UI 書体＋必要なら等幅）。数値は [経験則・要実測] の開始値で、採用 DS の規定があればそちらを使う。

| 用途 | 大きさ（モバイル / PC） | 行送り | 太さ | 要点 |
| :--- | :--- | :--- | :--- | :--- |
| ① 高密度の一覧・業務ツール | 題名 14〜15sp・メタ 12sp / 13〜14px | 1 行の部品は高さで中央、複数行のセルは 1.3〜1.45 | 本文 400・識別語 500〜600・見出し 600〜700 | 字を小さくして件数を稼がない。題名 SemiBold とメタ Regular＋補助色で差をつける。ボタン・タブ・状態は 1 行固定 |
| ② 台本・長文・エディタ | 15〜17sp / 16〜17px | モバイルの短い行（1 行 20〜24 字）は 1.45〜1.6、PC の長文（35〜45 字）は 1.65〜1.8 | 本文 400。話者・小見出しは 500＋補助色 | 行の頭を見失わない行送り。話者は色と太さの両方で本文と分ける。編集欄も同じ土台（BasicTextField の抜けに注意） |
| ③ 時刻・タイムコード・件数・速度・章番号 | 12〜14sp | 1 行 | 400 か 500 で固定 | 等幅の数字（書体が `tnum` を持たないなら既定の数字が等幅かを測る）＋桁の予約＋右揃え。更新中に太さを変えない |

- 【一次】WCAG 2.2 の 1.4.12（テキストの間隔）は、利用者が間隔を広げても内容と機能を失わないことを求める規定で、全本文の初期の行間を 1.5 にする規定ではない。文字の倍率（Android の 1.3 など）で切れ・重なりがないことを別に確かめる。
- 例（自作 Android 検収アプリ v5）：一覧の題名 15sp/20sp SemiBold・メタ 12sp/16sp、台詞 15sp/23sp（1.53）＋話者 Medium＋muted、編集欄 17sp/26sp（1.53）、時刻・番号・速度は `Tnum`。操作帯の速度・移動幅の表示は 600 で固定、速度・移動幅のセグメントは選んだ段でも 500。今の行の時刻（500→600、「▶」付き）と今の章の番号（400→600）だけは強調で太さを上げる §3 の例外とし、600 の最長を固定幅の欄に先に予約する（時刻のガターは「▶99:59.9」の 4.52em に余裕を足した 5em＋左右 16dp。倍率 1.0 で 76dp、文字の倍率に追従）。

---

## 6. 避ける失敗と直し方

| 失敗 | 直し方 |
| :--- | :--- |
| 言語指定だけ・欧文や SC 書体が先頭のスタック | 日本語書体を同梱・第一指定にして、全経路に `ja`。欧文先頭は `unicode-range` で範囲を限る |
| 偽ボールド・偽斜体 | 実ウェイトを登録し、合成を止める（Compose `FontSynthesis.None`、CSS `font-synthesis: none`）。`italic` は使わない |
| ボタン・タブ・状態ラベルの 2 行割れ | 1 行固定（`maxLines = 1, softWrap = false` / `white-space: nowrap`）。入らなければ語を短くする・幅を可変にする。操作のラベルを省略記号で切らない |
| `Yu Gothic UI` の太字の数字（プロポーショナル） | 動く数字は Regular か等幅書体。太字の数字は等幅書体の Bold |
| `tnum` を書いただけで完了 | 実際の書体とウェイトで 0〜9 の送り幅を測る（Noto Sans JP は `tnum` なしで既定が等幅） |
| 和欧混植の行高・ベースラインのずれ | 和欧一体の書体を優先。混植するなら同じベースラインに置き、`size-adjust` などの補正は実測してから |
| 本文への `palt`・16px 未満の負の字間・極細（≤300）・極太（≥800） | 本文と一覧は既定の送り・字間 0、ウェイトは 400〜700 |
| `word-break: break-all`・字の置換 | `line-break: strict`＋`word-break: normal`、URL など長い連続だけ `overflow-wrap: anywhere`。約物・括弧の字を置き換えない |

---

## 7. 検収：JP_FONT_REVIEW

コードを書いただけで PASS にしない。次を記録する。

```text
=== JP_FONT_REVIEW ===
書体と配布   : [ファイル名・取得元・版／blob・SHA-256・ライセンスの同梱先・APK／配布物の増分]
全経路       : [Typography 15 の役 / 直接渡すスタイル（Tnum 等）/ BasicTextField / SpanStyle / Canvas・AndroidView / ダイアログ・メニュー・入力欄]
字形の実証   : [英語ロケールの実機・AVD で SC と JP の形が違う字を含む語を撮り、SC・JP の参照と並べる（3 倍以上）]
ウェイト     : [400 と 600〜700 が実際に描き分けられているか（可変フォントの既定値に落ちていないか）]
数字         : [ウェイトごとの 0〜9 の送り幅・コロン・桁の予約・更新中の横揺れ]
文字の倍率   : [1.3 などで 2 行割れ・切れ・重なりがないか]
対象外       : [外部ブラウザ・OS の画面・IME・外国語の原文・絵文字など、保証しない面]
判定         : PASS | REVISE | 未検証（理由）
======================
```

- **字の選び方**：画面に出る漢字を Noto Sans SC と Noto Sans JP で描き、画素の不一致率が高い字を使う（例：社・続・済・説・認・連・移・編・齢・窓・極・次）。全体の中央値は小さい（v5 の測定で 0.08）ので、差の出ない字（解・保・動・幅 など）だけで判断しない。
- **判定の方法**（v5 の実例）：実機の各字を 1 字ずつ切り出して二値化し、外接矩形を正規化して、同じ字の SC・JP の描画との IoU を比べる。IoU の差が 0.01 未満の字は「同形」、最大値が 0.5 未満は切り出しの失敗として判定から外す。文字列の一致や OCR は地域の字形の差を見分けられない。
- **合否**：PASS は対象の字・全経路・対象の端末で JP の字形を確かめ、ライセンスと容量の増分を記録したとき。一部のスタイルの抜け・偽ウェイト・数字の揺れ・未収録の字が残れば REVISE。対象の OS・端末を確かめていなければ、その範囲の保証を宣言しない。
