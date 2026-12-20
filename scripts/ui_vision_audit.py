#!/usr/bin/env python3
"""ui_vision_audit.py — 人間の初期視覚モデルに基づく UI 視認性の定量診断ツール（v2）。

依存は NumPy と Pillow だけ（SciPy・OpenCV は使わない）。1 枚のスクリーンショットから M1〜M7 の
19 個の小指標を測り、次の 3 段で判定する。総合点（平均点）は出さない。総合点を上げるための調整は
「枠を消しただけ」の画面を満点と誤認させるため、v2 で廃止した。

1. 絶対失格ゲート（hard_fails）：文字コントラスト下限割れ、多重入れ子枠、構造罫線・枠付き箱の過多、
   クロームの高彩度色・薄色面の過多、白紙化・図地の消失。1 つでも当たれば gate_status=FAIL。
2. 警告（warnings）：淡色塗りピルの反復塊（ピル・スープ）、参考帯から大きく外れた指標、
   主役領域（--roi）に顕著性が集まらない、前後比較（--before）での悪化など。gate_status=WARN。
3. 調査メモ（investigate）：参考帯から少し外れた指標。患部ヒートマップで原因を説明できるときだけ直す。

参考帯（advisory_band）は合否の目標値ではない。帯の中央へ寄せるための調整はしない。
v2.1 で、名作 UI の実測で見つかった指標定義のずれ（暗色の地を薄色面と数える、1px 罫線を文字核に数える、
少数箱の整列 0.0、細いリンク文字や単独のブランド帯を高彩度面と数える、上端のナビ用チップ列をピル塊と数える、
マスクで有効域が細切れになる副作用）を直し、参考帯を名作 UI 19 画面の実測で較正した（CALIBRATION）。
失格線（L_fail / U_fail）は較正した帯から導かない独立のしきい値である。
v2.1.1 で、較正標本のない指標（BAND_N=0、現状は整列）は参考帯から大きく外れても警告にせず（前後比較の退行警告も）、
調査メモにとどめる。

使い方:
    python ui_vision_audit.py after.png --profile dense-ops --out-json a.json --out-sheet a.png
    python ui_vision_audit.py after.png --before before.png --out-compare cmp.png
    python ui_vision_audit.py after.png --reference ref.png --reference-mask 0,120,640,360
    python ui_vision_audit.py feed.png --mask 40,200,320,180 --roi 600,80,240,60

矩形はすべて元画像の画素座標 x,y,w,h（左上原点）。--mask / --roi は複数回指定できる。

終了コード:
    0 = PASS / WARN（計測完了）、2 = FAIL（絶対失格ゲートに該当）、1 = 入力エラー
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, NoReturn, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError

TOOL_VERSION = "2.1.1"

Rect = Tuple[int, int, int, int]  # x, y, w, h

# =============================================================================
# 1. 指標・参考帯・判定規則
# =============================================================================
# 参考帯は (L_fail, L_ideal, U_ideal, U_fail)。[L_ideal, U_ideal] が帯内、その外側が「帯外（調査）」、
# L_fail 以下・U_fail 以上が「大きく外れた（警告または失格）」。L_fail が None の指標は下側を問わない。
Bounds = Tuple[Optional[float], float, float, float]

# 指標キー・所属群・日本語名・英語名・表示書式・単位
METRICS: List[Tuple[str, str, str, str, str, str]] = [
    ("squint_chunks", "M1", "目を細めた塊の数", "Squint chunks", "{:.0f}", "個"),
    ("border_line_pct", "M1", "構造罫線の占有率 %", "Border lines %", "{:.2f}", "%"),
    ("max_nest_depth", "M1", "枠の入れ子の深さ", "Max nest depth", "{:.0f}", "段"),
    ("saliency_gini", "M2", "視線の集中度 Gini", "Saliency Gini", "{:.3f}", ""),
    ("saliency_hotspots", "M2", "視線を奪う箇所の数", "Saliency hotspots", "{:.0f}", "個"),
    ("feature_congestion", "M3", "特徴の混雑度 FC", "Feature congestion", "{:.3f}", ""),
    ("subband_entropy", "M3", "サブバンド・エントロピー", "Subband entropy", "{:.2f}", "bits"),
    ("edge_density_pct", "M3", "エッジ密度 %", "Edge density %", "{:.2f}", "%"),
    ("apca_high_pct", "M4", "|Lc|≥75 の文字核 %", "|Lc|>=75 cores %", "{:.1f}", "%"),
    ("apca_mud_pct", "M4", "|Lc| 20〜45 の濁り帯 %", "|Lc| 20-45 mud %", "{:.1f}", "%"),
    ("active_hue_sectors", "M5", "有効な色相の数", "Active hue sectors", "{:.0f}", "個"),
    ("chroma_hi_pct", "M5", "C>0.10 の面積 %", "C>0.10 area %", "{:.2f}", "%"),
    ("chroma_neon_pct", "M5", "C>0.15 の面積 %", "C>0.15 area %", "{:.2f}", "%"),
    ("tinted_surface_pct", "M5", "薄色面の面積 %", "Tinted surface %", "{:.2f}", "%"),
    ("whitespace_pct", "M6", "有効余白率 %", "Whitespace %", "{:.1f}", "%"),
    ("align_efficiency", "M6", "整列レール上の箱の割合", "Rail alignment", "{:.3f}", ""),
    ("box_density_mpx", "M7", "枠付きボックス密度 /Mpx", "Box density /Mpx", "{:.1f}", "/Mpx"),
    ("filled_pill_density_mpx", "M7", "塗りピル密度 /Mpx", "Filled pills /Mpx", "{:.1f}", "/Mpx"),
    ("pill_soup_clusters", "M7", "ピル反復塊の数", "Pill soup clusters", "{:.0f}", "個"),
]
METRIC_KEYS = [m[0] for m in METRICS]
METRIC_FMT = {m[0]: m[4] for m in METRICS}

GROUPS: Dict[str, Tuple[str, str]] = {
    "M1": ("ぼかし階層・入れ子", "Squint & nesting"),
    "M2": ("顕著性・視線集中", "Saliency"),
    "M3": ("視覚的混雑度", "Visual clutter"),
    "M4": ("APCA 文字コントラスト", "APCA contrast"),
    "M5": ("OKLCH 色彩規律", "OKLCH color"),
    "M6": ("余白・整列", "Whitespace & alignment"),
    "M7": ("選択肢・ピル密度", "Choice & pill density"),
}

# 値の出どころ（v2.1、2026-12-16 実測較正）：L_ideal〜U_ideal は名作 UI 19 画面（公開 18 画面＋Muse、ズーム 100%・DPR 1.0）
# の再計測値から、プロファイル×指標ごとに「観測 min − margin 〜 max + margin」（margin = max(0.1×範囲, 最小幅)。
# 最小幅は百分率 0.5pt・Gini と整列 0.05・FC と SE 0.1・個数と密度 1。個数は外向きに整数へ丸める）で作った。
# 下げるほど良い指標（L_fail=None）は下端 0、ピル塊は [0, 0]。標本が 3 件未満の指標（整列）は旧仮説帯のまま（BAND_N=0）で、
# v2.1.1 から大きく外れても（前後比較で悪化しても）警告にせず調査メモにとどめる。
# L_fail / U_fail は帯から導かない独立のしきい値で、失格線（ゲートの指標）も大外れの警告線（それ以外）も旧値のまま
# 動かさない（workspace の構造罫線だけ、GitHub リポジトリの表 3.31% を誤って落としていたため dense-ops と同じ 3.5 に
# そろえた）。帯の端がこれらの線や退行ゲート（余白 93%・エッジ 0.8%・塊 1 個）を越える分は線で切った。そのため
# 旧警告線を越える名作（GOV.UK の C>0.10 面積、Linear のエッジと余白、MDN のエッジ）は WARN のまま残る。
# 各プロファイル 3〜5 件の小標本で、同じ製品系列（GitHub 6 画面・GOV.UK 3 画面）の相関もある。分布の推定ではなく、
# 名作でも出る値の目安である。帯の中央へ寄せる調整はしない。X（ズーム 133%）・YouTube（75%）は帯に入れていない
PROFILES: Dict[str, Dict[str, Bounds]] = {
    # 高密度な運用・監視・進捗盤（実測：GitHub Issues・Pull requests・Actions、Hacker News）
    "dense-ops": {
        "squint_chunks": (1.0, 1.0, 5.0, 22.0),
        "border_line_pct": (None, 0.0, 3.5, 3.5),
        "max_nest_depth": (None, 0.0, 1.0, 5.0),
        "saliency_gini": (0.38, 0.543, 0.726, 0.92),
        "saliency_hotspots": (0.0, 0.0, 7.0, 20.0),
        "feature_congestion": (0.3, 0.494, 1.192, 1.5),
        "subband_entropy": (0.5, 1.847, 2.326, 3.2),
        "edge_density_pct": (1.5, 4.93, 7.5, 11.5),
        "apca_high_pct": (18.0, 42.89, 82.57, 99.5),
        "apca_mud_pct": (None, 0.0, 10.47, 38.0),
        "active_hue_sectors": (None, 0.0, 6.0, 8.0),
        "chroma_hi_pct": (None, 0.0, 0.85, 6.5),
        "chroma_neon_pct": (None, 0.0, 0.55, 0.8),
        "tinted_surface_pct": (None, 0.0, 2.53, 14.0),
        "whitespace_pct": (25.0, 65.83, 75.28, 88.0),
        "align_efficiency": (0.3, 0.5, 1.0, 1.01),
        "box_density_mpx": (None, 0.0, 14.0, 110.0),
        "filled_pill_density_mpx": (None, 0.0, 11.9, 80.0),
        "pill_soup_clusters": (None, 0.0, 0.0, 3.0),
    },
    # 標準的な業務 SaaS・開発ツール（実測：GitHub リポジトリ、Hugging Face モデルカード、crates.io）
    "workspace": {
        "squint_chunks": (2.0, 2.0, 5.0, 16.0),
        "border_line_pct": (None, 0.0, 3.5, 3.5),
        "max_nest_depth": (None, 0.0, 1.0, 4.0),
        "saliency_gini": (0.42, 0.526, 0.738, 0.93),
        "saliency_hotspots": (0.0, 2.0, 7.0, 16.0),
        "feature_congestion": (0.25, 0.673, 1.113, 1.4),
        "subband_entropy": (0.4, 1.767, 2.289, 2.95),
        "edge_density_pct": (1.0, 2.99, 7.76, 9.5),
        "apca_high_pct": (22.0, 57.19, 71.53, 99.5),
        "apca_mud_pct": (None, 0.0, 4.07, 32.0),
        "active_hue_sectors": (None, 0.0, 6.0, 7.0),
        "chroma_hi_pct": (None, 0.0, 1.03, 5.5),
        "chroma_neon_pct": (None, 0.0, 0.6, 0.6),
        "tinted_surface_pct": (None, 0.0, 3.68, 12.0),
        "whitespace_pct": (35.0, 63.58, 79.91, 91.0),
        "align_efficiency": (0.3, 0.5, 1.0, 1.01),
        "box_density_mpx": (None, 0.0, 18.8, 80.0),
        "filled_pill_density_mpx": (None, 0.0, 16.8, 60.0),
        "pill_soup_clusters": (None, 0.0, 0.0, 3.0),
    },
    # 記事・設定・ゆったりしたツール（旧名 editorial-tool。実測：Stripe API リファレンス、MDN、Wikipedia 日本語版）
    "editorial": {
        "squint_chunks": (1.0, 2.0, 7.0, 11.0),
        "border_line_pct": (None, 0.0, 1.5, 1.5),
        "max_nest_depth": (None, 0.0, 1.0, 3.0),
        "saliency_gini": (0.46, 0.46, 0.663, 0.95),
        "saliency_hotspots": (0.0, 1.0, 7.0, 10.0),
        "feature_congestion": (0.15, 0.72, 1.16, 1.2),
        "subband_entropy": (0.3, 1.892, 2.533, 2.6),
        "edge_density_pct": (0.6, 4.82, 7.0, 7.0),
        "apca_high_pct": (30.0, 75.77, 97.63, 99.5),
        "apca_mud_pct": (None, 0.0, 2.12, 26.0),
        "active_hue_sectors": (None, 0.0, 5.0, 5.0),
        "chroma_hi_pct": (None, 0.0, 0.7, 4.0),
        "chroma_neon_pct": (None, 0.0, 0.4, 0.4),
        "tinted_surface_pct": (None, 0.0, 4.28, 8.0),
        "whitespace_pct": (48.0, 67.05, 75.21, 94.0),
        "align_efficiency": (0.3, 0.5, 1.0, 1.01),
        "box_density_mpx": (None, 0.0, 5.0, 45.0),
        "filled_pill_density_mpx": (None, 0.0, 4.0, 40.0),
        "pill_soup_clusters": (None, 0.0, 0.0, 2.0),
    },
    # 暗室の制作ワークベンチ（ARCH-03 Studio Dark）。実測は暗色の文書・変更履歴（GitHub Issues・MDN・Tailwind・
    # Linear）と Muse で、制作ワークベンチ型の名作は含まない
    "studio-dark": {
        "squint_chunks": (1.0, 3.0, 9.0, 22.0),
        "border_line_pct": (None, 0.0, 3.04, 4.5),
        "max_nest_depth": (None, 0.0, 2.0, 4.0),
        "saliency_gini": (0.38, 0.425, 0.845, 0.93),
        "saliency_hotspots": (0.0, 1.0, 10.0, 20.0),
        "feature_congestion": (0.3, 0.377, 1.391, 1.55),
        "subband_entropy": (0.5, 0.631, 2.87, 3.2),
        "edge_density_pct": (1.5, 1.5, 7.71, 11.5),
        "apca_high_pct": (12.0, 30.8, 88.51, 99.5),
        "apca_mud_pct": (None, 0.0, 27.93, 40.0),
        "active_hue_sectors": (None, 0.0, 6.0, 7.0),
        "chroma_hi_pct": (None, 0.0, 1.28, 8.0),
        "chroma_neon_pct": (None, 0.0, 0.62, 1.6),
        "tinted_surface_pct": (None, 0.0, 3.5, 16.0),
        "whitespace_pct": (20.0, 64.27, 88.0, 88.0),
        "align_efficiency": (0.3, 0.5, 1.0, 1.01),
        "box_density_mpx": (None, 0.0, 5.9, 120.0),
        "filled_pill_density_mpx": (None, 0.0, 11.8, 80.0),
        "pill_soup_clusters": (None, 0.0, 0.0, 3.0),
    },
    # 公共・医療のフォーム（ARCH-06 Civic Clarity。実測：GOV.UK 3 画面、デジタル庁デザインシステム）
    "civic-form": {
        "squint_chunks": (1.0, 2.0, 5.0, 14.0),
        "border_line_pct": (None, 0.0, 1.97, 4.0),
        "max_nest_depth": (None, 0.0, 1.0, 3.0),
        "saliency_gini": (0.42, 0.643, 0.811, 0.94),
        "saliency_hotspots": (0.0, 3.0, 8.0, 12.0),
        "feature_congestion": (0.2, 0.763, 1.14, 1.3),
        "subband_entropy": (0.3, 1.535, 2.224, 2.7),
        "edge_density_pct": (0.8, 1.88, 4.54, 8.5),
        "apca_high_pct": (40.0, 93.23, 99.79, 99.9),
        "apca_mud_pct": (None, 0.0, 0.63, 28.0),
        "active_hue_sectors": (None, 0.0, 4.0, 5.0),
        "chroma_hi_pct": (None, 0.0, 4.5, 4.5),
        "chroma_neon_pct": (None, 0.0, 0.5, 0.5),
        "tinted_surface_pct": (None, 0.0, 2.21, 8.0),
        "whitespace_pct": (45.0, 78.57, 86.79, 95.0),
        "align_efficiency": (0.3, 0.5, 1.0, 1.01),
        "box_density_mpx": (None, 0.0, 5.0, 90.0),
        "filled_pill_density_mpx": (None, 0.0, 3.0, 50.0),
        "pill_soup_clusters": (None, 0.0, 0.0, 2.0),
    },
}

# 仕様書の旧名を受け付ける
PROFILE_ALIASES = {"editorial-tool": "editorial"}

# 参考帯の較正記録。BAND_N はプロファイル×指標ごとに帯の根拠にした名作 UI の件数（0 は標本不足で旧仮説のまま）
CALIBRATION: Dict[str, Any] = {
    "date": "2026-12-16",
    "label": "実測較正版（2026-12-16、名作UI 19画面 DPR1.0 主較正＋X/YouTube 参考実測。小標本のため目安・帯の中央寄せ禁止）",
    "label_en": "Calibrated 2026-12-16 on 19 reference UIs at DPR 1.0 (+X/YouTube as reference). Small sample: hints, not targets.",
    # プロファイルごとの主較正の標本（メディアのある画面はマスク後の値）
    "samples": {
        "dense-ops": ["gh_issues", "gh_pulls", "hn_front", "gh_actions"],
        "workspace": ["gh_repo", "hf_model", "crates_serde"],
        "editorial": ["stripe_api", "mdn_css", "wiki_ja_shikaku"],
        "studio-dark": ["gh_issues_dark", "mdn_css_dark", "tailwind_docs_dark", "linear_changelog", "muse_thread"],
        "civic-form": ["govuk_home", "govuk_ds_text_input", "govuk_question", "digital_go_jp_ds"],
    },
}
BAND_N: Dict[str, Dict[str, int]] = {
    "dense-ops": {
        "squint_chunks": 4, "border_line_pct": 4, "max_nest_depth": 4, "saliency_gini": 4,
        "saliency_hotspots": 4, "feature_congestion": 4, "subband_entropy": 4, "edge_density_pct": 4,
        "apca_high_pct": 4, "apca_mud_pct": 4, "active_hue_sectors": 4, "chroma_hi_pct": 4,
        "chroma_neon_pct": 4, "tinted_surface_pct": 4, "whitespace_pct": 4, "align_efficiency": 0,
        "box_density_mpx": 4, "filled_pill_density_mpx": 4, "pill_soup_clusters": 4
    },
    "workspace": {
        "squint_chunks": 3, "border_line_pct": 3, "max_nest_depth": 3, "saliency_gini": 3,
        "saliency_hotspots": 3, "feature_congestion": 3, "subband_entropy": 3, "edge_density_pct": 3,
        "apca_high_pct": 3, "apca_mud_pct": 3, "active_hue_sectors": 3, "chroma_hi_pct": 3,
        "chroma_neon_pct": 3, "tinted_surface_pct": 3, "whitespace_pct": 3, "align_efficiency": 0,
        "box_density_mpx": 3, "filled_pill_density_mpx": 3, "pill_soup_clusters": 3
    },
    "editorial": {
        "squint_chunks": 3, "border_line_pct": 3, "max_nest_depth": 3, "saliency_gini": 3,
        "saliency_hotspots": 3, "feature_congestion": 3, "subband_entropy": 3, "edge_density_pct": 3,
        "apca_high_pct": 3, "apca_mud_pct": 3, "active_hue_sectors": 3, "chroma_hi_pct": 3,
        "chroma_neon_pct": 3, "tinted_surface_pct": 3, "whitespace_pct": 3, "align_efficiency": 0,
        "box_density_mpx": 3, "filled_pill_density_mpx": 3, "pill_soup_clusters": 3
    },
    "studio-dark": {
        "squint_chunks": 5, "border_line_pct": 5, "max_nest_depth": 5, "saliency_gini": 5,
        "saliency_hotspots": 5, "feature_congestion": 5, "subband_entropy": 5, "edge_density_pct": 5,
        "apca_high_pct": 5, "apca_mud_pct": 5, "active_hue_sectors": 5, "chroma_hi_pct": 5,
        "chroma_neon_pct": 5, "tinted_surface_pct": 5, "whitespace_pct": 5, "align_efficiency": 0,
        "box_density_mpx": 5, "filled_pill_density_mpx": 5, "pill_soup_clusters": 5
    },
    "civic-form": {
        "squint_chunks": 4, "border_line_pct": 4, "max_nest_depth": 4, "saliency_gini": 4,
        "saliency_hotspots": 4, "feature_congestion": 4, "subband_entropy": 4, "edge_density_pct": 4,
        "apca_high_pct": 4, "apca_mud_pct": 4, "active_hue_sectors": 4, "chroma_hi_pct": 4,
        "chroma_neon_pct": 4, "tinted_surface_pct": 4, "whitespace_pct": 4, "align_efficiency": 0,
        "box_density_mpx": 4, "filled_pill_density_mpx": 4, "pill_soup_clusters": 4
    },
}

# 絶対失格ゲート：(ゲート ID, 指標, 当たる側, 説明)。"low" は L_fail 以下、"high" は U_fail 以上で失格。
# 他の指標の改善では相殺しない
HARD_FAIL_RULES: List[Tuple[str, str, str, str]] = [
    ("text_contrast_floor", "apca_high_pct", "low", "主要な文字の芯のうち APCA |Lc|≥75 の割合が下限を割っています"),
    ("text_contrast_mud", "apca_mud_pct", "high", "|Lc| 20〜45 の濁り帯（読ませるには薄すぎる文字）が上限を超えています"),
    ("nesting_overflow", "max_nest_depth", "high", "枠の中に枠を重ねる入れ子が深すぎます"),
    ("border_overload", "border_line_pct", "high", "はっきり見える構造罫線が多すぎます（多重の枠線）"),
    ("box_overload", "box_density_mpx", "high", "枠付きのピル・バッジ・小箱が多すぎます"),
    ("chroma_neon_overload", "chroma_neon_pct", "high", "クロームに C>0.15 の高彩度色が多すぎます"),
    ("tinted_surface_overload", "tinted_surface_pct", "high", "クロームの面に薄い色が塗られすぎています"),
]
HARD_FAIL_METRICS = {r[1] for r in HARD_FAIL_RULES}

# 改善アクション（指標と逸脱方向ごと）
REMEDIATIONS: Dict[Tuple[str, str], str] = {
    ("squint_chunks", "too_low"): "目を細めると画面が 1 つの塊に癒着しています。認知モードの違う領域の間に余白か背景の明度差（ΔL≈0.03）を入れてください。",
    ("squint_chunks", "too_high"): "目を細めた像が細かい塊に分裂しています。小さな色面・バッジを減らし、関連要素を 1 つの面にまとめてください。",
    ("border_line_pct", "too_high"): "外枠・内枠・区切り線の多重 border が多すぎます。ペイン境界 1 本か背景の明度差でまとめてください。",
    ("max_nest_depth", "too_high"): "枠の中の枠の中の枠（入れ子）が深すぎます。内側コンテナの border / 背景を外し、文字の階層で区別してください。",
    ("saliency_gini", "too_low"): "画面全体が均等に主張し、最初の視線が散ります。主操作・最重要の状態以外の装飾のコントラストと彩度を下げてください。",
    ("saliency_gini", "too_high"): "視線が 1 点に極端に集中しています。巨大な単色面やロゴが情報を覆っていないか確認してください。",
    ("saliency_hotspots", "too_low"): "視線を引く焦点が見当たりません。主見出しか主操作に明度差・太さで焦点を作ってください。",
    ("saliency_hotspots", "too_high"): "視線を奪う箇所が多すぎます。高彩度・高コントラストの強調を最重要の 1〜3 箇所に絞ってください。",
    ("feature_congestion", "too_low"): "局所的な特徴がほとんどありません。情報が欠けていないか、文字が薄すぎないか確認してください。",
    ("feature_congestion", "too_high"): "色・コントラスト・エッジ方向が局所的に密集しています。ピルの枠や塗りを外し、補助情報を折りたたんでください。",
    ("subband_entropy", "too_low"): "空間周波数の情報量が少なすぎます。画面がほぼ空か、要素が極端に薄い可能性があります。",
    ("subband_entropy", "too_high"): "空間周波数の乱雑さが高すぎます。要素の大きさ・位置・色をそろえて反復の規則性を作ってください。",
    ("edge_density_pct", "too_low"): "エッジがほとんどありません。情報が欠けていないか確認してください。",
    ("edge_density_pct", "too_high"): "エッジ密度が過大です。1px の枠線、装飾アイコン、ピルの枠を減らしてください。",
    ("apca_high_pct", "too_low"): "主要な文字の実効コントラスト（APCA |Lc|≥75）が不足しています。主文字を濃く（明背景なら #111〜#222、暗背景なら #ECECEF 付近）してください。",
    ("apca_mud_pct", "too_high"): "|Lc| 20〜45 の中途半端な薄文字が多すぎます。読ませる補助文字は |Lc|≥55 へ上げ、飾りの文字は消すか読ませる濃さへそろえてください（長い直線の罫線は v2.1 から集計外）。",
    ("active_hue_sectors", "too_high"): "色相が多系統に散っています。完了・未着手・介入不要の通常状態を先に無彩色へ戻し、要判断・確認などの意味色の区別は残してください。",
    ("chroma_hi_pct", "too_high"): "彩度 C>0.10 の面積が広すぎます。状態色の面塗りを状態セル・理由帯の局所の淡い色、記号、文字色に置き換えてください（行の左帯は足さない）。",
    ("chroma_neon_pct", "too_high"): "C>0.15 の原色・ネオン色が目に刺さります。アクセントと状態色の彩度を C=0.06〜0.14 に抑えてください。",
    ("tinted_surface_pct", "too_high"): "カードや帯の背景に薄い色を塗りすぎています。面は無彩色にそろえ、状態ティントはステータスセルの局所だけにしてください。",
    ("whitespace_pct", "too_low"): "平坦な余白が不足して息苦しい画面です。要素間の gap を広げ、帯や枠の背景塗りを減らしてください。",
    ("whitespace_pct", "too_high"): "余白が多すぎて情報が乏しく見えます。必要な情報や操作を削っていないか確認してください。",
    ("align_efficiency", "too_low"): "左端・右端・上端が共通の基準線に乗っていない箱が多いです。子要素の個別 margin ではなく親の padding と固定幅の列でそろえてください。",
    ("box_density_mpx", "too_high"): "枠付きのピル・バッジ・小ボタンが多すぎます。状態やメタ情報は枠なしの文字＋小さな印に置き換えてください。",
    ("filled_pill_density_mpx", "too_high"): "塗りつぶしのピル・バッジが多すぎます。状態は連続トラックの一色セル＋短い記号（トラックの無い一覧では固定幅の状態列）で示してください。",
    ("pill_soup_clusters", "too_high"): "同じ形の塗りピルが並んで折り返す塊（ピル・スープ）があります。X 座標がそろう固定幅トラック／マトリクスの一色セル＋短い記号＋常時見える列見出しと凡例 1 か所へ置き換えてください（同じ事実の件数サマリや左帯は足さない）。",
}

# 退行ゲート（白紙化・図地の消失）。値はクローム（マスクを除いた有効域）で測る
GATE_WHITESPACE_MAX = 93.0      # 有効余白率 % の上限
GATE_EDGE_MIN = 0.8             # エッジ密度 % の下限
GATE_CORE_MIN = 0.3             # 文字ストローク核の画素率 % の下限
GATE_MACRO_DL_MIN = 0.030       # 目を細めた像の明度レンジ（P95−P5）の下限
GATE_CHROMA_PRESENCE_MIN = 0.15  # 有彩色（C>0.04）の面積 % の下限（警告のみ）

# 解析する最大画素数（これを超える画像は面積平均で縮小してから解析する）
MAX_ANALYSIS_PIXELS = 2_500_000

# 解析前に拒否する異常な寸法（入力エラー）。面積の上限だけでは、100000×1 のような極端な横長画像で
# 目を細めた像の σ（=幅/40）と FFT 用の鏡像パディング（4σ）が膨らみ、数十億要素の配列でメモリが尽きる
MAX_SIDE_PX = 32_767          # 元画像の長辺の上限（ブラウザの canvas と同じ上限。画素を読み込む前に判定する）
MAX_ASPECT_RATIO = 200.0      # 長辺 ÷ 短辺の上限（細いツールバーの切り抜き程度まで通す）
# FFT ぼかし用にパディングする配列の予定要素数の上限（float32 で約 190MB）。1280×20000 のフルページ撮影が
# 約 4200 万で通り、解析全体のピークは実測で約 1.8GB。100000×1 は約 24 億になり拒否される
MAX_FFT_PIXELS = 48_000_000
SQUINT_SIGMA_DIV = 40.0       # 目を細めた像の σ = 解析画素の幅 / この値
CLUTTER_MAX_W = 440           # 混雑度・サブバンドはこの横幅以下へ縮小して計算する
CLUTTER_PLANES = 13           # 混雑度でまとめてぼかす特徴マップの枚数（_clutter の stack）
CLUTTER_SIGMA_MAX = 12.0      # 混雑度の最大のぼかし σ（σ_w = 3 × スケール 4）

# マスク（写真・動画サムネ・UGC）の近傍として除外する幅（解析画素）。近傍演算の窓が除外域にかかる画素を外す。
# 除外域を黒く塗ると、その縁が新しい罫線・エッジになるため、計算は常に原画で行い、集計だけで外す
MASK_MARGIN_EDGE = 3    # エッジ・罫線・枠付き箱・塗りピル（Sobel 3×3 と隣接画素）
MASK_MARGIN_COLOR = 6   # 色・余白（水平 3 画素平均と 9×9 の局所分散）
# APCA の文字核。背景推定は 17×17 の最大・最小フィルタを 2 回重ねるので半径 16px まで写真の画素が届く
MASK_MARGIN_APCA = 16
MASK_MARGIN_FIELD = 24  # 目を細めた像・混雑度・サブバンド（σ の大きいぼかし）
# 近傍込みの有効域のどれか 1 系統でもこれ未満なら計測しない（入力エラー）。系統ごとに見るのは、
# 3px 近傍のエッジ系が残っても 24px 近傍のぼかし系が空になり、塊 0 個の誤った degenerate_flat を出すのを防ぐため
MIN_VALID_PCT = 10.0
VALID_FAMILIES: Tuple[Tuple[str, int], ...] = (
    ("edge", MASK_MARGIN_EDGE), ("color", MASK_MARGIN_COLOR),
    ("apca", MASK_MARGIN_APCA), ("field", MASK_MARGIN_FIELD),
)

# 塗りピル（枠なしの淡色塗りを含む）の検出条件。寸法は等倍（DPR 1）表示の画素
PILL_H_RANGE = (14, 44)
PILL_W_RANGE = (28, 260)
PILL_MIN_FILL = 0.40   # 塗り面の画素 ÷ 外接矩形（文字の穴と角丸を差し引いても残る下限）
PILL_MIN_DE = 0.015    # 周囲の地との OKLab 色差の下限（白地に #E9EFF8 で約 0.05）
PILL_MIN_INK = 0.03    # 内側に文字がある（塗り色と明度差 0.15 超の画素の割合）
PILL_MAX_THICK = 0.35  # 内側のインクのうち 5×5 が丸ごとインクの「太い面」の割合の上限（進捗バーの棒などを除く）
PILL_TRACK_GAP = 2     # 横の隣との隙間がこれ以下なら連続トラック／マトリクスのセル（ピルではない）
SOUP_MIN_RUN = 6       # 同形のピルがこの個数以上つながった塊をピル・スープとする

# Task-ROI：顕著性マップの上位この割合の画素で、主役領域への集中を測る
ROI_TOP_FRACTION = 0.15

# ---- v2.1 の定義修正（名作 UI 21 画面の実測で見つかった誤検出への対処） ----------------------------
# (a) 薄色面：地色（平坦画素の最多色）からの色度差で数える。暗色 UI の青みがかった黒い地そのものを数えない
TINT_BG_MIN_SUPPORT = 0.10  # 地色の最多ビンが有効域のこの割合未満なら地色不明として従来の絶対値で数える
TINT_MIN_DAB = 0.015        # 地色との色度差 hypot(Δa, Δb) の下限（明度だけ違う無彩色の面は数えない）
# (b) 濁り帯：文字核のうち横・縦に長く続く直線（1px 罫線）を除いてから APCA を集計する。長さは M1 の構造罫線と同じ
APCA_LINE_RUN_H = 41
APCA_LINE_RUN_V = 25
# (c) 整列：枠付き箱がこれ未満なら n/a（検索欄・ボタンなど性質の違う少数の箱だけでは 0.0 に意味がない）
ALIGN_MIN_BOXES = 8
# (d) 高彩度面：3×3 が入らない細い線（リンク文字・細いアイコン）を落とし、画面上端の単独のブランド帯 1 本を別計上する
CHROMA_OPEN_K = 3
CHROMA_BAND_MIN_W = 0.70        # 帯の外接幅 ÷ 画面幅の下限
CHROMA_BAND_MAX_H = 0.05        # 帯の高さ・上端位置 ÷ 画面高の上限
CHROMA_BAND_MIN_FILL = 0.70     # 帯の画素 ÷ 外接矩形の下限
CHROMA_BAND_MAX_AREA = 0.03     # 帯の面積 ÷ 色系統の有効域の上限
CHROMA_BAND_MIN_SAME = 0.80     # 帯の画素のうち同じ RGB ビン（各 5bit）が占める割合の下限
# (e) ピル塊：画面上端の独立した 1 行のチップ列（ナビ・カテゴリ切替）はピル・スープに数えない
TOOLBAR_MAX_TOP = 0.15   # 列の上端 ÷ 画面高の上限
TOOLBAR_MIN_W = 0.50     # 列の外接幅 ÷ 画面幅の下限
# (f) マスクの副作用：混雑度・サブバンドの集計域は、ぼかし（各 3σ）と Sobel の支持域ぶん除外域から離す（縮小座標の px）
CLUTTER_SUPPORT_R = int(np.ceil(3 * 1.2 * 4 + 1 + 3 * CLUTTER_SIGMA_MAX))  # = 52
CLUTTER_MIN_VALID = 0.10   # 集計域が縮小画像のこの割合未満なら FC・SE は n/a
MASK_SENSITIVE_PCT = 80.0  # 系統別の有効域のどれかがこれ未満なら mask_sensitive（値はマスクに敏感）
SQUINT_MIN_FIELD = 0.50    # ぼかし系の有効域がこれ未満なら塊数は分断の疑いとして n/a
# 指標が n/a になる理由（metrics.<key>.na_reason）。n/a はゼロや改善に換算しない
NA_REASONS: Dict[str, str] = {k: "not_measured" for k in METRIC_KEYS}
NA_REASONS.update({
    "squint_chunks": "mask_split_or_low_field",            # マスクで塊が割れた疑い、またはぼかし系の有効域 50% 未満
    "feature_congestion": "clutter_support_insufficient",  # ぼかしの支持域を除いた集計域が足りない
    "subband_entropy": "clutter_support_insufficient",
    "apca_high_pct": "no_stroke_cores",                    # 文字核が 1 つも無い（白紙化ゲートで扱う）
    "apca_mud_pct": "no_stroke_cores",
    "align_efficiency": "insufficient_boxes",              # 枠付き箱が ALIGN_MIN_BOXES 個未満
})


def resolve_profile(name: str) -> str:
    """プロファイル名を正規化する（旧名 editorial-tool も受け付ける）。"""
    key = PROFILE_ALIASES.get(name, name)
    if key not in PROFILES:
        raise ValueError(f"unknown profile: {name} (choices: {', '.join(sorted(PROFILES))})")
    return key


def band_position(value: float, bounds: Bounds) -> Tuple[str, float]:
    """参考帯に対する位置と、帯の近い端からの差（元の単位。帯内は 0）を返す。

    位置は within / below / above / far_below / far_above。L_fail が None なら下側は常に within。
    端と同じ値は内側に数える（帯の端・大外れの警告線とも厳密な < / >）。失格ゲートはこの分類を使わず、
    hard_gate_hits が失格線と直接比べる（帯の端が失格線と同じ値でも判定がぶれない）。
    幅ゼロの帯でも割り算をしないので、巨大な罰則値は生じない。
    """
    lf, li, ui, uf = bounds
    if value < li:
        if lf is None:
            return "within", 0.0
        return ("far_below" if value < lf else "below"), float(value - li)
    if value > ui:
        return ("far_above" if value > uf else "above"), float(value - ui)
    return "within", 0.0


def hard_gate_hits(values: Dict[str, Optional[float]], profile: str) -> List[Dict[str, Any]]:
    """絶対失格ゲートを、丸める前の指標値と失格線（L_fail 以下・U_fail 以上）の直接比較で判定する。

    参考帯の位置分類（band_position）とは独立で、帯を較正し直しても失格の境界は動かない。
    値が None（n/a）の指標は失格線と比べない（欠測をゼロや合格に換算しない）。
    """
    bounds_map = PROFILES[profile]
    hits: List[Dict[str, Any]] = []
    for gid, key, side, msg in HARD_FAIL_RULES:
        val = values[key]
        lf, _, _, uf = bounds_map[key]
        threshold = lf if side == "low" else uf
        if val is None or threshold is None:
            continue
        if (side == "low" and val <= threshold) or (side == "high" and val >= threshold):
            hits.append({"id": gid, "metric": key, "value": round(float(val), 4), "threshold": threshold,
                         "message": msg})
    return hits


def parse_rect(text: str) -> Rect:
    """"x,y,w,h" を整数の矩形にする。負の座標や幅・高さ 0 は拒否する。"""
    parts = [p.strip() for p in str(text).split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError(f"矩形は x,y,w,h の 4 つの整数で指定してください: {text!r}")
    try:
        x, y, w, h = (int(p) for p in parts)
    except ValueError:
        raise argparse.ArgumentTypeError(f"矩形の値が整数ではありません: {text!r}") from None
    if x < 0 or y < 0 or w <= 0 or h <= 0:
        raise argparse.ArgumentTypeError(f"矩形は x,y≥0、w,h>0 で指定してください: {text!r}")
    return x, y, w, h


# =============================================================================
# 2. 画像処理の基本部品（NumPy のみ）
# =============================================================================
def _fast_len(n: int) -> int:
    """FFT が速い長さ（素因数が 2・3・5 だけの数）のうち n 以上で最小のものを返す。"""
    while True:
        m = n
        for p in (2, 3, 5):
            while m % p == 0:
                m //= p
        if m == 1:
            return n
        n += 1


def gaussian_blur(img: np.ndarray, sigma: float) -> np.ndarray:
    """ガウシアンぼかし。形は (H, W) または (N, H, W)。

    端を鏡像で 4σ 以上埋めてから FFT で畳み込むので、σ が大きくても計算量が変わらない。
    端の複製（edge）で埋めると、スクショ外周の 1px のウィンドウ枠が 4σ 幅の帯に化けるため鏡像にする。
    """
    arr = np.asarray(img, dtype=np.float32)
    if sigma < 0.3:
        return arr.copy()
    h, w = arr.shape[-2:]
    r = int(np.ceil(4.0 * sigma))
    ph, pw = _fast_len(h + 2 * r), _fast_len(w + 2 * r)
    pad = [(0, 0)] * (arr.ndim - 2) + [(r, ph - h - r), (r, pw - w - r)]
    padded = np.pad(arr, pad, mode="symmetric")
    # 連続ガウス関数の周波数応答 exp(-2π²σ²f²) を掛ける
    fy = np.fft.fftfreq(ph)[:, None]
    fx = np.fft.rfftfreq(pw)[None, :]
    # 伝達関数を float32 にそろえ、FFT 全体を単精度のまま回す（倍精度へ昇格すると約 2 倍遅い）
    transfer = np.exp(-2.0 * (np.pi * sigma) ** 2 * (fy * fy + fx * fx)).astype(np.float32)
    out = np.fft.irfft2(np.fft.rfft2(padded) * transfer, s=(ph, pw))
    return out[..., r:r + h, r:r + w].astype(np.float32)


def box_mean(img: np.ndarray, kh: int, kw: int) -> np.ndarray:
    """kh×kw の一様平均フィルタ（積分画像による O(1)/画素、端は鏡像）。"""
    a = np.asarray(img, dtype=np.float64)
    h, w = a.shape
    top, left = kh // 2, kw // 2
    p = np.pad(a, ((top, kh - 1 - top), (left, kw - 1 - left)), mode="symmetric")
    s = np.zeros((p.shape[0] + 1, p.shape[1] + 1), dtype=np.float64)
    np.cumsum(np.cumsum(p, axis=0), axis=1, out=s[1:, 1:])
    total = s[kh:kh + h, kw:kw + w] - s[:h, kw:kw + w] - s[kh:kh + h, :w] + s[:h, :w]
    return total / float(kh * kw)


def _window_extreme(a: np.ndarray, k: int, axis: int, fn: Callable) -> np.ndarray:
    """1 軸方向の長さ k の窓で最大（または最小）を取る。窓を倍々に広げるので log2(k) 回で済む。"""
    if k <= 1:
        return a
    a = np.moveaxis(a, axis, 0)
    lo = k // 2
    p = np.pad(a, [(lo, k - 1 - lo)] + [(0, 0)] * (a.ndim - 1), mode="edge")
    m, w = p, 1
    while 2 * w <= k:
        m = fn(m[:-w], m[w:])
        w *= 2
    if w < k:
        m = fn(m[: m.shape[0] - (k - w)], m[k - w:])
    return np.moveaxis(m, 0, axis)


def max_filter(a: np.ndarray, k: int) -> np.ndarray:
    """k×k 正方形窓の最大値フィルタ（先頭 2 軸に適用）。"""
    return _window_extreme(_window_extreme(a, k, 0, np.maximum), k, 1, np.maximum)


def min_filter(a: np.ndarray, k: int) -> np.ndarray:
    """k×k 正方形窓の最小値フィルタ（先頭 2 軸に適用）。"""
    return _window_extreme(_window_extreme(a, k, 0, np.minimum), k, 1, np.minimum)


def binary_open(mask: np.ndarray, kh: int, kw: int) -> np.ndarray:
    """kh×kw の矩形窓による 2 値の開処理（収縮してから膨張）。画像外は偽として扱う。

    _window_extreme は端の画素を複製するので、外周に偽を 1px 足してから処理し、最後に切り戻す
    （端を複製したままだと、画像の縁に接する短い線が画像外へ伸びたとみなされて残る）。
    """
    # 偶数の窓は中心が半画素ずれ、収縮と膨張で同じ向きに寄って元の形の外へはみ出すので受け付けない
    if kh % 2 == 0 or kw % 2 == 0:
        raise ValueError(f"binary_open needs odd window sizes, got {kh}x{kw}")
    p = np.pad(np.asarray(mask, dtype=bool), 1, mode="constant", constant_values=False)
    er = _window_extreme(_window_extreme(p, kh, 0, np.minimum), kw, 1, np.minimum)
    op = _window_extreme(_window_extreme(er, kh, 0, np.maximum), kw, 1, np.maximum)
    return op[1:-1, 1:-1]


def rgb_bin5(arr: np.ndarray) -> np.ndarray:
    """RGB を各 5bit に落とした色ビン番号（0〜32767）。int32 に広げてから計算し、桁あふれさせない。"""
    a = arr.astype(np.int32)
    return ((a[..., 0] >> 3) << 10) | ((a[..., 1] >> 3) << 5) | (a[..., 2] >> 3)


def resize_float(a: np.ndarray, w: int, h: int, resample: int = Image.Resampling.BILINEAR) -> np.ndarray:
    """float32 の 2 次元配列を Pillow で拡大縮小する。"""
    img = Image.fromarray(np.ascontiguousarray(a, dtype=np.float32))
    return np.asarray(img.resize((max(1, w), max(1, h)), resample), dtype=np.float32)


def sobel(g: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """3×3 Sobel 勾配（正規化なし、端は複製）。"""
    p = np.pad(g, 1, mode="edge")
    gx = (p[:-2, 2:] + 2.0 * p[1:-1, 2:] + p[2:, 2:]) - (p[:-2, :-2] + 2.0 * p[1:-1, :-2] + p[2:, :-2])
    gy = (p[2:, :-2] + 2.0 * p[2:, 1:-1] + p[2:, 2:]) - (p[:-2, :-2] + 2.0 * p[:-2, 1:-1] + p[:-2, 2:])
    return gx, gy


def label_components(mask: np.ndarray, connectivity: int = 8) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
    """2 値画像の連結成分ラベリング（ラン長＋ベクトル化 Union-Find）。

    戻り値はラベル画像（0 が背景、1..n が成分）と、成分ごとの area・x0・y0・x1・y1（両端含む）。
    """
    m = np.asarray(mask, dtype=bool)
    h, w = m.shape
    labels = np.zeros((h, w), dtype=np.int32)
    empty = {k: np.zeros(0, dtype=np.int64) for k in ("area", "x0", "y0", "x1", "y1")}
    if h == 0 or w == 0 or not m.any():
        return labels, empty

    # 各行のラン（連続する True 区間）を [start, end) で取り出す。nonzero は行優先順なので始点と終点が対応する
    padded = np.zeros((h, w + 2), dtype=np.int8)
    padded[:, 1:-1] = m
    d = np.diff(padded, axis=1)
    rows, starts = np.nonzero(d == 1)
    _, ends = np.nonzero(d == -1)
    n_runs = rows.size

    # 1 行上のランのうち接するものを二分探索で求める（8 連結は斜めも許すので 1 画素広げる）
    big = w + 4
    k = 1 if connectivity == 8 else 0
    key_start = rows.astype(np.int64) * big + starts
    key_end = rows.astype(np.int64) * big + ends
    prev = rows.astype(np.int64) - 1
    lo = np.searchsorted(key_end, prev * big + starts - k, side="right")
    hi = np.searchsorted(key_start, prev * big + ends + k, side="left")
    cnt = np.maximum(hi - lo, 0)
    total = int(cnt.sum())
    b_idx = np.repeat(np.arange(n_runs), cnt)
    offsets = np.arange(total) - np.repeat(np.cumsum(cnt) - cnt, cnt)
    a_idx = np.repeat(lo, cnt) + offsets

    # Union-Find：根同士を小さい番号へつなぎ、ポインタ飛ばしで完全圧縮する
    parent = np.arange(n_runs, dtype=np.int64)
    u, v = a_idx, b_idx
    while u.size:
        pu, pv = parent[u], parent[v]
        diff = pu != pv
        if not diff.any():
            break
        u, v, pu, pv = u[diff], v[diff], pu[diff], pv[diff]
        np.minimum.at(parent, np.maximum(pu, pv), np.minimum(pu, pv))
        while True:
            nxt = parent[parent]
            if np.array_equal(nxt, parent):
                break
            parent = nxt

    # 根を 1..n の連番へ直し、ランを画素へ展開する
    uniq, inv = np.unique(parent, return_inverse=True)
    run_label = inv.astype(np.int32) + 1
    lengths = ends - starts
    labels.reshape(-1)[np.flatnonzero(m)] = np.repeat(run_label, lengths)

    n = uniq.size
    area = np.bincount(run_label, weights=lengths, minlength=n + 1)[1:].astype(np.int64)
    x0 = np.full(n + 1, w, dtype=np.int64)
    y0 = np.full(n + 1, h, dtype=np.int64)
    x1 = np.full(n + 1, -1, dtype=np.int64)
    y1 = np.full(n + 1, -1, dtype=np.int64)
    np.minimum.at(x0, run_label, starts)
    np.maximum.at(x1, run_label, ends - 1)
    np.minimum.at(y0, run_label, rows)
    np.maximum.at(y1, run_label, rows)
    return labels, {"area": area, "x0": x0[1:], "y0": y0[1:], "x1": x1[1:], "y1": y1[1:]}


_TAN22 = 0.41421356
_TAN67 = 2.41421356


def canny(gray: np.ndarray, low: float, high: float) -> np.ndarray:
    """Canny エッジ検出（OpenCV と同じ L1 勾配・3×3 Sobel・4 方向の非極大抑制・ヒステリシス）。"""
    g = np.asarray(gray, dtype=np.float32)
    gx, gy = sobel(g)
    ax, ay = np.abs(gx), np.abs(gy)
    mag = ax + ay

    # 勾配方向に沿った前後 2 画素より大きい画素だけを残す（同値は片側だけ許して 2 重線を防ぐ）
    p = np.pad(mag, 1, mode="constant")
    horiz = ay <= ax * _TAN22
    vert = ay > ax * _TAN67
    diag_pos = (gx * gy) > 0
    n1 = np.where(horiz, p[1:-1, :-2], np.where(vert, p[:-2, 1:-1], np.where(diag_pos, p[:-2, :-2], p[:-2, 2:])))
    n2 = np.where(horiz, p[1:-1, 2:], np.where(vert, p[2:, 1:-1], np.where(diag_pos, p[2:, 2:], p[2:, :-2])))
    keep = (mag > n1) & (mag >= n2)
    cand = keep & (mag > low)
    strong = cand & (mag > high)
    if not strong.any():
        return np.zeros_like(cand)

    # 強エッジを 1 画素でも含む 8 連結成分だけを残す（ヒステリシス）
    labels, stats = label_components(cand, 8)
    lut = np.zeros(stats["area"].size + 1, dtype=bool)
    lut[np.unique(labels[strong])] = True
    lut[0] = False
    return lut[labels]


# =============================================================================
# 3. 知覚色空間とコントラスト（OKLab / OKLCH・APCA 0.0.98G-4g）
# =============================================================================
def srgb_to_linear(rgb_u8: np.ndarray) -> np.ndarray:
    """sRGB（0〜255）を IEC 61966-2-1 の逆ガンマで線形光へ変換する。"""
    c = np.asarray(rgb_u8, dtype=np.float32) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)


def linear_to_oklab(lin: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """線形 sRGB を Oklab（Ottosson 2021-01-25 改訂行列）へ変換する。"""
    r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]
    l_ = np.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m_ = np.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s_ = np.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    bb = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return L.astype(np.float32), a.astype(np.float32), bb.astype(np.float32)


def rgb_to_oklch(rgb_u8: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """sRGB（0〜255）を OKLCH の (L, C, h°) へ変換する。"""
    L, a, b = linear_to_oklab(srgb_to_linear(rgb_u8))
    C = np.sqrt(a * a + b * b)
    H = np.mod(np.degrees(np.arctan2(b, a)), 360.0)
    return L, C, H


def oklch_to_srgb_u8(L: float, C: float, h_deg: float) -> Tuple[int, int, int]:
    """OKLCH の 1 色を sRGB（0〜255、範囲外は切り詰め）へ戻す。色相チャートの描画用。"""
    a = C * np.cos(np.radians(h_deg))
    b = C * np.sin(np.radians(h_deg))
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    lin = np.array([
        4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    ])
    lin = np.clip(lin, 0.0, 1.0)
    srgb = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)
    r, g, bb = (int(round(float(v) * 255.0)) for v in srgb)
    return r, g, bb


def apca_lc(fg_u8: np.ndarray, bg_u8: np.ndarray) -> np.ndarray:
    """APCA（apca-w3 0.0.98G-4g）の Lc 値を画素ごとに計算する。形は (..., 3)。

    明背景に暗文字が正、暗背景に明文字が負。定数は公式実装と同じ。
    """
    def screen_y(rgb: np.ndarray) -> np.ndarray:
        c = np.asarray(rgb, dtype=np.float64) / 255.0
        y = 0.2126729 * c[..., 0] ** 2.4 + 0.7151522 * c[..., 1] ** 2.4 + 0.0721750 * c[..., 2] ** 2.4
        # 黒付近のソフトクランプ（blkThrs=0.022, blkClmp=1.414）。負の底のべき乗を避けて書く
        return np.where(y > 0.022, y, y + np.maximum(0.022 - y, 0.0) ** 1.414)

    yt, yb = screen_y(fg_u8), screen_y(bg_u8)
    normal = yb > yt
    sapc = np.where(normal, (yb ** 0.56 - yt ** 0.57) * 1.14, (yb ** 0.65 - yt ** 0.62) * 1.14)
    lc = np.where(normal,
                  np.where(sapc < 0.1, 0.0, sapc - 0.027),
                  np.where(sapc > -0.1, 0.0, sapc + 0.027))
    lc = np.where(np.abs(yb - yt) < 0.0005, 0.0, lc)
    return lc * 100.0


# =============================================================================
# 4. 領域（マスク・ROI）の補助
# =============================================================================
def _scale_rects(rects: Sequence[Rect], orig_w: int, orig_h: int, w: int, h: int) -> List[Tuple[int, int, int, int]]:
    """元画像座標の矩形を解析画素の (x0, y0, x1, y1)（x1・y1 は含まない）へ変換する。

    先に元画像の座標で画像内へ切り詰めて検証し、画像の外に完全に出ている矩形は指定ミスとして
    ValueError にする（黙って無視しない）。縮小は実際の縮小後の寸法から求めた x・y 別の倍率で行う。
    共通の倍率（切り捨て前の値）を使うと、4002×4000 の右端 1px（x=4001）が縮小後の幅 1581 の外へ
    出て、正当な画像内の矩形を拒否していた。面積のある矩形は縮小後も最低 1 画素を確保する。
    """
    sx, sy = w / float(orig_w), h / float(orig_h)
    out = []
    for x, y, rw, rh in rects:
        # 元画像の座標で画像内へ切り詰める（負の座標は parse_rect が拒否済み。配列入力のために再確認する）
        ox0, oy0 = max(0, x), max(0, y)
        ox1, oy1 = min(orig_w, x + rw), min(orig_h, y + rh)
        if ox1 <= ox0 or oy1 <= oy0:
            raise ValueError(f"rect {x},{y},{rw},{rh} is outside the {orig_w}x{orig_h} image")
        # 始点は切り捨て、終点は切り上げで解析画素へ移し、縮小後の画像内に収める
        x0 = min(w - 1, int(np.floor(ox0 * sx)))
        y0 = min(h - 1, int(np.floor(oy0 * sy)))
        x1 = min(w, max(x0 + 1, int(np.ceil(ox1 * sx))))
        y1 = min(h, max(y0 + 1, int(np.ceil(oy1 * sy))))
        out.append((x0, y0, x1, y1))
    return out


def _rect_mask(rects: Sequence[Tuple[int, int, int, int]], h: int, w: int, margin: int) -> np.ndarray:
    """(x0, y0, x1, y1) の矩形群を margin 画素広げて塗った bool 配列を返す。"""
    m = np.zeros((h, w), dtype=bool)
    for x0, y0, x1, y1 in rects:
        m[max(0, y0 - margin):min(h, y1 + margin), max(0, x0 - margin):min(w, x1 + margin)] = True
    return m


def _box_touches_excluded(box: Tuple[int, int, int, int], excl: Sequence[Tuple[int, int, int, int]],
                          margin: int) -> bool:
    """箱 (x, y, w, h) が除外域（近傍込み）にかかり、かつ除外域を丸ごと囲む外側の箱でなければ True。

    写真の縁やサムネイルの枠は除外し、サムネイルを含むカード（クローム）は残す。
    """
    bx0, by0 = box[0], box[1]
    bx1, by1 = bx0 + box[2], by0 + box[3]
    for x0, y0, x1, y1 in excl:
        hit = bx0 < x1 + margin and x0 - margin < bx1 and by0 < y1 + margin and y0 - margin < by1
        encloses = bx0 <= x0 and by0 <= y0 and bx1 >= x1 and by1 >= y1
        if hit and not encloses:
            return True
    return False


# =============================================================================
# 5. 指標 M1〜M7 の計測
# =============================================================================
def detect_boxes(edges: np.ndarray, exclude: Sequence[Tuple[int, int, int, int]] = ()) -> np.ndarray:
    """エッジに囲まれた矩形の内側領域を「枠付きボックス」として検出し、入れ子の深さも求める。

    エッジの補集合を 4 連結でラベリングすると、閉じた枠の内側が 1 つの領域になる。
    幅 36px・高さ 16px 以上で、外接矩形の各辺の中央部がエッジで囲まれている領域だけを残す。
    1px 枠線の内外二重エッジに挟まれた細い輪の領域は除外する。輪は「充填率が低く、かつ
    平均の太さ（面積÷外周）が 1〜2px」なので、充填率 0.30 以上か平均の太さ 4px 以上を条件にする
    （子カードで中身が埋まった外枠コンテナは充填率が低くても太さで拾える）。
    exclude（解析画素の (x0, y0, x1, y1)）にかかる箱は入れ子の計算の前に捨てる。
    戻り値は (M, 5) の int 配列 [x, y, w, h, depth]。
    """
    h, w = edges.shape
    _, st = label_components(~edges, connectivity=4)
    if st["area"].size == 0:
        return np.zeros((0, 5), dtype=np.int64)
    bw = st["x1"] - st["x0"] + 1
    bh = st["y1"] - st["y0"] + 1
    barea = bw * bh
    fill = st["area"] / np.maximum(barea, 1)
    thickness = st["area"] / (2.0 * (bw + bh))
    cand = np.flatnonzero((bw >= 36) & (bh >= 16) & (barea < 0.92 * h * w)
                          & ((fill >= 0.30) | (thickness >= 4.0)))

    boxes: List[Tuple[int, int, int, int]] = []
    for i in cand:
        x0, y0, x1, y1 = int(st["x0"][i]), int(st["y0"][i]), int(st["x1"][i]), int(st["y1"][i])
        # 各辺の中央 50% について、外側 2px 以内にエッジがある割合（画像端に接する辺は 0 扱い）
        mx0, mx1 = x0 + (x1 - x0) // 4, x1 - (x1 - x0) // 4
        my0, my1 = y0 + (y1 - y0) // 4, y1 - (y1 - y0) // 4
        sides = [
            edges[max(0, y0 - 2):y0, mx0:mx1 + 1].any(axis=0).mean() if y0 > 0 else 0.0,
            edges[y1 + 1:min(h, y1 + 3), mx0:mx1 + 1].any(axis=0).mean() if y1 + 1 < h else 0.0,
            edges[my0:my1 + 1, max(0, x0 - 2):x0].any(axis=1).mean() if x0 > 0 else 0.0,
            edges[my0:my1 + 1, x1 + 1:min(w, x1 + 3)].any(axis=1).mean() if x1 + 1 < w else 0.0,
        ]
        if min(sides) >= 0.5 and float(np.mean(sides)) >= 0.8:
            rect = (x0, y0, x1 - x0 + 1, y1 - y0 + 1)
            if exclude and _box_touches_excluded(rect, exclude, MASK_MARGIN_EDGE):
                continue
            boxes.append(rect)
    if not boxes:
        return np.zeros((0, 5), dtype=np.int64)

    b = np.array(boxes, dtype=np.int64)
    bx0, by0 = b[:, 0], b[:, 1]
    bx1, by1 = bx0 + b[:, 2], by0 + b[:, 3]
    area = b[:, 2] * b[:, 3]
    # contains[j, i]：ボックス j がボックス i を内包する
    contains = ((bx0[:, None] <= bx0[None, :]) & (by0[:, None] <= by0[None, :])
                & (bx1[:, None] >= bx1[None, :]) & (by1[:, None] >= by1[None, :])
                & (area[:, None] > area[None, :]))
    ix = np.clip(np.minimum(bx1[:, None], bx1[None, :]) - np.maximum(bx0[:, None], bx0[None, :]), 0, None)
    iy = np.clip(np.minimum(by1[:, None], by1[None, :]) - np.maximum(by0[:, None], by0[None, :]), 0, None)
    inter = ix * iy
    iou = inter / np.maximum(area[:, None] + area[None, :] - inter, 1)

    # 大きい順に処理し、直近の祖先と IoU>0.8 の同心矩形は重複として捨てる。深さ＝残った祖先の数
    keep = np.ones(len(b), dtype=bool)
    depth = np.zeros(len(b), dtype=np.int64)
    for i in np.argsort(-area, kind="stable"):
        anc = np.flatnonzero(contains[:, i] & keep)
        if anc.size:
            nearest = anc[np.argmin(area[anc])]
            if iou[i, nearest] > 0.8:
                keep[i] = False
                continue
        depth[i] = anc.size
    return np.column_stack([b[keep], depth[keep]])


def _rail_sizes(values: np.ndarray, tol: int = 5) -> Tuple[np.ndarray, np.ndarray]:
    """座標列を許容誤差 tol px で 1 次元クラスタリングし、各要素が属するレールの (要素数, レール番号) を返す。"""
    order = np.argsort(values, kind="stable")
    s = values[order]
    rail_id = np.zeros(s.size, dtype=np.int64)
    anchor, rid = s[0], 0
    for i in range(1, s.size):
        if s[i] - anchor > tol:
            rid += 1
            anchor = s[i]
        rail_id[i] = rid
    sizes = np.bincount(rail_id)[rail_id]
    out_size = np.empty_like(sizes)
    out_id = np.empty_like(rail_id)
    out_size[order] = sizes
    out_id[order] = rail_id
    return out_size, out_id


def alignment_efficiency(boxes: np.ndarray, tol: int = 5) -> Tuple[Optional[float], int, np.ndarray]:
    """左端・右端・上端のどれかが「主要レール」に乗っている箱の割合を返す（行数に依存しない正規化）。

    旧式 1 − (Nx + Ny) / 2M は、左端が完全にそろった縦一列でも Ny = M のため 3 行で 0.33、
    10 行で 0.45 と行数で変わった。v2 では、要素数が max(3, ⌈0.1M⌉) 以上のレールを主要レールとし、
    そこに乗る箱の割合を数える（完全な縦一列・横一列・格子は M によらず 1.0、ばらばらの配置は 0 に近い）。
    戻り値は (効率 or None, 主要な左端レールの本数, 主要レールに乗らない箱の添字)。
    箱が ALIGN_MIN_BOXES（8）個未満なら None（n/a）。v2.0 は 3 個から測っていたが、枠を減らした良い画面ほど
    箱が少なく（検索欄・ボタン・カードの 3〜7 個）、性質の違う箱だけで 0.0 に落ちて逆向きに罰していた。
    """
    m = len(boxes)
    if m < ALIGN_MIN_BOXES:
        return None, 0, np.zeros(0, dtype=np.int64)
    need = max(3, int(np.ceil(0.1 * m)))
    x0, y0 = boxes[:, 0], boxes[:, 1]
    x1 = x0 + boxes[:, 2]
    (sx, rid_x), (sx1, _), (sy, _) = _rail_sizes(x0, tol), _rail_sizes(x1, tol), _rail_sizes(y0, tol)
    on_rail = (sx >= need) | (sx1 >= need) | (sy >= need)
    # 左端の主要レールの本数（そろえ先が何段にも分裂していないかを人が読むための補助値）
    left_rails = int(np.unique(rid_x[sx >= need]).size)
    return float(on_rail.mean()), left_rails, np.flatnonzero(~on_rail)


def _spectral_residual(ch: np.ndarray) -> np.ndarray:
    """Hou & Zhang (2007) のスペクトル残差による顕著性マップ（最大 1 に正規化）。

    FFT は画像を周期的とみなすため、そのままでは左右・上下の端の段差が偽の顕著点（角のピーク）になる。
    端の画素を複製した余白を付けてから計算し、元の範囲だけを切り出す。鏡像の余白は端の近くの
    小物（タイトルバーのアイコンなど）を 4 つに増やして角に偽ピークを作るため使わない（実測で確認）。
    """
    h, w = ch.shape
    m = max(4, int(round(0.125 * max(h, w))))
    padded = np.pad(ch.astype(np.float64), m, mode="edge")
    f = np.fft.fft2(padded)
    log_amp = np.log(np.abs(f) + 1e-9)
    resid = log_amp - box_mean(log_amp, 3, 3)
    sal = np.abs(np.fft.ifft2(np.exp(resid + 1j * np.angle(f)))) ** 2
    sal = gaussian_blur(sal.astype(np.float32), 2.5)[m:m + h, m:m + w]
    peak = float(sal.max())
    return sal / peak if peak > 0 else np.zeros_like(sal)


def _neutralize_frame(ch: np.ndarray, k: int = 2) -> np.ndarray:
    """外周 k 画素（OS が描くウィンドウ枠の 1px 線など）を、すぐ内側の画素の値で置き換えた複製を返す。

    顕著性の入力から窓枠の線を消すため。黒塗りと違い、新しい段差（偽のエッジ）を作らない。
    """
    c = np.array(ch, dtype=np.float32, copy=True)
    h, w = c.shape
    if h <= 2 * k + 2 or w <= 2 * k + 2:
        return c
    c[:k, :] = c[k, :]
    c[-k:, :] = c[-k - 1, :]
    c[:, :k] = c[:, k:k + 1]
    c[:, -k:] = c[:, -k - 1:-k]
    return c


def _edge_taper(h: int, w: int, frac: float = 0.03, floor: float = 0.35) -> np.ndarray:
    """画像端から幅 frac（最低 2 画素）で floor→1 へ上がる減衰マップ。窓の端に出る偽ピークを弱める。"""
    my, mx = max(2, int(round(frac * h))), max(2, int(round(frac * w)))
    dy = np.minimum(np.arange(h), np.arange(h)[::-1]).astype(np.float32)
    dx = np.minimum(np.arange(w), np.arange(w)[::-1]).astype(np.float32)
    ry = np.clip(floor + (1.0 - floor) * dy / my, 0.0, 1.0)
    rx = np.clip(floor + (1.0 - floor) * dx / mx, 0.0, 1.0)
    return np.minimum(ry[:, None], rx[None, :])


def _entropy_fixed_bins(x: np.ndarray, width: float) -> float:
    """固定幅のビン（0 を中心に width 刻み）で数えたシャノン・エントロピー [bits]。

    値域に合わせてビンを伸縮させると、真っ白な画像の丸め誤差まで 6 bits 近くに膨らむため固定幅にする。
    """
    if x.size == 0:
        return 0.0
    idx = np.rint(x.ravel() / width).astype(np.int64)
    counts = np.bincount(idx - idx.min())
    p = counts[counts > 0] / float(x.size)
    return float(-(p * np.log2(p)).sum())


# Feature Congestion の正規化定数（色体積・輝度コントラスト・方位面積。OKLab 単位）。
# 実画面 4 枚での各成分の平均値に合わせ、3 成分が同じ重みで効くようにした（較正前は輝度が約 3 倍効いていた）
FC_KAPPA = (0.012, 0.070, 0.013)
FC_DELTA = 0.010  # 色共分散の対角に足す下限（標準偏差）。一様面の色体積を 0 にするため後で差し引く


def _clutter(L: np.ndarray, a: np.ndarray, b: np.ndarray,
             valid: np.ndarray) -> Tuple[np.ndarray, Optional[float], Optional[float], float]:
    """Rosenholtz et al. (2007) の Feature Congestion と Subband Entropy（横幅 440px 以下で計算）。

    特徴マップは原画全体で作り、集計だけを有効域に限る。valid は除外域の周囲 1px だけを外した有効域で、
    縮小後にぼかし（σ_f・σ_w の各 3σ）と Sobel の支持域（CLUTTER_SUPPORT_R＝縮小座標 52px）ぶん収縮してから使う。
    v2.0 は 24px 近傍しか外さず、σ の大きいぼかしで写真の特徴が隣の行へ漏れていた（YouTube で実測）。
    画像外は端の複製で有効とみなすので、マスクの無い画像では集計域が変わらない。
    集計域が 64 画素未満か縮小画像の 10% 未満なら FC・SE は None。戻り値の最後は集計域の割合 %。
    """
    h, w = L.shape
    scale = min(1.0, CLUTTER_MAX_W / float(w))
    sw, sh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    if scale < 1.0:
        Ls, As, Bs = (resize_float(c, sw, sh, Image.Resampling.BOX) for c in (L, a, b))
        vs = resize_float(valid.astype(np.float32), sw, sh, Image.Resampling.BOX) > 0.999
    else:
        Ls, As, Bs, vs = L, a, b, valid
    if not vs.all():
        vs = min_filter(vs, 2 * CLUTTER_SUPPORT_R + 1)
    valid_share = float(vs.mean())
    enough = int(vs.sum()) >= 64 and valid_share >= CLUTTER_MIN_VALID

    fc_maps, entropies = [], []
    d2 = FC_DELTA ** 2
    for s in (1, 2, 4):
        sig_f, sig_w = 1.2 * s, 3.0 * s
        Lf = gaussian_blur(Ls, sig_f)
        L_dog = Ls - Lf
        # 勾配は σ_f で平滑化した明度から取り、スケール s を掛けて尺度正規化する（Sobel/8 = 1 画素あたりの差分）
        gx, gy = sobel(Lf)
        gx *= s / 8.0
        gy *= s / 8.0
        stack = np.stack([Ls, As, Bs, Ls * Ls, As * As, Bs * Bs, Ls * As, Ls * Bs, As * Bs,
                          L_dog * L_dog, gx * gx, gy * gy, gx * gy])
        B = gaussian_blur(stack, sig_w)
        mL, ma, mb = B[0], B[1], B[2]
        vLL = B[3] - mL * mL + d2
        vaa = B[4] - ma * ma + d2
        vbb = B[5] - mb * mb + d2
        cLa, cLb, cab = B[6] - mL * ma, B[7] - mL * mb, B[8] - ma * mb
        det = vLL * (vaa * vbb - cab * cab) - cLa * (cLa * vbb - cab * cLb) + cLb * (cLa * cab - vaa * cLb)
        # 共分散楕円体の体積の次元正規化は det^(1/6)（標準偏差の幾何平均）。下限分を差し引いて一様面を 0 にする
        vol = np.maximum(np.sqrt(np.cbrt(np.maximum(det, 0.0))) - FC_DELTA, 0.0)
        con = np.sqrt(np.maximum(B[9], 0.0))
        ori = np.maximum(B[10] * B[11] - B[12] * B[12], 0.0) ** 0.25
        fc_maps.append((vol / FC_KAPPA[0] + con / FC_KAPPA[1] + ori / FC_KAPPA[2]) / 3.0)
        # Subband Entropy：輝度 0.84・色度 0.08 ずつ（Rosenholtz 2007）。有効域の画素だけで数える
        if enough:
            entropies.append(0.84 * _entropy_fixed_bins(L_dog[vs], 0.02)
                             + 0.08 * _entropy_fixed_bins((As - B[1])[vs], 0.01)
                             + 0.08 * _entropy_fixed_bins((Bs - B[2])[vs], 0.01))
    fc_map = np.maximum.reduce(fc_maps).astype(np.float32)
    if not enough:
        return fc_map, None, None, valid_share * 100.0
    return fc_map, float(fc_map[vs].mean()), float(np.mean(entropies)), valid_share * 100.0


def detect_filled_pills(arr: np.ndarray, L: np.ndarray, A: np.ndarray, B: np.ndarray,
                        exclude: Sequence[Tuple[int, int, int, int]] = ()) -> List[Dict[str, Any]]:
    """塗りつぶしのピル・バッジ・小ボタン（枠なしの淡色塗りを含む）を検出する。

    Canny は白地に #E9EFF8 のような輝度差 17 階調ほどの淡色塗りの縁をほとんど拾わず、枠を消しただけの
    ピルを見逃していた。そこで「同じ RGB が上下左右に続く平坦な塗り面」を色ごとに連結成分へ分け、
    ・外接矩形が高さ 14〜44px・幅 28〜260px・横長（幅 ≥ 1.2×高さ）で、塗り面が矩形の 40% 以上
    ・2〜4px 外側の地と OKLab 色差 0.015 以上（地そのものではない）
    ・内側に文字がある（塗り色と明度差 0.15 超の画素が 3% 以上で、その 35% 未満しか 5×5 の太い面にならない）
    を満たすものを塗りピルとする（中に塗りの棒がある進捗バーの溝は文字ではないので除く）。横の隣との隙間が 2px 以下のものは連続トラック／マトリクスのセルとして除く。
    戻り値は {x, y, w, h, bordered, delta_e} の辞書のリスト（解析画素）。
    """
    h, w = arr.shape[:2]
    if h < 8 or w < 8:
        return []
    key = (arr[..., 0].astype(np.int64) << 16) | (arr[..., 1].astype(np.int64) << 8) | arr[..., 2]
    # 平坦な画素：左右のどちらか、かつ上下のどちらかに同じ色が続く（文字のアンチエイリアス画素を除く）
    same_r = np.zeros((h, w), dtype=bool)
    same_r[:, :-1] = key[:, :-1] == key[:, 1:]
    same_d = np.zeros((h, w), dtype=bool)
    same_d[:-1] = key[:-1] == key[1:]
    same_l = np.zeros((h, w), dtype=bool)
    same_l[:, 1:] = same_r[:, :-1]
    same_u = np.zeros((h, w), dtype=bool)
    same_u[1:] = same_d[:-1]
    flat = (same_r | same_l) & (same_d | same_u)
    # 色の境目で連結が途切れるよう、隣が別の色の平坦画素である画素を外す（1 回のラベリングで色ごとに分かれる）
    seam = np.zeros((h, w), dtype=bool)
    seam[:, :-1] |= flat[:, 1:] & ~same_r[:, :-1]
    seam[:-1] |= flat[1:] & ~same_d[:-1]
    labels, st = label_components(flat & ~seam, 4)
    if st["area"].size == 0:
        return []
    bw = st["x1"] - st["x0"] + 1
    bh = st["y1"] - st["y0"] + 1
    fill = st["area"] / np.maximum(bw * bh, 1)
    cand = np.flatnonzero((bh >= PILL_H_RANGE[0]) & (bh <= PILL_H_RANGE[1])
                          & (bw >= PILL_W_RANGE[0]) & (bw <= PILL_W_RANGE[1])
                          & (bw >= 1.2 * bh) & (fill >= PILL_MIN_FILL))

    pills: List[Dict[str, Any]] = []
    for i in cand:
        x0, y0, x1, y1 = int(st["x0"][i]), int(st["y0"][i]), int(st["x1"][i]), int(st["y1"][i])
        rect = (x0, y0, x1 - x0 + 1, y1 - y0 + 1)
        if exclude and _box_touches_excluded(rect, exclude, MASK_MARGIN_EDGE):
            continue
        # 塗り色の代表画素（成分の最初の画素）
        sub = labels[y0:y1 + 1, x0:x1 + 1] == i + 1
        ys, xs = np.nonzero(sub)
        py, px = int(ys[0]) + y0, int(xs[0]) + x0
        fl, fa, fb = float(L[py, px]), float(A[py, px]), float(B[py, px])

        # 2〜4px 外側の地（外周リング）と、1〜2px 外側（枠線があればここに乗る）の明度を取る
        def ring(r_in: int, r_out: int) -> Optional[np.ndarray]:
            rx0, ry0 = max(0, x0 - r_out), max(0, y0 - r_out)
            rx1, ry1 = min(w - 1, x1 + r_out), min(h - 1, y1 + r_out)
            m = np.ones((ry1 - ry0 + 1, rx1 - rx0 + 1), dtype=bool)
            m[max(0, y0 - r_in + 1 - ry0):max(0, y1 + r_in - ry0), max(0, x0 - r_in + 1 - rx0):max(0, x1 + r_in - rx0)] = False
            if m.sum() < 8:
                return None
            return np.stack([L[ry0:ry1 + 1, rx0:rx1 + 1][m], A[ry0:ry1 + 1, rx0:rx1 + 1][m],
                             B[ry0:ry1 + 1, rx0:rx1 + 1][m]])

        outer = ring(3, 5)
        inner = ring(1, 2)
        if outer is None or inner is None:
            continue
        ol, oa, ob = (float(np.median(v)) for v in outer)
        de = float(np.sqrt((fl - ol) ** 2 + (fa - oa) ** 2 + (fb - ob) ** 2))
        ink_mask = np.abs(L[y0:y1 + 1, x0:x1 + 1] - fl) > 0.15
        ink = float(ink_mask.mean())
        if de < PILL_MIN_DE or ink < PILL_MIN_INK:
            continue
        # 文字の線は細い。5×5 の窓が丸ごとインクになる画素が多ければ、文字ではなく塗りの棒や図形
        thick = float(min_filter(ink_mask.astype(np.uint8), 5).sum()) / max(1.0, float(ink_mask.sum()))
        if thick >= PILL_MAX_THICK:
            continue
        # 1〜2px 外側の明度が、さらに外の地とも塗り色とも違えば枠線あり
        il = float(np.median(inner[0]))
        bordered = abs(il - ol) > 0.04 and abs(il - fl) > 0.04
        pills.append({"x": rect[0], "y": rect[1], "w": rect[2], "h": rect[3],
                      "bordered": bool(bordered), "delta_e": round(de, 4)})
    if not pills:
        return pills

    # 連続トラック／マトリクスのセル（横の隣との隙間 2px 以下）はピルではないので除く
    p = np.array([[q["x"], q["y"], q["w"], q["h"]] for q in pills], dtype=np.int64)
    x0, y0 = p[:, 0], p[:, 1]
    x1, y1 = x0 + p[:, 2], y0 + p[:, 3]
    v_ov = np.minimum(y1[:, None], y1[None, :]) - np.maximum(y0[:, None], y0[None, :])
    hmin = np.minimum(p[:, 3][:, None], p[:, 3][None, :])
    gap_x = np.maximum(x0[None, :] - x1[:, None], x0[:, None] - x1[None, :])
    same_row = (v_ov >= 0.5 * hmin) & (gap_x >= 0)
    np.fill_diagonal(same_row, False)
    touching = (same_row & (gap_x <= PILL_TRACK_GAP)).any(axis=1)
    return [q for q, t in zip(pills, touching) if not t]


def cluster_pills(pills: List[Dict[str, Any]]) -> List[np.ndarray]:
    """高さがそろったピルを、同じ行の近い隣と、折り返した次の行の近いものでつなぎ、塊ごとの添字を返す。"""
    n = len(pills)
    if n == 0:
        return []
    p = np.array([[q["x"], q["y"], q["w"], q["h"]] for q in pills], dtype=np.float64)
    x0, y0 = p[:, 0], p[:, 1]
    x1, y1 = x0 + p[:, 2], y0 + p[:, 3]
    hh = p[:, 3]
    hmax = np.maximum(hh[:, None], hh[None, :])
    hmin = np.minimum(hh[:, None], hh[None, :])
    similar = hmin >= 0.85 * hmax  # 同じ種類のピルは高さがほぼ同じ（操作ボタンや見出しのバッジは高さが違う）
    gap_x = np.maximum(x0[None, :] - x1[:, None], x0[:, None] - x1[None, :])
    gap_y = np.maximum(y0[None, :] - y1[:, None], y0[:, None] - y1[None, :])
    v_ov = np.minimum(y1[:, None], y1[None, :]) - np.maximum(y0[:, None], y0[None, :])
    reach = 1.6 * hmax + 8.0
    same_row = (v_ov >= 0.5 * hmin) & (gap_x >= PILL_TRACK_GAP + 1) & (gap_x <= reach)
    # 折り返した次の行は行間が詰まっている（低い方の高さの半分＋2px 以内。実画面のピル袋は 7〜8px）。
    # 見出しのバッジや上の操作ボタンはふつう段落の余白（15px 以上）ぶん離れているので、ピル袋の塊に混ぜない
    next_row = (gap_y >= 1) & (gap_y <= 0.5 * hmin + 2.0) & (gap_x <= reach)
    link = similar & (same_row | next_row)
    np.fill_diagonal(link, False)
    # 連結成分（幅優先探索。ピル数は高々数百なので素朴で十分）
    seen = np.zeros(n, dtype=bool)
    clusters: List[np.ndarray] = []
    for s in range(n):
        if seen[s]:
            continue
        stack, members = [s], []
        seen[s] = True
        while stack:
            i = stack.pop()
            members.append(i)
            for j in np.flatnonzero(link[i] & ~seen):
                seen[j] = True
                stack.append(int(j))
        clusters.append(np.array(sorted(members), dtype=np.int64))
    return clusters


def split_toolbar_rows(pills: List[Dict[str, Any]], clusters: List[np.ndarray], w: int,
                       h: int) -> Tuple[List[np.ndarray], List[np.ndarray]]:
    """SOUP_MIN_RUN 個以上の塊を、ピル・スープと「画面上端の独立した 1 行のチップ列」に分ける。

    YouTube 上端のカテゴリ切替（13 個 1 行）のようなナビ用のチップ列は、項目ごとに折り返すメタ情報のピル袋と
    役割が違う。次のすべてを満たす塊だけをツールバーとして除く（ピル総数と密度には残す）。
    ・1 行：最小の高さ ≥ 0.85×最大、中心 y の最大−最小 ≤ 0.25×高さの中央値（隣接対だけで見ると階段状の列も 1 行になる）
    ・x 順の隣との隙間がすべて 3px 以上 (1.6×高さ＋8px) 以下で、外接幅 ≥ 画面幅の 50%、上端 ≤ 画面高の 15%
    ・同じ左端に似た列が反復しない：他の候補塊との高さ中央値の小さい方 s・大きい方 l が s ≥ 0.85l、
      左端の差 ≤ 0.5s、上端の差 ≥ s なら両方を警告対象に残す（カードごとに同じ列が並ぶピル袋は 1 行でも残す）
    ・条件を満たす列が画面内にちょうど 1 本（2 本以上ならどれも外さない）
    「2 行以上だけを塊にする」方式はカード内の 1 行の反復を見逃すので採らない。戻り値は (スープ, ツールバー)。
    """
    cand = [c for c in clusters if c.size >= SOUP_MIN_RUN]
    if not cand:
        return [], []
    geo = []
    for c in cand:
        xs = np.array([pills[i]["x"] for i in c], dtype=np.float64)
        ys = np.array([pills[i]["y"] for i in c], dtype=np.float64)
        ws = np.array([pills[i]["w"] for i in c], dtype=np.float64)
        hs = np.array([pills[i]["h"] for i in c], dtype=np.float64)
        geo.append({"x": xs, "y": ys, "w": ws, "h": hs, "hmed": float(np.median(hs)),
                    "x0": float(xs.min()), "y0": float(ys.min())})
    soup, bars = [], []
    for k, (c, g) in enumerate(zip(cand, geo)):
        hmed = g["hmed"]
        cy = g["y"] + g["h"] / 2.0
        one_row = g["h"].min() >= 0.85 * g["h"].max() and float(cy.max() - cy.min()) <= 0.25 * hmed
        order = np.argsort(g["x"], kind="stable")
        gaps = g["x"][order][1:] - (g["x"][order][:-1] + g["w"][order][:-1])
        spaced = bool(np.all((gaps >= 3.0) & (gaps <= 1.6 * hmed + 8.0)))
        span = float((g["x"] + g["w"]).max() - g["x0"])
        at_top = span >= TOOLBAR_MIN_W * w and g["y0"] <= TOOLBAR_MAX_TOP * h
        repeated = False
        for j, o in enumerate(geo):
            if j == k:
                continue
            s, l = min(hmed, o["hmed"]), max(hmed, o["hmed"])
            if s >= 0.85 * l and abs(g["x0"] - o["x0"]) <= 0.5 * s and abs(g["y0"] - o["y0"]) >= s:
                repeated = True
                break
        (bars if (one_row and spaced and at_top and not repeated) else soup).append(c)
    # 「独立した 1 行」は画面内に 1 本だけのときに限る。上端に複数の列が並ぶならナビとみなさず、すべてスープに戻す
    if len(bars) > 1:
        soup, bars = soup + bars, []
    return soup, bars


def single_top_band(surface: np.ndarray, arr: np.ndarray, n_valid: float) -> Tuple[np.ndarray, Dict[str, Any]]:
    """高彩度の塗り面（C>0.10 の開処理後）から、画面上端の単独のブランド帯 1 本を選ぶ（HN の #ff6600 帯など）。

    8 連結成分のうち「外接幅 ≥ 0.70W・高さ ≤ 0.05H・外接矩形の充填率 ≥ 70%」の成分が画面内にちょうど 1 つあり、
    その上端 ≤ 0.05H、面積 ≤ 有効域の 3%、同じ RGB ビン（各 5bit）が成分の 80% 以上なら、その成分の画素を帯とする。
    帯が 2 本以上ある・下の方にある・色が混ざる・広い面（GOV.UK のヒーロー）は通常どおり数える。
    画像だけでは同形の単発の進捗帯とブランド帯を区別できないので、帯の座標と除外量を必ず JSON に残す。
    戻り値は (帯の画素マスク（無ければ全偽）, 情報)。
    """
    h, w = surface.shape
    none = np.zeros((h, w), dtype=bool)
    lab, st = label_components(surface, 8)
    if st["area"].size == 0:
        return none, {"found": False, "shape_candidates": 0}
    bw = st["x1"] - st["x0"] + 1
    bh = st["y1"] - st["y0"] + 1
    fill = st["area"] / np.maximum(bw * bh, 1)
    shape_ok = np.flatnonzero((bw >= CHROMA_BAND_MIN_W * w) & (bh <= CHROMA_BAND_MAX_H * h)
                              & (fill >= CHROMA_BAND_MIN_FILL))
    info: Dict[str, Any] = {"found": False, "shape_candidates": int(shape_ok.size)}
    if shape_ok.size != 1:
        return none, info
    i = int(shape_ok[0])
    x0, y0 = int(st["x0"][i]), int(st["y0"][i])
    comp = lab == i + 1
    bins = rgb_bin5(arr[comp])
    same = float(np.bincount(bins).max()) / max(1, bins.size)
    info.update({"x": x0, "y": y0, "w": int(bw[i]), "h": int(bh[i]),
                 "area_pct": round(float(st["area"][i]) / n_valid * 100.0, 4), "same_color": round(same, 3)})
    if y0 > CHROMA_BAND_MAX_H * h or st["area"][i] > CHROMA_BAND_MAX_AREA * n_valid or same < CHROMA_BAND_MIN_SAME:
        return none, info
    info["found"] = True
    return comp, info


def _analysis_size(orig_w: int, orig_h: int) -> Tuple[int, int]:
    """解析に使う画素寸法 (幅, 高さ) を返す。MAX_ANALYSIS_PIXELS を超える画像は面積平均で縮小する寸法にする。"""
    if orig_w * orig_h <= MAX_ANALYSIS_PIXELS:
        return orig_w, orig_h
    s = float(np.sqrt(MAX_ANALYSIS_PIXELS / float(orig_w * orig_h)))
    return max(1, int(orig_w * s)), max(1, int(orig_h * s))


def _planned_fft_pixels(w: int, h: int) -> int:
    """解析画素 (w, h) で、FFT ぼかし用にパディングする配列の要素数の最大値を見積もる（配列は作らない）。

    gaussian_blur は上下左右を 4σ ずつ鏡像で埋める。目を細めた像（σ=幅/40、1 面）は横長の画像で、
    混雑度（横 440px 以下へ縮小、σ 最大 12、13 面）は縦長の画像で膨らむので、大きい方を返す。
    """
    def padded(hh: int, ww: int, sigma: float) -> int:
        r = int(np.ceil(4.0 * sigma))
        return _fast_len(hh + 2 * r) * _fast_len(ww + 2 * r)

    squint = padded(h, w, max(0.5, w / SQUINT_SIGMA_DIV))
    s = min(1.0, CLUTTER_MAX_W / float(w))
    sw, sh = max(1, int(round(w * s))), max(1, int(round(h * s)))
    return max(squint, CLUTTER_PLANES * padded(sh, sw, CLUTTER_SIGMA_MAX))


def _check_dimensions(orig_w: int, orig_h: int) -> None:
    """画素を読み込む前・解析配列を作る前に、メモリ不足を招く異常な寸法を入力エラー（ValueError）で拒否する。"""
    if orig_w <= 0 or orig_h <= 0:
        raise ValueError("empty image")
    long_side, short_side = max(orig_w, orig_h), min(orig_w, orig_h)
    if long_side > MAX_SIDE_PX:
        raise ValueError(f"image is {orig_w}x{orig_h}; the longer side exceeds {MAX_SIDE_PX}px")
    if long_side / short_side > MAX_ASPECT_RATIO:
        raise ValueError(f"image is {orig_w}x{orig_h}; the aspect ratio exceeds {MAX_ASPECT_RATIO:.0f}:1")
    w, h = _analysis_size(orig_w, orig_h)
    planned = _planned_fft_pixels(w, h)
    if planned > MAX_FFT_PIXELS:
        raise ValueError(f"image is {orig_w}x{orig_h}; the padded blur buffer would need {planned:,} elements "
                         f"(> {MAX_FFT_PIXELS:,})")


def _load_rgb(src: Any) -> np.ndarray:
    """画像パスまたは配列を (H, W, 3) の uint8 にそろえる。透過は白背景に合成する。

    寸法の検査（_check_dimensions）は画素の読み込みと変換の前に行う。
    """
    if isinstance(src, np.ndarray):
        arr = src
        if arr.ndim not in (2, 3):
            raise ValueError(f"image array must be 2-D or 3-D, got shape {arr.shape}")
        _check_dimensions(int(arr.shape[1]), int(arr.shape[0]))
        if arr.ndim == 2:
            arr = np.stack([arr] * 3, axis=2)
        if arr.shape[2] == 4:
            arr = arr[:, :, :3]
        return np.array(arr, dtype=np.uint8, copy=True, order="C")
    with Image.open(src) as im:
        # ヘッダーの寸法だけで判定し、異常な画像は画素を展開しない
        _check_dimensions(im.size[0], im.size[1])
        im.load()
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            rgba = im.convert("RGBA")
            bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            return np.array(Image.alpha_composite(bg, rgba).convert("RGB"))
        return np.array(im.convert("RGB"))


def _fill_window_corners(arr: np.ndarray) -> bool:
    """Windows 11 の角丸ウィンドウを撮ると四隅に黒い三角（実画面では背後が透ける部分）が残る。

    隅の画素が真っ黒で、対角 8px 内側が黒でない隅だけ、隅から斜め距離 5px 以内を内側の地の色で埋める。
    埋めた隅があれば True を返す（arr を直接書き換える）。
    """
    h, w = arr.shape[:2]
    if h < 16 or w < 16:
        return False
    filled = False
    yy, xx = np.mgrid[0:8, 0:8]
    tri = (yy + xx) <= 5
    for sy, sx in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        rows = slice(0, 8) if sy > 0 else slice(h - 1, h - 9, -1)
        cols = slice(0, 8) if sx > 0 else slice(w - 1, w - 9, -1)
        block = arr[rows, cols]
        if block[0, 0].max() <= 12 and block[7, 7].max() > 40:
            block[tri] = block[7, 7]
            filled = True
    return filled


def _roi_capture(sal: np.ndarray, roi_px: List[Tuple[int, int, int, int]],
                 roi_orig: Sequence[Rect]) -> Optional[Dict[str, Any]]:
    """Task-ROI 焦点一致率。顕著性マップの上位 15% の質量のうち主役領域に入る割合と、面積で割った濃縮度を返す。

    C = Σ_{R∩top} S / Σ_top S（capture_ratio）、a = 面積(R) / 面積(画面)、enrichment = C / a。
    ROI を広げれば C も a も増えるので、面積を広げるだけでは enrichment は上がらない。
    値は計算モデルの顕著性の質量であり、利用者の注視率ではない。マップがほぼ一様なら None。
    """
    if not roi_px:
        return None
    h, w = sal.shape
    total_mass = float(sal.sum())
    if total_mass <= 1e-9 or float(sal.max() - sal.min()) < 1e-6:
        return {"top_fraction": ROI_TOP_FRACTION, "rois": [], "union": None,
                "note": "顕著性マップがほぼ一様なため算出を見送りました"}
    thr = float(np.quantile(sal, 1.0 - ROI_TOP_FRACTION))
    top = sal >= thr
    top_mass = float(sal[top].sum())

    def measure(m: np.ndarray) -> Dict[str, float]:
        area_share = float(m.mean())
        cap = float(sal[top & m].sum()) / top_mass if top_mass > 0 else 0.0
        mass = float(sal[m].sum()) / total_mass
        return {"area_share": round(area_share, 4), "capture_ratio": round(cap, 4),
                "enrichment": round(cap / area_share, 3) if area_share > 0 else 0.0,
                "mass_share": round(mass, 4), "mass_lift": round(mass / area_share, 3) if area_share > 0 else 0.0}

    rois = []
    union = np.zeros((h, w), dtype=bool)
    for (x0, y0, x1, y1), orig in zip(roi_px, roi_orig):
        m = np.zeros((h, w), dtype=bool)
        m[y0:y1, x0:x1] = True
        union |= m
        rois.append({"rect": list(orig), **measure(m)})
    return {"top_fraction": ROI_TOP_FRACTION, "rois": rois, "union": measure(union),
            "note": "計算モデルの顕著性の質量であり、利用者の注視率ではない"}


def audit_image(src: Any, profile: str = "workspace", masks: Optional[Sequence[Rect]] = None,
                rois: Optional[Sequence[Rect]] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """1 枚の画像を監査し、(JSON 用レポート, 診断シート用の中間マップ) を返す。

    masks（写真・動画サムネ・UGC などの除外域）は計算後の集計からだけ外す。顕著性と ROI は人が実際に
    見る原画全体で測る（写真が操作を圧倒している問題を隠さないため）。
    """
    t0 = time.perf_counter()
    profile = resolve_profile(profile)
    masks = list(masks or [])
    rois = list(rois or [])
    # 寸法の異常は _load_rgb が画素を展開する前に拒否する（極端な縦横比での巨大な FFT 配列を作らない）
    arr = _load_rgb(src)
    orig_h, orig_w = arr.shape[:2]

    # 巨大な画像は計算時間を抑えるため面積平均で縮小してから解析する
    nw, nh = _analysis_size(orig_w, orig_h)
    if (nw, nh) != (orig_w, orig_h):
        arr = np.array(Image.fromarray(arr).resize((nw, nh), Image.Resampling.BOX))
    h, w = arr.shape[:2]
    # 座標の変換は実際の縮小後の寸法から求めた x・y 別の倍率で行う（往復とも同じ倍率）。
    # JSON の analysis_scale は実際の面積比の平方根
    scale_x, scale_y = w / float(orig_w), h / float(orig_h)
    analysis_scale = float(np.sqrt(scale_x * scale_y))
    total = float(h * w)
    mpx = total / 1e6
    preprocess: List[str] = []
    if _fill_window_corners(arr):
        preprocess.append("win11_corner_fill")

    # ---- 領域：除外マスクと主役 ROI を解析画素へ ---------------------------------------
    mask_px = _scale_rects(masks, orig_w, orig_h, w, h)
    roi_px = _scale_rects(rois, orig_w, orig_h, w, h)
    valid_maps = {name: ~_rect_mask(mask_px, h, w, margin) for name, margin in VALID_FAMILIES}
    v_edge, v_color, v_apca, v_field = (valid_maps[k] for k in ("edge", "color", "apca", "field"))
    # 近傍込みの有効域を系統ごとに検査する。空に近い有効域を原画全体で代用して合否を出すと、
    # 除外域の指定だけで塊 0 個（degenerate_flat）や文字核 0（degenerate_blank）の誤った失格になる
    valid_by_family = {name: float(m.mean() * 100.0) for name, m in valid_maps.items()}
    short = [f"{name} (margin {margin}px) {valid_by_family[name]:.1f}%"
             for name, margin in VALID_FAMILIES if valid_by_family[name] < MIN_VALID_PCT]
    if short:
        raise ValueError(f"masks leave less than {MIN_VALID_PCT:.0f}% of the image for: {', '.join(short)}")
    valid_pct = valid_by_family["edge"]
    n_edge_valid = max(1.0, float(v_edge.sum()))
    n_color_valid = max(1.0, float(v_color.sum()))
    mpx_valid = n_edge_valid / 1e6

    # ---- 色空間の準備 -------------------------------------------------------
    # 明度 L は元画素から取る。色（a, b, C, h）は ClearType のサブピクセル色にじみ（文字縁の橙・青）を
    # 打ち消すため、線形光で水平 3 画素を平均してから求める（通常の視距離で目が積分する幅に相当）
    gray = (arr.astype(np.float32) @ np.array([0.299, 0.587, 0.114], dtype=np.float32))
    lin = srgb_to_linear(arr)
    # 平均前の a・b は高彩度面の厚み判定（細い線を落とす開処理）にだけ使う。先に平均すると縦の細線が太る
    L, a_raw, b_raw = linear_to_oklab(lin)
    C_raw = np.sqrt(a_raw * a_raw + b_raw * b_raw)
    lp = np.pad(lin, ((0, 0), (1, 1), (0, 0)), mode="edge")
    lin_merged = (lp[:, :-2] + lp[:, 1:-1] + lp[:, 2:]) / 3.0
    _, A, Bc = linear_to_oklab(lin_merged)
    C = np.sqrt(A * A + Bc * Bc)
    Hdeg = np.mod(np.degrees(np.arctan2(Bc, A)), 360.0)
    # 有効域は上で系統ごとに 10% 以上あると確かめたので、原画全体への代用はしない
    is_light = float(np.median(L[v_color])) >= 0.5

    # ---- M1：目を細めた像のチャンク分離と枠の入れ子 ----------------------------
    sigma_sq = max(0.5, w / SQUINT_SIGMA_DIV)
    blur_L = gaussian_blur(L, sigma_sq)
    field = blur_L[v_field]
    bg_L = float(np.median(field))
    # 図の画素 D を画面全体で作り、有効域との積を塊にする。塊の面積下限は画面全体の 0.5% に固定する
    # （有効域基準だとマスクで分母が縮み、細切れの断片まで塊に数えて YouTube で 6→12 個に増えた）
    fig_all = np.abs(blur_L - bg_L) > 0.035
    fg_sq = fig_all & v_field
    lab_sq, st_sq = label_components(fg_sq, 8)
    chunk_ok = st_sq["area"] >= 0.005 * total
    # 白紙化ゲート（degenerate_flat）は従来どおり有効域基準の下限で塊ゼロを判定する
    legacy_chunks = int((st_sq["area"] >= 0.005 * max(1.0, float(v_field.sum()))).sum())
    # 分断の疑い：同じ親（マスク前の連結成分）から 2 個以上の塊が残るか、ぼかし系の有効域が半分未満
    squint_split = bool(mask_px) and valid_by_family["field"] < SQUINT_MIN_FIELD * 100.0
    if mask_px and chunk_ok.any() and not squint_split:
        lab_all, _ = label_components(fig_all, 8)
        parent = np.zeros(st_sq["area"].size + 1, dtype=np.int64)
        parent[lab_sq[fg_sq]] = lab_all[fg_sq]  # 子は親に含まれる連結成分なので、どの画素でも同じ親になる
        kept_parents = parent[1:][chunk_ok]
        squint_split = bool(np.unique(kept_parents).size < kept_parents.size)
    order = np.argsort(-st_sq["area"][chunk_ok], kind="stable")
    chunk_boxes = [
        (int(st_sq["x0"][chunk_ok][i]), int(st_sq["y0"][chunk_ok][i]),
         int(st_sq["x1"][chunk_ok][i] - st_sq["x0"][chunk_ok][i] + 1),
         int(st_sq["y1"][chunk_ok][i] - st_sq["y0"][chunk_ok][i] + 1),
         int(st_sq["area"][chunk_ok][i]))
        for i in order
    ]
    chunk_areas = np.array([c[4] for c in chunk_boxes], dtype=np.float64)
    dominance = float(chunk_areas[0] / chunk_areas.sum()) if chunk_areas.size else 0.0
    squint_dyn = float(np.percentile(field, 95) - np.percentile(field, 5))

    edges = canny(gray, 35.0, 110.0)
    # 画像外周 2px のエッジは捨てる（OS が描くウィンドウ枠の 1px 線で、端の勾配も不定なため）
    edges[:2, :] = False
    edges[-2:, :] = False
    edges[:, :2] = False
    edges[:, -2:] = False
    boxes = detect_boxes(edges, mask_px)
    max_nest = int(boxes[:, 4].max()) if boxes.size else 0
    # 長い直線エッジ（水平 41px・垂直 25px 以上）を構造罫線とみなす（形態学的オープニング）。
    # 数えるのは勾配が Canny の強エッジ閾値（110）を超える「はっきり見える線」だけにする。
    # |Lc|≲15 の極薄の区切り線は推奨される表現で、枠線地獄として罰すると矛盾するため
    sgx, sgy = sobel(gray)
    e8 = (edges & (np.abs(sgx) + np.abs(sgy) > 110.0)).astype(np.uint8)
    h_lines = _window_extreme(_window_extreme(e8, 41, 1, np.minimum), 41, 1, np.maximum)
    v_lines = _window_extreme(_window_extreme(e8, 25, 0, np.minimum), 25, 0, np.maximum)
    border_mask = ((h_lines > 0) | (v_lines > 0)) & v_edge
    border_line_pct = float(border_mask.sum() / n_edge_valid * 100.0)

    # ---- M2：OKLab 3 チャネルのスペクトル残差顕著性（原画全体） ----------------------------
    # 残差法は振幅に依存しない（ほぼ一様なチャネルの丸め誤差も最大 1 に増幅される）。そこで
    # Itti-Koch の正規化にならい各チャネルを最大 1 にそろえたうえで、チャネル内の明暗・色差の幅
    # （P99.9−P0.1、OKLab 単位）が 0.10 に満たないチャネルだけを比例で弱め、ほぼ一様なチャネルは外す。
    # 窓枠の偽ピーク対策：入力の外周 2px（OS の窓枠線）を内側の値で置き換え、出力は端 3% を減衰させる。
    # 縮小マップは横 128px が基本。極端に縦長の画像で高さが膨らみ FFT が巨大化しないよう、長辺は 256px までにする
    tw = 128
    th = max(1, int(round(h * tw / float(w))))
    if th > 256:
        th, tw = 256, max(1, int(round(w * 256.0 / h)))
    sal_small = np.zeros((th, tw), dtype=np.float32)
    for ch, wt in ((L, 0.50), (A, 0.25), (Bc, 0.25)):
        small = resize_float(_neutralize_frame(ch), tw, th, Image.Resampling.BOX)
        lo_v, hi_v = np.percentile(small, [0.1, 99.9])
        gain = min(1.0, float(hi_v - lo_v) / 0.10)
        if gain < 0.02:
            continue
        sal_small += wt * gain * _spectral_residual(small)
    sal_small *= _edge_taper(th, tw)
    peak = float(sal_small.max())
    if peak > 0:
        sal_small /= peak
    s_sorted = np.sort(sal_small.ravel()).astype(np.float64)
    n_px = s_sorted.size
    s_sum = float(s_sorted.sum())
    sal_gini = (float(2.0 * np.sum(np.arange(1, n_px + 1) * s_sorted) / (n_px * s_sum) - (n_px + 1.0) / n_px)
                if s_sum > 1e-12 else 0.0)
    lab_hot, st_hot = label_components(sal_small > 0.45, 8)
    hot_peaks: List[Tuple[int, int, float]] = []
    min_hot = max(1.0, 0.0005 * sal_small.size)
    for lid in np.flatnonzero(st_hot["area"] >= min_hot) + 1:
        vals = np.where(lab_hot == lid, sal_small, -1.0)
        py, px = np.unravel_index(int(np.argmax(vals)), vals.shape)
        hot_peaks.append((int(round((px + 0.5) * w / tw - 0.5)), int(round((py + 0.5) * h / th - 0.5)),
                          float(sal_small[py, px])))
    hot_peaks.sort(key=lambda p: p[2], reverse=True)
    # 顕著性重心まわりの重み付き RMS 距離（対角線長で正規化）
    if s_sum > 1e-12:
        yy, xx = np.mgrid[0:th, 0:tw].astype(np.float64)
        xx = (xx + 0.5) * w / tw
        yy = (yy + 0.5) * h / th
        wsum = float(sal_small.sum())
        cx, cy = float((sal_small * xx).sum() / wsum), float((sal_small * yy).sum() / wsum)
        sal_spread = float(np.sqrt((sal_small * ((xx - cx) ** 2 + (yy - cy) ** 2)).sum() / wsum)
                           / np.hypot(w, h))
    else:
        sal_spread = 0.0
    sal_full = np.clip(resize_float(sal_small, w, h, Image.Resampling.BICUBIC), 0.0, 1.0)
    roi_capture = _roi_capture(sal_full, roi_px, rois)
    mask_union = _rect_mask(mask_px, h, w, 0)
    sal_mass_in_masks = (float(sal_full[mask_union].sum() / max(1e-9, float(sal_full.sum())))
                         if mask_px else 0.0)

    # ---- M3：視覚的混雑度（集計は有効域だけ） -----------------------------------------------
    # 集計域は除外域の周囲 1px だけ外して渡し、_clutter の中でぼかしの支持域ぶん収縮する
    fc_small, fc_mean, subband_ent, clutter_valid_pct = _clutter(L, A, Bc, ~_rect_mask(mask_px, h, w, 1))
    edges_v = edges & v_edge
    edge_density_pct = float(edges_v.sum() / n_edge_valid * 100.0)
    near = box_mean(edges.astype(np.float32), 15, 15) * 225.0
    n_edge = int(edges_v.sum())
    contour_congestion = float(((near > 22.5) & edges_v).sum() / max(1, n_edge))

    # ---- M4：APCA 文字ストローク核のコントラスト -----------------------------------
    # 17×17 の閉演算で「明るい背景」、開演算で「暗い背景」を推定する（文字より太い窓で文字だけ消す）
    bg_light = min_filter(max_filter(arr, 17), 17)
    bg_dark = max_filter(min_filter(arr, 17), 17)
    # 周囲 17×17 の平均が最大値と最小値のどちらに近いかで、その場所の地が明るいか暗いかを決める
    # （明るい地の暗い文字だけ、暗い地の明るい文字だけを拾い、文字間の白い隙間を誤検出しない）
    loc_max, loc_min = max_filter(gray, 17), min_filter(gray, 17)
    loc_mean = box_mean(gray, 17, 17).astype(np.float32)
    light_surface = (loc_mean - loc_min) >= (loc_max - loc_mean)
    af = arr.astype(np.float32)
    dist_light = np.sqrt(((af - bg_light) ** 2).sum(axis=2))
    dist_dark = np.sqrt(((af - bg_dark) ** 2).sum(axis=2))
    # 芯：3×3 の局所極値。細さの条件：3px 以内に地の色に近い画素がある（太い面の内部は文字ではない）
    dark_cores = (light_surface & (gray == min_filter(gray, 3)) & (dist_light > 22.0)
                  & (max_filter(gray, 7) - gray > 22.0) & v_apca)
    light_cores = ((~light_surface) & (gray == max_filter(gray, 3)) & (dist_dark > 22.0)
                   & (gray - min_filter(gray, 7) > 22.0) & v_apca)
    # 1px 罫線は 3×3 の局所極値として文字核に混ざる（GitHub の表の行罫線 #d1d9e0 は |Lc|=20.5 で濁り帯に入った）。
    # 同じ極性の核が横 41px・縦 25px 以上まっすぐ続く部分を、明暗の核それぞれから除く。短い線・破線・文字は残る
    def drop_line_cores(cores: np.ndarray) -> Tuple[np.ndarray, int]:
        line = (binary_open(cores, 1, APCA_LINE_RUN_H) | binary_open(cores, APCA_LINE_RUN_V, 1)) & cores
        return cores & ~line, int(line.sum())

    dark_cores, n_line_dark = drop_line_cores(dark_cores)
    light_cores, n_line_light = drop_line_cores(light_cores)
    line_cores = n_line_dark + n_line_light
    fg_pts = np.concatenate([arr[dark_cores], arr[light_cores]], axis=0)
    bg_pts = np.concatenate([bg_light[dark_cores], bg_dark[light_cores]], axis=0)
    apca_map = np.full((h, w), -1.0, dtype=np.float32)
    n_cores = int(fg_pts.shape[0])
    if n_cores:
        abs_lc = np.abs(apca_lc(fg_pts, bg_pts))
        apca_high_pct = float((abs_lc >= 75.0).mean() * 100.0)
        apca_mud_pct = float(((abs_lc >= 20.0) & (abs_lc < 45.0)).mean() * 100.0)
        # |Lc|<20 は濁り帯に入らない極薄の核（補助値。核の抽出自体が極薄の文字を拾いにくい点に注意）
        apca_low_pct = float((abs_lc < 20.0).mean() * 100.0)
        apca_p50, apca_p90 = float(np.percentile(abs_lc, 50)), float(np.percentile(abs_lc, 90))
        n_dark = int(dark_cores.sum())
        apca_map[dark_cores] = abs_lc[:n_dark]
        apca_map[light_cores] = abs_lc[n_dark:]
    else:
        apca_high_pct = apca_mud_pct = apca_low_pct = apca_p50 = apca_p90 = 0.0
    core_pct = n_cores / max(1.0, float(v_apca.sum())) * 100.0

    # ---- M5：OKLCH 色彩規律と彩度負荷（クローム＝有効域） ---------------------------------------
    chrom = (C > 0.040) & v_color
    chroma_presence_pct = float(chrom.sum() / n_color_valid * 100.0)

    def hue_stats(offset: float) -> Tuple[int, float, np.ndarray]:
        hist = np.histogram(np.mod(Hdeg[chrom] - offset, 360.0), bins=12, range=(0.0, 360.0),
                            weights=C[chrom])[0]
        tot = float(hist.sum())
        if tot <= 0:
            return 0, 0.0, hist
        q = hist / tot
        nz = q[q > 0]
        return int((q > 0.05).sum()), float(-(nz * np.log2(nz)).sum()), hist

    # 30° 刻みのセクタ境界で 1 つの色相群が 2 つに割れないよう、0° と 15° ずらしの少ない方を採る
    k0, e0, hist0 = hue_stats(0.0)
    k15, e15, _ = hue_stats(15.0)
    active_hue_sectors = min(k0, k15)
    hue_entropy = min(e0, e15)
    # 高彩度「面」：元画素の彩度で 3×3 の開処理を通る厚みのある塗りだけを残し、最後に水平平均後の C で色にじみを抑える。
    # 1〜2px のリンク文字・細いアイコン・進捗線は面積に入らない（v2.0 は Wikipedia のリンク文字で失格にしていた）。
    # 色相数・有彩色率は従来の C のまま（開処理を波及させない）。全画素の値は *_pixel_pct に残す
    surf_hi = binary_open(v_color & (C_raw > 0.10), CHROMA_OPEN_K, CHROMA_OPEN_K) & (C > 0.10)
    surf_neon = binary_open(v_color & (C_raw > 0.15), CHROMA_OPEN_K, CHROMA_OPEN_K) & (C > 0.15)
    # 上端の単独ブランド帯は C>0.10 の面から 1 度だけ選び、両方の閾値から同じ画素を引く（neon ≤ hi を保つ）
    top_band, band_info = single_top_band(surf_hi, arr, n_color_valid)
    chroma_hi_pct = float((surf_hi & ~top_band).sum() / n_color_valid * 100.0)
    chroma_neon_pct = float((surf_neon & ~top_band).sum() / n_color_valid * 100.0)
    band_info["hi_before_pct"] = round(float(surf_hi.sum() / n_color_valid * 100.0), 4)
    band_info["neon_before_pct"] = round(float(surf_neon.sum() / n_color_valid * 100.0), 4)
    chroma_hi_pixel_pct = float(((C > 0.10) & v_color).sum() / n_color_valid * 100.0)
    chroma_neon_pixel_pct = float(((C > 0.15) & v_color).sum() / n_color_valid * 100.0)
    # 上端帯を除いた C>0.15 の全画素率（細い線・文字を含む）。面積に入らない細線の多用を調査メモで知らせる
    chroma_neon_stroke_pct = float(((C > 0.15) & v_color & ~top_band).sum() / n_color_valid * 100.0)

    # 局所の平坦さ（9×9 の明度・彩度の標準偏差）は余白（M6）と薄色面の地色推定で共有する
    sd_L = np.sqrt(np.maximum(box_mean(L * L, 9, 9) - box_mean(L, 9, 9) ** 2, 0.0))
    sd_C = np.sqrt(np.maximum(box_mean(C * C, 9, 9) - box_mean(C, 9, 9) ** 2, 0.0))
    ws_mask = (sd_L < 0.008) & (sd_C < 0.008)

    # 薄色面：まず従来の絶対条件（明画面 L>0.85・暗画面 L<0.30、0.018<C≤0.075）で候補を取り、
    # 平坦画素の最多 RGB ビン（各 5bit、同数なら小さい番号）の a・b 中央値を地色として、地色との色度差 0.015 以上だけ数える。
    # Tailwind の地 #030712 や GitHub Dark のヘッダー #010409 のような青みの黒い地そのものを「塗った面」と数えない。
    # 色度差なので明度だけ違う無彩色カードは数えず、同じ彩度で色相が違う状態ティントは数える。
    # 最多ビンが有効域の 10% 未満なら地色不明として従来値を使う（n/a にすると地の無いスロップが素通りするため）
    tint_cand = ((L > 0.85) if is_light else (L < 0.30)) & (C > 0.018) & (C <= 0.075) & v_color
    tint_legacy_pct = float(tint_cand.sum() / n_color_valid * 100.0)
    flat = ws_mask & v_color
    bins = rgb_bin5(arr)
    bin_count = np.bincount(bins[flat], minlength=32768)
    bg_bin = int(np.argmax(bin_count))
    bg_support = float(bin_count[bg_bin]) / n_color_valid
    tint_bg: Dict[str, Any] = {"known": False, "bin": None, "rgb": None, "ab": None, "chroma": None, "subtracted": False,
                               "support": round(bg_support, 4), "legacy_pct": round(tint_legacy_pct, 4)}
    tint_mask = tint_cand
    if bg_support >= TINT_BG_MIN_SUPPORT:
        bg_px = flat & (bins == bg_bin)
        a0, b0 = float(np.median(A[bg_px])), float(np.median(Bc[bg_px]))
        rgb0 = np.median(arr[bg_px], axis=0).astype(int)
        tint_bg.update({"known": True, "bin": bg_bin, "rgb": "#{:02x}{:02x}{:02x}".format(*rgb0),
                        "ab": [round(a0, 5), round(b0, 5)], "chroma": round(float(np.hypot(a0, b0)), 4)})
        # 明画面で最多の平坦色そのものが薄色（C>0.018）なら、全面パステルの地か、同じ色のカードが地より広く覆って
        # 地色を乗っ取った状態なので差し引かない。救うのは暗色 UI の青みの黒い地（暗画面）と無彩色の地だけ
        tint_bg["subtracted"] = not (is_light and float(np.hypot(a0, b0)) > 0.018)
        if tint_bg["subtracted"]:
            tint_mask = tint_cand & (np.hypot(A - a0, Bc - b0) >= TINT_MIN_DAB)
    tinted_surface_pct = float(tint_mask.sum() / n_color_valid * 100.0)

    # ---- M6：余白・整列・重心バランス ----------------------------------------------
    whitespace_pct = float((ws_mask & v_color).sum() / n_color_valid * 100.0)
    align_eff, left_rails, unaligned = alignment_efficiency(boxes)
    ink = ~ws_mask & v_color
    wl, wr = float(ink[:, : w // 2].sum()), float(ink[:, w // 2:].sum())
    wt, wb = float(ink[: h // 2].sum()), float(ink[h // 2:].sum())
    balance = 1.0 - 0.5 * (abs(wl - wr) / (wl + wr + 1e-9) + abs(wt - wb) / (wt + wb + 1e-9))

    # ---- M7：視覚的選択肢密度（枠付き箱・塗りピル・ピル・スープ） ------------------------------
    # 個数の密度は検出数（マスク済み）を画面全体の Mpx で割る。有効域で割るとマスクで分母だけが縮み、
    # 写真の多い画面ほど密度が水増しされた（YouTube で箱 18→33/Mpx）。有効域基準の局所密度は補助値に残す
    box_density_mpx = float(len(boxes) / mpx)
    box_density_local_mpx = float(len(boxes) / mpx_valid)
    if len(boxes):
        bw_, bh_ = boxes[:, 2], boxes[:, 3]
        pill_box = (bh_ >= 16) & (bh_ <= 36) & (bw_ >= 36) & (bw_ <= 200) & (bw_ / bh_ >= 1.5)
    else:
        pill_box = np.zeros(0, dtype=bool)
    framed_pill_density_mpx = float(pill_box.sum() / mpx)
    fitts_crowded = _fitts_crowded_ratio(boxes, pill_box)
    pills = detect_filled_pills(arr, L, A, Bc, mask_px)
    clusters = cluster_pills(pills)
    # 上端の独立した 1 行のチップ列はスープから外す（ピル総数・密度には残す）
    soup, toolbars = split_toolbar_rows(pills, clusters, w, h)

    def cluster_rect(c: np.ndarray) -> Dict[str, int]:
        xs0 = min(pills[i]["x"] for i in c)
        ys0 = min(pills[i]["y"] for i in c)
        xs1 = max(pills[i]["x"] + pills[i]["w"] for i in c)
        ys1 = max(pills[i]["y"] + pills[i]["h"] for i in c)
        return {"x": xs0, "y": ys0, "w": xs1 - xs0, "h": ys1 - ys0, "count": int(c.size)}

    soup_info = [cluster_rect(c) for c in sorted(soup, key=lambda c: -c.size)]
    toolbar_info = [cluster_rect(c) for c in toolbars]
    pills_in_soup = int(sum(c.size for c in soup))
    pill_area_pct = float(sum(q["w"] * q["h"] for q in pills) / n_edge_valid * 100.0)

    # ---- 指標の参考帯に対する位置 ------------------------------------------------------
    # 分断の疑いがある塊数は参考値として supplemental にだけ残し、帯の判定と前後差は n/a にする
    raw: Dict[str, Optional[float]] = {
        "squint_chunks": None if squint_split else float(len(chunk_boxes)),
        "border_line_pct": border_line_pct,
        "max_nest_depth": float(max_nest),
        "saliency_gini": sal_gini,
        "saliency_hotspots": float(len(hot_peaks)),
        "feature_congestion": fc_mean,
        "subband_entropy": subband_ent,
        "edge_density_pct": edge_density_pct,
        "apca_high_pct": apca_high_pct if n_cores else None,
        "apca_mud_pct": apca_mud_pct if n_cores else None,
        "active_hue_sectors": float(active_hue_sectors),
        "chroma_hi_pct": chroma_hi_pct,
        "chroma_neon_pct": chroma_neon_pct,
        "tinted_surface_pct": tinted_surface_pct,
        "whitespace_pct": whitespace_pct,
        "align_efficiency": align_eff,
        "box_density_mpx": box_density_mpx,
        "filled_pill_density_mpx": float(len(pills) / mpx),
        "pill_soup_clusters": float(len(soup)),
    }
    bounds_map = PROFILES[profile]
    metrics: Dict[str, Dict[str, Any]] = {}
    for key, group, ja, en, fmt, unit in METRICS:
        val = raw[key]
        lf, li, ui, uf = bounds_map[key]
        n_band = BAND_N[profile][key]
        entry: Dict[str, Any] = {"group": group, "label": ja, "label_en": en, "unit": unit,
                                 "advisory_band": [lf, li, ui, uf],
                                 # 帯の出どころ：名作 UI の実測 n 件で較正したか、標本不足で旧仮説のままか
                                 "band_basis": f"measured n={n_band}" if n_band >= 3 else "provisional",
                                 "better": "lower" if lf is None else "band"}
        if val is None:
            # n/a の理由を残す（ゼロや改善に換算させない）
            entry.update({"value": None, "band": "n/a", "delta_to_band": None, "na_reason": NA_REASONS[key]})
        else:
            band, delta = band_position(val, bounds_map[key])
            entry.update({"value": round(float(val), 4), "band": band, "delta_to_band": round(delta, 4)})
        metrics[key] = entry

    # ---- 判定：絶対失格ゲート → 警告 → 調査メモ -----------------------------------------
    # 失格は参考帯の位置ではなく、丸める前の値と失格線の直接比較で決める
    hard_fails: List[Dict[str, Any]] = hard_gate_hits(raw, profile)
    # 退行ゲート：白紙化・巨大単色面・ノイズ化など、数値をごまかす画面を失格にする
    if whitespace_pct > GATE_WHITESPACE_MAX or edge_density_pct < GATE_EDGE_MIN or core_pct < GATE_CORE_MIN:
        hard_fails.append({"id": "degenerate_blank", "metric": None, "value": None, "threshold": None,
                           "message": "空白・情報欠落（余白過多・エッジ消失・文字核の欠如のいずれか）"})
    # 塊ゼロの判定は従来どおり有効域基準の面積下限で行う（帯判定を n/a にしても白紙化は見逃さない）
    if legacy_chunks == 0 or squint_dyn < GATE_MACRO_DL_MIN:
        hard_fails.append({"id": "degenerate_flat", "metric": None, "value": None, "threshold": None,
                           "message": "目を細めた像に図と地の明度差がない（塊が 0 個または ΔL_macro < 0.030）"})

    warnings: List[Dict[str, Any]] = []
    if soup:
        biggest = soup_info[0]["count"]
        warnings.append({"id": "pill_soup", "metric": "pill_soup_clusters", "value": len(soup),
                         "message": f"同形の塗りピルが {SOUP_MIN_RUN} 個以上つながる塊が {len(soup)} 箇所"
                                    f"（最大 {biggest} 個、計 {pills_in_soup} 個）。枠を消しただけのピル袋の可能性"})
    # マスク依存：画面全体の密度は失格線の下だが、有効域基準の局所密度は超える。マスクで薄めただけの可能性があり、改善扱いにしない
    box_gate = bounds_map["box_density_mpx"][3]
    if mask_px and box_density_mpx < box_gate <= box_density_local_mpx:
        warnings.append({"id": "mask_dependent_density", "metric": "box_density_mpx",
                         "value": round(box_density_local_mpx, 1),
                         "message": f"有効域だけで見た枠付き箱の密度 {box_density_local_mpx:.1f}/Mpx が失格線 {box_gate:g} を超えています"
                                    f"（画面全体では {box_density_mpx:.1f}/Mpx）。マスクで薄めただけでないか確認してください"})
    investigate: List[Dict[str, Any]] = []
    failed_metrics = {hf["metric"] for hf in hard_fails}
    for key in METRIC_KEYS:
        m = metrics[key]
        # ピル反復塊は pill_soup 警告で、失格した指標は hard_fails で扱う
        if m["band"] in ("within", "n/a") or key in failed_metrics or key == "pill_soup_clusters":
            continue
        direction = "too_low" if m["band"] in ("below", "far_below") else "too_high"
        item = {"metric": key, "value": m["value"], "band": m["band"], "advisory_band": m["advisory_band"],
                "message": REMEDIATIONS.get((key, direction), "")}
        # v2.1.1：較正標本のない指標（BAND_N=0、旧仮説帯のまま）は、大きく外れても警告に上げず調査メモにとどめる。
        # 標本外の GitHub 画面で、枠付き箱 8 個の画面が目視でそろっていても整列 0.0 になり、未較正の帯で WARN を出していた
        if m["band"].startswith("far_") and BAND_N[profile][key] > 0:
            warnings.append({"id": "far_outside_band", **item})
        elif m["band"].startswith("far_"):
            item["uncalibrated"] = True
            item["message"] = "参考帯は較正標本のない旧仮説のため、大きく外れても警告にしません。" + item["message"]
            investigate.append(item)
        else:
            investigate.append(item)
    # 幾何学の条件だけで集計から外した部分は、意味（ブランド帯・ナビ列か）を画像からは確かめられないので、
    # 外した事実と量を調査メモに出して目視を促す（無言で免除しない）
    neon_gate = bounds_map["chroma_neon_pct"][3]
    if band_info["found"]:
        investigate.append({"metric": "chroma_neon_pct", "value": band_info["neon_before_pct"], "band": "exempted",
                            "advisory_band": metrics["chroma_neon_pct"]["advisory_band"],
                            "message": "画面上端の単独の高彩度帯 1 本を彩度の面積から別計上しました（上の値は別計上前）。"
                                       "ブランド帯でなく装飾・進捗の帯なら、数え直して判断してください"})
    if toolbar_info:
        investigate.append({"metric": "pill_soup_clusters", "value": float(len(toolbar_info)), "band": "exempted",
                            "advisory_band": metrics["pill_soup_clusters"]["advisory_band"],
                            "message": f"画面上端の独立した 1 行のチップ列（{toolbar_info[0]['count']} 個）をピル・スープから外しました。"
                                       "ナビ・カテゴリ切替でなくカード内のピル袋なら、スープとして扱ってください"})
    # 細い高彩度の線・文字：面積（3×3 の開処理後）には入らないが、全画素では失格線を超えている
    if chroma_neon_stroke_pct >= neon_gate > chroma_neon_pct:
        investigate.append({"metric": "chroma_neon_pct", "value": round(chroma_neon_stroke_pct, 4), "band": "thin_strokes",
                            "advisory_band": metrics["chroma_neon_pct"]["advisory_band"],
                            "message": f"C>0.15 の細い線・文字が全画素で {chroma_neon_stroke_pct:.2f}%（失格線 {neon_gate:g} 以上）あります。"
                                       "リンク文字の集まりか、ネオン調の細線・輪郭の多用かを目視で確かめてください"})
    if roi_capture is not None and roi_capture["union"] is not None and roi_capture["union"]["enrichment"] < 1.0:
        warnings.append({"id": "roi_capture_low", "metric": None, "value": roi_capture["union"]["enrichment"],
                         "message": "主役領域（--roi）に顕著性上位 15% が面積相応に集まっていません"
                                    "（enrichment < 1）。競合する装飾・高彩度の面を確認してください"})
    if profile != "editorial" and chroma_presence_pct < GATE_CHROMA_PRESENCE_MIN:
        warnings.append({"id": "chroma_absent", "metric": None, "value": round(chroma_presence_pct, 3),
                         "message": "有彩色がほぼ無い（C>0.04 が 0.15% 未満）。状態の色分けまで消していないか確認してください"})

    # 解析画素から元画像の座標へ戻す（_scale_rects と同じ x・y 別の倍率を使う）
    def _ox(v: float) -> int:
        return int(round(v / scale_x))

    def _oy(v: float) -> int:
        return int(round(v / scale_y))

    report: Dict[str, Any] = {
        "tool": "ui_vision_audit",
        "version": TOOL_VERSION,
        "file": str(src) if not isinstance(src, np.ndarray) else "<array>",
        "profile": profile,
        "resolution": {"width": orig_w, "height": orig_h, "megapixels": round(orig_w * orig_h / 1e6, 3)},
        "analysis_scale": round(analysis_scale, 4),
        "analysis_size": {"width": w, "height": h},
        "preprocess": preprocess,
        "polarity": "light-mode" if is_light else "dark-mode",
        "calibration": {"date": CALIBRATION["date"], "label": CALIBRATION["label"],
                        "samples": CALIBRATION["samples"][profile]},
        "elapsed_ms": 0.0,
        "gate_status": "PASS",
        "hard_fails": hard_fails,
        "warnings": warnings,
        "investigate": investigate,
        "regions": {
            "masks": [list(r) for r in masks],
            "rois": [list(r) for r in rois],
            "excluded_pct": round(100.0 - valid_pct, 2),
            "valid_pct": round(valid_pct, 2),
            # 近傍の幅（エッジ 3px・色 6px・APCA 16px・ぼかし 24px）ごとの有効域 %
            "valid_pct_by_family": {k: round(v, 2) for k, v in valid_by_family.items()},
            # どれかの系統の有効域が 80% 未満なら、塊数・余白・エッジなど分布で測る値はマスクに敏感（参考扱い）
            "mask_sensitive": bool(mask_px) and min(valid_by_family.values()) < MASK_SENSITIVE_PCT,
        },
        "pill_soup": {
            "filled_pill_count": len(pills),
            "borderless_pill_count": int(sum(1 for q in pills if not q["bordered"])),
            "filled_pill_density_mpx": round(len(pills) / mpx, 1),
            "filled_pill_density_local_mpx": round(len(pills) / mpx_valid, 1),
            "pill_area_pct": round(pill_area_pct, 2),
            "soup_cluster_count": len(soup),
            "pills_in_soup": pills_in_soup,
            "soup_density_mpx": round(pills_in_soup / mpx, 1),
            # 最長のつながり（6 個未満の塊を含む）。スープから外した上端のチップ列は含めない
            "max_run": int(max((c.size for c in clusters if not any(c is t for t in toolbars)), default=0)),
            "clusters": [{"x": _ox(c["x"]), "y": _oy(c["y"]), "w": _ox(c["w"]), "h": _oy(c["h"]),
                          "count": c["count"]} for c in soup_info],
            # スープから外した上端の 1 行のチップ列（座標と個数を残す。総数・密度には含む）
            "toolbar_rows": [{"x": _ox(c["x"]), "y": _oy(c["y"]), "w": _ox(c["w"]), "h": _oy(c["h"]),
                              "count": c["count"], "reason": "single_top_row"} for c in toolbar_info],
        },
        "roi_capture": roi_capture,
        "saliency_top3_peaks_xy": [
            {"rank": i + 1, "x": _ox(p[0]), "y": _oy(p[1]), "strength": round(p[2], 3)}
            for i, p in enumerate(hot_peaks[:3])
        ],
        "supplemental": {
            "squint_dynamic_range": round(squint_dyn, 4),
            "squint_dominance": round(dominance, 3),
            "saliency_spread": round(sal_spread, 4),
            "saliency_mass_in_masks": round(sal_mass_in_masks, 4),
            "contour_congestion": round(contour_congestion, 4),
            "apca_p50": round(apca_p50, 1),
            "apca_p90": round(apca_p90, 1),
            "apca_low_pct": round(apca_low_pct, 2),
            # 罫線として文字核から外した核の数（下線や長い縦棒の字形も入りうるので残す）
            "apca_line_cores_removed": int(line_cores),
            "stroke_core_pct": round(core_pct, 3),
            "hue_entropy_bits": round(hue_entropy, 3),
            "chroma_presence_pct": round(chroma_presence_pct, 3),
            "chroma_hi_pixel_pct": round(chroma_hi_pixel_pct, 4),
            "chroma_neon_pixel_pct": round(chroma_neon_pixel_pct, 4),
            "chroma_top_band": {k: (_ox(v) if k in ("x", "w") else _oy(v) if k in ("y", "h") else v)
                                for k, v in band_info.items()},
            "tint_background": tint_bg,
            "squint_chunks_ref": len(chunk_boxes),
            "squint_split_suspect": squint_split,
            "clutter_valid_pct": round(clutter_valid_pct, 2),
            "quadrant_balance": round(balance, 3),
            "framed_pill_density_mpx": round(framed_pill_density_mpx, 1),
            "box_density_local_mpx": round(box_density_local_mpx, 1),
            "fitts_crowded_ratio": round(fitts_crowded, 3),
            "box_count": int(len(boxes)),
            "align_min_boxes": ALIGN_MIN_BOXES,
            "align_left_rails": int(left_rails),
            "align_unaligned_boxes": [
                [_ox(boxes[i, 0]), _oy(boxes[i, 1]), _ox(boxes[i, 2]), _oy(boxes[i, 3])]
                for i in unaligned[:5]
            ],
        },
        "metrics": metrics,
        "recommended_actions": [],
        "comparison": None,
        "reference": None,
    }
    finalize_report(report)
    report["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
    maps = {
        "orig": arr, "sal": sal_full, "fc_small": fc_small, "border_mask": border_mask,
        "apca_map": apca_map, "hue_hist": hist0, "chunk_boxes": chunk_boxes, "boxes": boxes,
        "hot_peaks": hot_peaks[:3], "sigma_sq": sigma_sq, "pills": pills, "soup": soup_info,
        "mask_rects": mask_px, "roi_rects": roi_px, "analysis_scale": analysis_scale,
        # スープ・高彩度面から外した部分（上端のチップ列・単独ブランド帯）。シートに灰色の細枠で示す
        "toolbars": toolbar_info,
        "top_band": ({k: band_info[k] for k in ("x", "y", "w", "h")} if band_info["found"] else None),
    }
    return report, maps


def finalize_report(report: Dict[str, Any]) -> None:
    """失格・警告・調査メモから gate_status と改善アクションの一覧を作り直す（比較結果の追記後にも呼ぶ）。"""
    report["gate_status"] = "FAIL" if report["hard_fails"] else ("WARN" if report["warnings"] else "PASS")
    actions: List[str] = []
    for hf in report["hard_fails"]:
        key = hf["metric"]
        if key is None:
            actions.append(f"[FAIL:{hf['id']}] {hf['message']}。必要な情報・操作・区切りを削っていないか確認してください。")
            continue
        side = next(r[2] for r in HARD_FAIL_RULES if r[0] == hf["id"])
        rem = REMEDIATIONS.get((key, "too_low" if side == "low" else "too_high"), "")
        actions.append(f"[FAIL:{key}={METRIC_FMT[key].format(hf['value'])}] {rem}")
    for wn in report["warnings"]:
        if wn["id"] == "pill_soup":
            actions.append(f"[WARN:pill_soup] {wn['message']}。{REMEDIATIONS[('pill_soup_clusters', 'too_high')]}")
        elif wn["id"] == "far_outside_band":
            key = wn["metric"]
            actions.append(f"[WARN:{key}={METRIC_FMT[key].format(wn['value'])}] {wn['message']}")
        else:
            actions.append(f"[WARN:{wn['id']}] {wn['message']}")
    for it in report["investigate"]:
        key = it["metric"]
        actions.append(f"[調査:{key}={METRIC_FMT[key].format(it['value'])}] {it['message']}"
                       "（ヒートマップで原因を説明できるときだけ直す）")
    report["recommended_actions"] = actions


def _fitts_crowded_ratio(boxes: np.ndarray, pill: np.ndarray) -> float:
    """枠付きピル候補のうち、高さ 24px 未満または隣の別ボックスとの間隔 6px 未満のものの割合。"""
    idx = np.flatnonzero(pill)
    if idx.size == 0:
        return 0.0
    x0, y0 = boxes[:, 0], boxes[:, 1]
    x1, y1 = x0 + boxes[:, 2], y0 + boxes[:, 3]
    crowded = 0
    for i in idx:
        # 内包関係（親カードなど）にあるボックスは隣接とみなさない
        inside = (x0 <= x0[i]) & (y0 <= y0[i]) & (x1 >= x1[i]) & (y1 >= y1[i])
        outside = (x0 >= x0[i]) & (y0 >= y0[i]) & (x1 <= x1[i]) & (y1 <= y1[i])
        other = ~(inside | outside)
        gap = np.inf
        if other.any():
            dx = np.maximum(0, np.maximum(x0[other], x0[i]) - np.minimum(x1[other], x1[i]))
            dy = np.maximum(0, np.maximum(y0[other], y0[i]) - np.minimum(y1[other], y1[i]))
            gap = float(np.hypot(dx, dy).min())
        if boxes[i, 3] < 24 or gap < 6:
            crowded += 1
    return crowded / idx.size


# =============================================================================
# 6. 前後比較（--before）と参照比較（--reference）
# =============================================================================
# 参照比較で差を示す構造指標（製品をまたいで比べてよい候補に絞る。絶対値は強制しない）
REFERENCE_KEYS = ["border_line_pct", "align_efficiency", "chroma_hi_pct", "chroma_neon_pct",
                  "tinted_surface_pct", "whitespace_pct", "box_density_mpx", "filled_pill_density_mpx"]


# 撮影条件の許容幅（大きい方 ÷ 小さい方の上限）。マスクの位置は正常な改修でも動くので、座標の一致は求めない
CMP_DIM_RATIO_MAX = 1.25     # 幅・高さのそれぞれ（1280×800 と 800×1280 の縦横の入れ替えもここで当たる）
CMP_SCALE_RATIO_MAX = 1.10   # 解析倍率（2.5Mpx 超の画像の縮小率）
CMP_VALID_RATIO_MAX = 1.50   # 除外マスク後の有効域の割合
# 明暗の極性が違うと比べられない色・コントラスト系の指標
COLOR_KEYS = ["apca_high_pct", "apca_mud_pct", "active_hue_sectors", "chroma_hi_pct", "chroma_neon_pct",
              "tinted_surface_pct"]
# 原画全体で測るため、除外マスクの違いに左右されない指標
WHOLE_IMAGE_KEYS = ["saliency_gini", "saliency_hotspots"]


def _ratio(a: float, b: float) -> float:
    """2 つの値の比（大きい方 ÷ 小さい方）。小さい方が 0 以下なら無限大。"""
    lo, hi = min(a, b), max(a, b)
    return hi / lo if lo > 0 else float("inf")


def _comparability_issues(a: Dict[str, Any], b: Dict[str, Any], label: str) -> List[Dict[str, Any]]:
    """2 枚（a が候補、b が比較相手）の撮影条件の食い違いを、理由と比較できなくなる指標の組で列挙する。

    極性は色・コントラスト系、定義版・幅・高さ・解析倍率・プロファイルは全指標、除外マスクの有無と有効域の割合は
    原画全体で測る顕著性以外を比較できなくする。v2.1 で次を足した。
    ・薄色面の差し引きの基準が変わった（差し引きの有無か、基準色の色度が 0.015 以上ずれた。地色の交代だけで値が下がるため）：
      薄色面。#f0f0f0 → #ffffff のような無彩色どうしの地の変更は比べる
    ・候補側に mask_dependent_density がある（マスクで薄めた箱密度）：枠付き箱の密度
    ・両方にマスクがあり矩形が違う（mask_moved）：指標は比べるが、消えた失格を「解消」と数えない
    """
    issues: List[Dict[str, Any]] = []

    def add(issue_id: str, message: str, keys: Sequence[str]) -> None:
        issues.append({"id": issue_id, "message": message, "metrics": list(keys)})

    if a["version"] != b["version"]:
        add("version", f"{label}と指標の定義版が違います（{b['version']} → {a['version']}）。同じ版で測り直してください",
            METRIC_KEYS)
    if a["polarity"] != b["polarity"]:
        add("polarity", f"{label}と明暗の極性が違います（{b['polarity']} → {a['polarity']}）。色・コントラスト系の差は比較できません",
            COLOR_KEYS)
    wa, ha = a["resolution"]["width"], a["resolution"]["height"]
    wb, hb = b["resolution"]["width"], b["resolution"]["height"]
    if _ratio(wa, wb) > CMP_DIM_RATIO_MAX or _ratio(ha, hb) > CMP_DIM_RATIO_MAX:
        swapped = "、縦横が入れ替わっています" if (wa > ha) != (wb > hb) else ""
        add("size", f"{label}と幅・高さが大きく違います（{wb}×{hb} → {wa}×{ha}{swapped}）。"
                    "表示倍率と窓サイズをそろえて撮り直してください", METRIC_KEYS)
    if _ratio(a["analysis_scale"], b["analysis_scale"]) > CMP_SCALE_RATIO_MAX:
        add("analysis_scale", f"{label}と解析倍率が違います（{b['analysis_scale']} → {a['analysis_scale']}）。"
                              "2.5Mpx を超える画像は縮小率が変わるので、同じ寸法で撮り直してください", METRIC_KEYS)
    if a["profile"] != b["profile"]:
        add("profile", f"{label}とプロファイルが違います", METRIC_KEYS)
    chrome_keys = [k for k in METRIC_KEYS if k not in WHOLE_IMAGE_KEYS]
    va, vb = a["regions"]["valid_pct"], b["regions"]["valid_pct"]
    if bool(a["regions"]["masks"]) != bool(b["regions"]["masks"]):
        add("mask_presence", f"{label}と片方だけ除外マスクがあります（写真・動画の扱いが不一致）", chrome_keys)
    elif _ratio(va, vb) > CMP_VALID_RATIO_MAX:
        add("valid_area", f"{label}と除外マスク後の有効域の割合が大きく違います（{vb}% → {va}%）", chrome_keys)
    elif a["regions"]["masks"] and sorted(a["regions"]["masks"]) != sorted(b["regions"]["masks"]):
        add("mask_moved", f"{label}と除外マスクの位置・大きさが違います。正当なメディアの移動か目視で確かめるまで、"
                          "消えた失格を解消とは数えません", [])
    ta, tb = a["supplemental"]["tint_background"], b["supplemental"]["tint_background"]
    if ta["subtracted"] and tb["subtracted"]:
        shift = float(np.hypot(ta["ab"][0] - tb["ab"][0], ta["ab"][1] - tb["ab"][1]))
    else:
        shift = 0.0
    # 極性が違えば薄色面は色系として既に外れているので、地色の比較はしない
    if a["polarity"] == b["polarity"] and (ta["subtracted"] != tb["subtracted"] or shift >= TINT_MIN_DAB):
        add("tint_background", f"{label}と薄色面の地色の推定が違います（{tb['rgb'] or '不明'} → {ta['rgb'] or '不明'}）。"
                               "地色の交代だけで値が変わるので薄色面は比較しません", ["tinted_surface_pct"])
    if any(w["id"] == "mask_dependent_density" for w in a["warnings"]):
        add("mask_dependent_density", "マスク後の局所的な箱密度が失格線を超えています。マスクで薄めた箱密度は改善と数えません",
            ["box_density_mpx"])
    return issues


def _noise_floor(key: str, before: float, bounds: Bounds) -> float:
    """同じ画面の撮り直しで揺れうる幅の目安。これ以下の差は判別不能（unchanged）とする。"""
    lf, li, _, uf = bounds
    span = float(uf - (lf if lf is not None else li))
    floor = max(0.03 * abs(before), 0.01 * span)
    if key in ("squint_chunks", "max_nest_depth", "saliency_hotspots", "active_hue_sectors", "pill_soup_clusters"):
        floor = max(floor, 0.5)  # 個数の指標は 1 個の増減から数える
    return floor


def _union_enrichment(report: Dict[str, Any]) -> Optional[float]:
    """ROI 全体（和集合）の濃縮度。ROI 未指定・算出見送りなら None。"""
    rc = report["roi_capture"]
    if rc is None or rc["union"] is None:
        return None
    return float(rc["union"]["enrichment"])


def attach_before(report: Dict[str, Any], before: Dict[str, Any]) -> Dict[str, Any]:
    """同一タスクの改修前（before）と比べた各指標の Δ と改善・悪化を report["comparison"] に入れる。

    lower 型（罫線・入れ子・高彩度など）は値が下がれば改善、band 型は参考帯までの距離が縮めば改善。
    失格ゲートの新規発生は hard_fails で扱い、失格ゲート以外の較正済み（BAND_N>0）の指標が悪化して
    大外れでない帯位置から大外れになったら regression_vs_before で警告する。未較正の指標の改善・悪化は
    旧仮説帯との距離の変化で、品質の改善・悪化を示すものではない。
    撮影条件（極性・幅と高さ・解析倍率・プロファイル・除外マスク）が食い違って比較できない指標は
    change を n/a にし、その指標と状態色の消失についての比較由来の警告も出さない（comparison.comparability）。
    """
    bounds = PROFILES[report["profile"]]
    issues = _comparability_issues(report, before, "改修前")
    excluded: Dict[str, List[str]] = {}
    for it in issues:
        for key in it["metrics"]:
            excluded.setdefault(key, []).append(it["id"])
    rows: Dict[str, Dict[str, Any]] = {}
    counts = {"improved": 0, "worsened": 0, "unchanged": 0, "n/a": 0}
    regressions = []
    for key in METRIC_KEYS:
        ma, mb = report["metrics"][key], before["metrics"][key]
        va, vb = ma["value"], mb["value"]
        if key in excluded:
            # 値は参考に残すが、Δ と改善・悪化は出さない
            rows[key] = {"before": vb, "after": va, "delta": None, "change": "n/a", "excluded_by": excluded[key]}
            counts["n/a"] += 1
            continue
        if va is None or vb is None:
            rows[key] = {"before": vb, "after": va, "delta": None, "change": "n/a"}
            counts["n/a"] += 1
            continue
        noise = _noise_floor(key, vb, bounds[key])
        if ma["better"] == "lower":
            score = va - vb
        else:
            score = abs(ma["delta_to_band"]) - abs(mb["delta_to_band"])
        change = "improved" if score < -noise else ("worsened" if score > noise else "unchanged")
        counts[change] += 1
        rows[key] = {"before": vb, "after": va, "delta": round(va - vb, 4), "change": change,
                     "band_before": mb["band"], "band_after": ma["band"]}
        if change == "worsened" and ma["band"].startswith("far_") and not mb["band"].startswith("far_"):
            regressions.append(key)
    ids_b = {h["id"] for h in before["hard_fails"]}
    ids_a = {h["id"] for h in report["hard_fails"]}
    # 消えた失格のうち、撮影条件の食い違い（マスクの追加・倍率など）で指標が比較できない、または改修後が n/a のものは
    # 「解消」に数えない。退行ゲート（指標なし）は比較の食い違いが 1 つでもあれば確認不能とする
    gate_metric = {r[0]: r[1] for r in HARD_FAIL_RULES}
    mask_moved = any(it["id"] == "mask_moved" for it in issues)
    unverifiable = set()
    for gid in ids_b - ids_a:
        key = gate_metric.get(gid)
        if (mask_moved or (key is None and excluded)
                or (key is not None and (key in excluded or report["metrics"][key]["value"] is None))):
            unverifiable.add(gid)
    # 有彩色率は色系の値をクローム（有効域）で測るので、色系の指標が比較できないときは消失を判定しない
    signal_compared = not (set(COLOR_KEYS) & set(excluded))
    if not excluded:
        status = "comparable"
    elif len(excluded) == len(METRIC_KEYS):
        status = "incomparable"
    else:
        status = "partial"
    cmp = {
        "mode": "before",
        "file": before["file"],
        "gate_status_before": before["gate_status"],
        "gate_status_after": None,  # 比較由来の警告を足して判定し直した後に入れる
        "hard_fails_resolved": sorted(ids_b - ids_a - unverifiable),
        "hard_fails_unverifiable": sorted(unverifiable),
        "hard_fails_new": sorted(ids_a - ids_b),
        "comparability": {
            "status": status,
            "issues": [it["id"] for it in issues],
            "excluded_metrics": [k for k in METRIC_KEYS if k in excluded],
            "signal_color_compared": signal_compared,
        },
        "notes": [it["message"] for it in issues],
        "summary": counts,
        "pill_soup": {"before": before["pill_soup"]["soup_cluster_count"],
                      "after": report["pill_soup"]["soup_cluster_count"],
                      "pills_before": before["pill_soup"]["filled_pill_count"],
                      "pills_after": report["pill_soup"]["filled_pill_count"]},
        "roi_enrichment": {"before": _union_enrichment(before), "after": _union_enrichment(report)},
        "metrics": rows,
        "note": "Δ は画像上の構造の変化であり、利用者の課題成績の改善は別途確認が必要",
    }
    if report["regions"]["masks"] and not before["regions"]["masks"]:
        cmp["notes"].append("改修前は --before-mask 未指定のため、写真・動画を含めて計測しています")
    if report["regions"]["rois"] and not before["regions"]["rois"]:
        cmp["notes"].append("改修前は --before-roi 未指定のため、ROI の前後差は出していません")
    # 退行の警告：失格ゲートの新規発生は FAIL 側で扱うので、ここでは大きく外れた指標の悪化と状態色の消失を見る。
    # 較正標本のない指標（BAND_N=0）は「大外れ」の線そのものが旧仮説なので、単体の判定と同じく警告にしない
    # （前後の値と change は comparison.metrics に、改修後の大外れは調査メモ uncalibrated に残る）
    for key in regressions:
        if key not in HARD_FAIL_METRICS and BAND_N[report["profile"]][key] > 0:
            report["warnings"].append({
                "id": "regression_vs_before", "metric": key, "value": report["metrics"][key]["value"],
                "message": f"改修前より悪化し参考帯から大きく外れました（{rows[key]['before']} → {rows[key]['after']}）"})
    pb = before["supplemental"]["chroma_presence_pct"]
    pa = report["supplemental"]["chroma_presence_pct"]
    if signal_compared and pb >= 0.5 and pa < GATE_CHROMA_PRESENCE_MIN:
        report["warnings"].append({
            "id": "signal_color_lost", "metric": None, "value": round(pa, 3),
            "message": f"改修前にあった有彩色がほぼ消えました（{pb:.2f}% → {pa:.2f}%）。要判断・確認などの状態の手がかりを消していないか確認してください"})
    report["comparison"] = cmp
    finalize_report(report)
    # 比較由来の警告で単体の PASS が WARN に変わることがあるので、判定し直した後の状態を入れる
    # （JSON・標準出力・比較シートの改修後の判定を report["gate_status"] とそろえる）
    cmp["gate_status_after"] = report["gate_status"]
    return cmp


def attach_reference(report: Dict[str, Any], ref: Dict[str, Any]) -> Dict[str, Any]:
    """名作 UI などの参照画像との構造指標の差 Δref = 候補 − 参照 を report["reference"] に入れる（判定には使わない）。"""
    rows = {}
    for key in REFERENCE_KEYS:
        va, vr = report["metrics"][key]["value"], ref["metrics"][key]["value"]
        rows[key] = {"candidate": va, "reference": vr,
                     "delta_ref": None if va is None or vr is None else round(va - vr, 4),
                     "unit": report["metrics"][key]["unit"]}
    sa, sr = report["supplemental"]["saliency_spread"], ref["supplemental"]["saliency_spread"]
    rows["saliency_spread"] = {"candidate": sa, "reference": sr, "delta_ref": round(sa - sr, 4), "unit": ""}
    # 参照比較は判定に使わないので、撮影条件の食い違いは注記だけにする
    notes = [it["message"] for it in _comparability_issues(report, ref, "参照画像")]
    if not ref["regions"]["masks"]:
        notes.append("参照画像に --reference-mask が無いため、写真・サムネイルも含めて計測しています")
    out = {
        "mode": "reference",
        "file": ref["file"],
        "advisory_only": True,
        "notes": notes,
        "metrics": rows,
        "note": "参考の手掛かり。参照画像の値へ合わせる義務はなく、合否にも使わない。データ量や課題が違えば差は当然生じる",
    }
    report["reference"] = out
    return out


# =============================================================================
# 7. 診断シートの描画
# =============================================================================
_WIN_FONTS = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts").replace("\\", "/")
# 日本語フォントの候補（ファイル, TTC 内の番号）。先頭から順に試す
_CJK_FONT_CANDIDATES: List[Tuple[str, int]] = [
    (f"{_WIN_FONTS}/YuGothM.ttc", 1),        # Yu Gothic UI Regular
    (f"{_WIN_FONTS}/meiryo.ttc", 2),         # Meiryo UI
    (f"{_WIN_FONTS}/BIZ-UDGothicR.ttc", 0),
    (f"{_WIN_FONTS}/NotoSansJP-Regular.otf", 0),
    (f"{_WIN_FONTS}/msgothic.ttc", 0),
    ("/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc", 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
    ("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc", 0),
    ("/usr/share/fonts/truetype/fonts-japanese-gothic.ttf", 0),
]
# 太字は通常体と別ファイルのものだけ対応表を持つ（無ければ通常体で代用）
_CJK_BOLD = {f"{_WIN_FONTS}/YuGothM.ttc": (f"{_WIN_FONTS}/YuGothB.ttc", 1)}


def _renders_cjk(font: ImageFont.FreeTypeFont) -> bool:
    """フォントが日本語の字形を持つか（未収録字の豆腐と同じ字形なら持たない）を確かめる。"""
    def render(text: str) -> np.ndarray:
        img = Image.new("L", (64, 32), 0)
        ImageDraw.Draw(img).text((2, 2), text, font=font, fill=255)
        return np.asarray(img)

    probe, tofu = render("視認"), render(chr(0xFFFF) * 2)
    return bool(probe.any()) and not np.array_equal(probe, tofu)


def find_cjk_font() -> Optional[Tuple[str, int]]:
    """日本語を描ける実フォント (パス, TTC 番号) を探す。見つからなければ None。"""
    for path, index in _CJK_FONT_CANDIDATES:
        if not Path(path).is_file():
            continue
        try:
            font = ImageFont.truetype(path, 16, index=index)
        except OSError:
            continue
        if _renders_cjk(font):
            return path, index
    return None


class SheetFonts:
    """診断シートで使う文字サイズ別フォント。日本語フォントが無いときは英語ラベルへ切り替える。"""

    def __init__(self, cjk: Optional[Tuple[str, int]]):
        self.cjk = cjk is not None
        self._cache: Dict[Tuple[int, bool], ImageFont.ImageFont] = {}
        self._path = cjk

    def get(self, size: int, bold: bool = False) -> ImageFont.ImageFont:
        key = (size, bold)
        if key not in self._cache:
            if self._path is not None:
                path, index = self._path
                if bold and path in _CJK_BOLD and Path(_CJK_BOLD[path][0]).is_file():
                    path, index = _CJK_BOLD[path]
                self._cache[key] = ImageFont.truetype(path, size, index=index)
            else:
                self._cache[key] = ImageFont.load_default(size=size)
        return self._cache[key]

    def t(self, ja: str, en: str) -> str:
        """日本語フォントがあれば日本語、無ければ英語の文言を返す。"""
        return ja if self.cjk else en


_INFERNO = np.array([[0, 0, 4], [31, 12, 72], [85, 15, 109], [136, 34, 106], [186, 54, 85],
                     [227, 89, 51], [249, 140, 10], [249, 201, 50], [252, 255, 164]], dtype=np.float32)


def _inferno(v: np.ndarray) -> np.ndarray:
    """0〜1 の値を Inferno 近似カラーマップの RGB へ変換する。"""
    x = np.clip(v, 0.0, 1.0) * (len(_INFERNO) - 1)
    i0 = np.floor(x).astype(np.int64)
    i1 = np.minimum(i0 + 1, len(_INFERNO) - 1)
    f = (x - i0)[..., None]
    return (_INFERNO[i0] * (1 - f) + _INFERNO[i1] * f).astype(np.uint8)


_GATE_COLOR = {"PASS": (34, 139, 76), "WARN": (196, 132, 0), "FAIL": (200, 40, 40)}
# 指標表の判定欄：失格（赤）・警告（橙）・調査（青灰）・帯内（緑）・算出なし（灰）
_CELL_STYLE = {"FAIL": ((200, 40, 40), "FAIL"), "WARN": ((196, 132, 0), "WARN"),
               "INV": ((96, 120, 150), "調査"), "OK": ((34, 139, 76), "OK"), "NA": ((130, 130, 130), "n/a")}
_CHANGE_COLOR = {"improved": (34, 139, 76), "worsened": (200, 40, 40), "unchanged": (110, 110, 110),
                 "n/a": (150, 150, 150)}
# APCA 階層の色：|Lc|≥75 緑、60〜75 水色、45〜60 黄、20〜45 赤（濁り帯）、<20 暗灰
_APCA_TIERS = [(-1.0, 20.0, (90, 90, 90)), (75.0, 1e9, (0, 170, 60)), (60.0, 75.0, (0, 170, 220)),
               (45.0, 60.0, (235, 190, 0)), (20.0, 45.0, (230, 30, 30))]
FC_VIS_MAX = 2.5  # 混雑度ヒートマップの固定上限（画像間で色の意味をそろえる）
_SOUP_COLOR = (255, 120, 0)
_ROI_COLOR = (0, 170, 80)


def _fit_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: float) -> str:
    """幅に収まらない文字列を末尾「…」で切り詰める。"""
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return text + "…"


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: float) -> List[str]:
    """1 文字ずつ測って max_w 以内で折り返す（日本語は単語区切りが無いため）。"""
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=font) > max_w and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def _metric_cell(report: Dict[str, Any], key: str) -> str:
    """指標表の判定欄の種類（FAIL / WARN / INV / OK / NA）を返す。"""
    m = report["metrics"][key]
    if m["band"] == "n/a":
        return "NA"
    if any(h["metric"] == key for h in report["hard_fails"]):
        return "FAIL"
    if any(wn["metric"] == key for wn in report["warnings"]):
        return "WARN"
    if m["band"] != "within":
        return "INV"
    return "OK"


def _mval(report: Dict[str, Any], key: str) -> str:
    v = report["metrics"][key]["value"]
    return "n/a" if v is None else METRIC_FMT[key].format(v)


def _hatch(draw: ImageDraw.ImageDraw, x0: float, y0: float, x1: float, y1: float) -> None:
    """除外域（計測から外した範囲）を灰色の枠と対角線で示す。"""
    draw.rectangle([x0, y0, x1, y1], outline=(80, 80, 80), width=2)
    draw.line([x0, y0, x1, y1], fill=(90, 90, 90), width=1)
    draw.line([x0, y1, x1, y0], fill=(90, 90, 90), width=1)


def _panel_original(maps: Dict[str, Any], pw: int, ph: int, fonts: SheetFonts) -> Image.Image:
    """原画像＋患部の重ね描き：深い入れ子枠（マゼンタ）・ピル・スープの塊（橙）・塊や彩度から外した上端のチップ列と帯（灰の細枠）・
    除外域（斜線）・ROI（緑）・視線ピーク①②③。"""
    orig = maps["orig"]
    H, W = orig.shape[:2]
    s = pw / W
    img = Image.fromarray(np.ascontiguousarray(orig)).resize((pw, ph), Image.Resampling.LANCZOS)
    d = ImageDraw.Draw(img)
    f_small, f_num = fonts.get(12, bold=True), fonts.get(15, bold=True)
    for x0, y0, x1, y1 in maps["mask_rects"]:
        _hatch(d, x0 * s, y0 * s, x1 * s, y1 * s)
    for x, y, bw, bh, depth in maps["boxes"]:
        if depth >= 2:
            d.rectangle([x * s, y * s, (x + bw) * s, (y + bh) * s], outline=(220, 0, 200), width=2)
    # スープや高彩度面の集計から外した上端のチップ列・単独ブランド帯は、除外したことが見えるよう灰色の細枠で示す
    excluded = list(maps["toolbars"]) + ([maps["top_band"]] if maps["top_band"] else [])
    for c in excluded:
        d.rectangle([c["x"] * s - 2, c["y"] * s - 2, (c["x"] + c["w"]) * s + 2, (c["y"] + c["h"]) * s + 2],
                    outline=(120, 120, 120), width=1)
    for c in maps["soup"]:
        x0, y0, x1, y1 = c["x"] * s - 3, c["y"] * s - 3, (c["x"] + c["w"]) * s + 3, (c["y"] + c["h"]) * s + 3
        d.rectangle([x0, y0, x1, y1], outline=_SOUP_COLOR, width=3)
        label = f"×{c['count']}"
        lw = d.textlength(label, font=f_small)
        d.rectangle([x1 - lw - 8, y0 - 16, x1, y0], fill=_SOUP_COLOR)
        d.text((x1 - lw - 4, y0 - 15), label, font=f_small, fill=(255, 255, 255))
    for x0, y0, x1, y1 in maps["roi_rects"]:
        d.rectangle([x0 * s, y0 * s, x1 * s, y1 * s], outline=_ROI_COLOR, width=3)
    for rank, (x, y, _) in enumerate(maps["hot_peaks"], start=1):
        cx, cy = x * s, y * s
        d.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], fill=(220, 20, 30), outline=(255, 255, 255), width=2)
        tw_ = d.textlength(str(rank), font=f_num)
        d.text((cx - tw_ / 2, cy - 9), str(rank), font=f_num, fill=(255, 255, 255))
    return img


def _panel_squint(maps: Dict[str, Any], pw: int, ph: int, fonts: SheetFonts) -> Image.Image:
    """目を細めた像（σ=W/40）＋塊の外接矩形。"""
    orig = maps["orig"]
    H, W = orig.shape[:2]
    s = pw / W
    small = np.asarray(Image.fromarray(np.ascontiguousarray(orig)).resize((pw, ph), Image.Resampling.LANCZOS),
                       dtype=np.float32)
    blur = np.moveaxis(gaussian_blur(np.moveaxis(small, 2, 0), maps["sigma_sq"] * s), 0, 2)
    img = Image.fromarray(np.clip(blur, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    f_small = fonts.get(12)
    palette = [(0, 110, 255), (255, 120, 0), (0, 170, 90), (200, 0, 160), (120, 80, 0), (0, 150, 170)]
    total_px = float(H * W)
    for i, (x, y, bw, bh, area) in enumerate(maps["chunk_boxes"][:12]):
        col = palette[i % len(palette)]
        x0, y0, x1, y1 = x * s, y * s, (x + bw) * s, (y + bh) * s
        d.rectangle([x0, y0, x1, y1], outline=col, width=2)
        label = f"C{i + 1} {area / total_px * 100:.1f}%"
        lw = d.textlength(label, font=f_small)
        d.rectangle([x0 + 1, y0 + 1, x0 + lw + 6, y0 + 16], fill=col)
        d.text((x0 + 4, y0 + 1), label, font=f_small, fill=(255, 255, 255))
    return img


def _gray_panel(maps: Dict[str, Any], pw: int, ph: int) -> np.ndarray:
    small = np.asarray(Image.fromarray(np.ascontiguousarray(maps["orig"])).resize((pw, ph), Image.Resampling.LANCZOS),
                       dtype=np.float32)
    return small @ np.array([0.299, 0.587, 0.114], dtype=np.float32)


def _panel_saliency(maps: Dict[str, Any], pw: int, ph: int) -> Image.Image:
    """顕著性ヒートマップ（暗くしたグレー像に重ねる）＋ ROI 枠。"""
    sal = np.clip(resize_float(maps["sal"], pw, ph, Image.Resampling.BILINEAR), 0.0, 1.0)
    gray = _gray_panel(maps, pw, ph)
    base = np.repeat((gray * 0.45)[..., None], 3, axis=2)
    alpha = (0.25 + 0.75 * sal)[..., None]
    heat = base * (1 - alpha) + _inferno(sal).astype(np.float32) * alpha
    img = Image.fromarray(np.clip(heat, 0, 255).astype(np.uint8))
    s = pw / maps["orig"].shape[1]
    d = ImageDraw.Draw(img)
    for x0, y0, x1, y1 in maps["roi_rects"]:
        d.rectangle([x0 * s, y0 * s, x1 * s, y1 * s], outline=_ROI_COLOR, width=2)
    return img


def _panel_congestion(maps: Dict[str, Any], pw: int, ph: int) -> Image.Image:
    """Feature Congestion ＋ 構造罫線（シアン）＋ 塗りピル（橙の細枠）。"""
    fc = resize_float(maps["fc_small"], pw, ph, Image.Resampling.BILINEAR)
    gray = _gray_panel(maps, pw, ph)
    fc_rgb = _inferno(fc / FC_VIS_MAX).astype(np.float32)
    fc_rgb = fc_rgb * 0.85 + np.repeat(gray[..., None], 3, axis=2) * 0.15
    s = pw / maps["orig"].shape[1]
    # 罫線は細いので、縮小で消えないよう「縮小先の画素に 1 本でも罫線があれば塗る」
    by, bx = np.nonzero(maps["border_mask"])
    fc_rgb[np.clip((by * s).astype(np.int64), 0, ph - 1), np.clip((bx * s).astype(np.int64), 0, pw - 1)] = (0, 230, 255)
    img = Image.fromarray(np.clip(fc_rgb, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    for q in maps["pills"]:
        d.rectangle([q["x"] * s, q["y"] * s, (q["x"] + q["w"]) * s, (q["y"] + q["h"]) * s], outline=_SOUP_COLOR, width=1)
    return img


def _panel_apca(report: Dict[str, Any], maps: Dict[str, Any], pw: int, ph: int) -> Image.Image:
    """APCA 階層（文字の芯を 5 色で塗る）。"""
    orig = maps["orig"]
    faded = (orig.astype(np.float32) * 0.30 + 255.0 * 0.70) if report["polarity"] == "light-mode" \
        else (orig.astype(np.float32) * 0.30)
    panel = np.asarray(Image.fromarray(faded.astype(np.uint8)).resize((pw, ph), Image.Resampling.LANCZOS)).copy()
    s = pw / orig.shape[1]
    apca_map = maps["apca_map"]
    ys, xs = np.nonzero(apca_map >= 0)
    vals = apca_map[ys, xs]
    py = np.clip((ys * s).astype(np.int64), 0, ph - 1)
    px = np.clip((xs * s).astype(np.int64), 0, pw - 1)
    for lo, hi, col in _APCA_TIERS:  # 後に塗る層ほど上に出る（赤の濁り帯を最前面に）
        sel = (vals >= max(lo, 0.0)) & (vals < hi) if lo >= 0 else (vals < hi)
        panel[py[sel], px[sel]] = col
    return Image.fromarray(panel)


def _draw_badge(draw: ImageDraw.ImageDraw, x: float, y: float, text: str, color: Tuple[int, int, int],
                font: ImageFont.ImageFont, w: int = 44, h: int = 17) -> None:
    draw.rounded_rectangle([x, y, x + w, y + h], radius=3, fill=color)
    tw_ = draw.textlength(text, font=font)
    draw.text((x + w / 2 - tw_ / 2, y + 1), text, font=font, fill=(255, 255, 255))


def render_sheet(report: Dict[str, Any], maps: Dict[str, Any], out_path: Any,
                 fonts: Optional[SheetFonts] = None) -> Path:
    """監査結果を 2×3 パネル（患部ヒートマップ）＋下部の判定帯の診断シート PNG に描く。総合点は描かない。"""
    fonts = fonts or SheetFonts(find_cjk_font())
    t = fonts.t
    orig = maps["orig"]
    H, W = orig.shape[:2]
    COL_W, PAD, TITLE_H, FOOT_H = 600, 10, 30, 26
    P6_MIN_H = 600
    scale = min((COL_W - 2 * PAD) / W, 760.0 / H)
    pw, ph = max(1, int(round(W * scale))), max(1, int(round(H * scale)))
    # 行の高さ＝タイトル＋画像（パネル 6 の表が収まる高さ以上）＋脚注。画像と脚注の間に 8px 空けて重ならないようにする
    row_h = TITLE_H + 4 + max(ph, P6_MIN_H) + 8 + FOOT_H
    BAR_H = 230
    sheet = Image.new("RGB", (COL_W * 3, row_h * 2 + BAR_H), (246, 246, 244))
    draw = ImageDraw.Draw(sheet)
    f_title, f_body, f_small = fonts.get(16, bold=True), fonts.get(13), fonts.get(12)
    sup = report["supplemental"]
    ps = report["pill_soup"]

    def cell_origin(idx: int) -> Tuple[int, int]:
        return (idx % 3) * COL_W, (idx // 3) * row_h

    def frame(idx: int, title: str, footer: str) -> Tuple[int, int]:
        """パネル枠・タイトル・脚注を描き、画像を置く左上座標を返す。"""
        cx, cy = cell_origin(idx)
        draw.rectangle([cx + 4, cy + 4, cx + COL_W - 5, cy + row_h - 5], fill=(255, 255, 255), outline=(215, 215, 210))
        draw.text((cx + PAD + 2, cy + 9), _fit_text(draw, title, f_title, COL_W - 2 * PAD - 4), font=f_title,
                  fill=(30, 30, 30))
        draw.text((cx + PAD + 2, cy + row_h - FOOT_H - 2), _fit_text(draw, footer, f_small, COL_W - 2 * PAD - 4),
                  font=f_small, fill=(70, 70, 70))
        return cx + (COL_W - pw) // 2, cy + TITLE_H + 4

    # --- パネル 1：原画像＋患部（入れ子・ピル塊・除外域・ROI・視線ピーク） ------------------------
    ox, oy = frame(0, t("1. 原画像＋視線①②③・ピル塊（橙）・深い入れ子（紫）", "1. Original + peaks, pill soup, deep nesting"),
                   t(f"ピル {ps['filled_pill_count']} 個（枠なし {ps['borderless_pill_count']}）・反復塊 {ps['soup_cluster_count']}"
                     + (f"・上端チップ列 {len(ps['toolbar_rows'])}（塊から除外）" if ps["toolbar_rows"] else "")
                     + ("・上端帯（彩度から別計上）" if sup["chroma_top_band"]["found"] else "")
                     + f"・入れ子 {_mval(report, 'max_nest_depth')} 段・枠付き箱 {sup['box_count']}",
                     f"pills {ps['filled_pill_count']} / soup {ps['soup_cluster_count']}"
                     + (f" / top chip rows {len(ps['toolbar_rows'])} (excluded)" if ps["toolbar_rows"] else "")
                     + (" / top band (counted separately)" if sup["chroma_top_band"]["found"] else "")
                     + f" / nest {_mval(report, 'max_nest_depth')} / boxes {sup['box_count']}"))
    sheet.paste(_panel_original(maps, pw, ph, fonts), (ox, oy))

    # --- パネル 2：目を細めた像 -------------------------------------------------------------------
    sigma = maps["sigma_sq"]
    ox, oy = frame(1, t(f"2. 目を細めた像（σ={sigma:.1f}px）＋塊", f"2. Squint blur (sigma={sigma:.1f}px) + chunks"),
                   t(f"塊 {_mval(report, 'squint_chunks')} 個・明度レンジ ΔL {sup['squint_dynamic_range']:.3f}・最大塊の占有 {sup['squint_dominance']:.2f}",
                     f"chunks {_mval(report, 'squint_chunks')} / dL {sup['squint_dynamic_range']:.3f} / dominance {sup['squint_dominance']:.2f}"))
    sheet.paste(_panel_squint(maps, pw, ph, fonts), (ox, oy))

    # --- パネル 3：顕著性 -------------------------------------------------------------------------
    roi = report["roi_capture"]
    roi_txt = ""
    if roi and roi.get("union"):
        roi_txt = t(f"・ROI 濃縮度 {roi['union']['enrichment']:.2f}", f" / ROI enrichment {roi['union']['enrichment']:.2f}")
    ox, oy = frame(2, t("3. 顕著性（最初の視線が向かう所のモデル）", "3. Saliency (model of the first glance)"),
                   t(f"集中度 Gini {_mval(report, 'saliency_gini')}・視線を奪う箇所 {_mval(report, 'saliency_hotspots')}・広がり {sup['saliency_spread']:.3f}",
                     f"Gini {_mval(report, 'saliency_gini')} / hotspots {_mval(report, 'saliency_hotspots')} / spread {sup['saliency_spread']:.3f}") + roi_txt)
    sheet.paste(_panel_saliency(maps, pw, ph), (ox, oy))

    # --- パネル 4：混雑度＋罫線＋ピル -----------------------------------------------------------
    ox, oy = frame(3, t("4. 視覚的混雑度＋構造罫線（シアン）＋塗りピル（橙）", "4. Congestion + border lines (cyan) + pills"),
                   t(f"FC {_mval(report, 'feature_congestion')}・SE {_mval(report, 'subband_entropy')} bits・エッジ {_mval(report, 'edge_density_pct')}%・罫線 {_mval(report, 'border_line_pct')}%",
                     f"FC {_mval(report, 'feature_congestion')} / SE {_mval(report, 'subband_entropy')} / edges {_mval(report, 'edge_density_pct')}% / lines {_mval(report, 'border_line_pct')}%"))
    sheet.paste(_panel_congestion(maps, pw, ph), (ox, oy))

    # --- パネル 5：APCA 階層 ---------------------------------------------------------------------
    ox, oy = frame(4, t("5. APCA 文字コントラストの階層", "5. APCA text contrast tiers"), "")
    sheet.paste(_panel_apca(report, maps, pw, ph), (ox, oy))
    cx, cy = cell_origin(4)
    lx = cx + PAD + 2
    legend = [((0, 170, 60), "≥75" if fonts.cjk else ">=75"), ((0, 170, 220), "60-75"), ((235, 190, 0), "45-60"),
              ((230, 30, 30), t("20-45 濁り", "20-45 mud")), ((90, 90, 90), "<20")]
    for col, txt in legend:
        draw.rectangle([lx, cy + row_h - FOOT_H + 1, lx + 12, cy + row_h - FOOT_H + 13], fill=col)
        draw.text((lx + 16, cy + row_h - FOOT_H - 1), txt, font=f_small, fill=(60, 60, 60))
        lx += 22 + draw.textlength(txt, font=f_small) + 10
    tail = (f"|Lc|≥75 {_mval(report, 'apca_high_pct')}%  P50 {sup['apca_p50']:.0f}" if fonts.cjk
            else f"|Lc|>=75 {_mval(report, 'apca_high_pct')}%  P50 {sup['apca_p50']:.0f}")
    draw.text((lx + 6, cy + row_h - FOOT_H - 1), tail, font=f_small, fill=(30, 30, 30))

    # --- パネル 6：OKLCH 色相分布＋指標の参考帯に対する位置 ----------------------------------------
    cx, cy = cell_origin(5)
    draw.rectangle([cx + 4, cy + 4, cx + COL_W - 5, cy + row_h - 5], fill=(255, 255, 255), outline=(215, 215, 210))
    draw.text((cx + PAD + 2, cy + 9), t("6. OKLCH 色相分布＋指標（参考帯は目標値ではない）", "6. OKLCH hues + metrics (bands are not targets)"),
              font=f_title, fill=(30, 30, 30))
    hist = np.asarray(maps["hue_hist"], dtype=np.float64)
    share = hist / hist.sum() if hist.sum() > 0 else hist
    chart_x, chart_y, chart_w, chart_h = cx + 20, cy + TITLE_H + 26, COL_W - 40, 70
    draw.text((cx + PAD + 2, cy + TITLE_H + 4),
              t(f"有効色相 {_mval(report, 'active_hue_sectors')}・色相エントロピー {sup['hue_entropy_bits']:.2f} bits・薄色面 {_mval(report, 'tinted_surface_pct')}%・有彩色 {sup['chroma_presence_pct']:.2f}%",
                f"hues {_mval(report, 'active_hue_sectors')} / entropy {sup['hue_entropy_bits']:.2f} / tint {_mval(report, 'tinted_surface_pct')}% / chromatic {sup['chroma_presence_pct']:.2f}%"),
              font=f_small, fill=(60, 60, 60))
    bar_w = chart_w / 12.0
    draw.line([chart_x, chart_y + chart_h, chart_x + chart_w, chart_y + chart_h], fill=(160, 160, 160))
    for k in range(12):
        col = oklch_to_srgb_u8(0.68, 0.13, k * 30.0 + 15.0)
        bh = float(share[k]) * chart_h
        x0 = chart_x + k * bar_w + 3
        draw.rectangle([x0, chart_y + chart_h - bh, x0 + bar_w - 6, chart_y + chart_h], fill=col)
        if share[k] > 0.05:
            draw.text((x0, chart_y + chart_h - bh - 15), f"{share[k] * 100:.0f}%", font=f_small, fill=(50, 50, 50))
        draw.rectangle([x0, chart_y + chart_h + 3, x0 + bar_w - 6, chart_y + chart_h + 8], fill=col)
    ty = chart_y + chart_h + 16
    cols_x = [cx + 14, cx + 300, cx + 380, cx + 520]
    for x, txt in zip(cols_x, [t("指標", "metric"), t("値", "value"), t("参考帯", "band"), t("判定", "status")]):
        draw.text((x, ty), txt, font=f_small, fill=(110, 110, 110))
    ty += 18
    row_step = min(22, (cy + row_h - 12 - ty) // len(METRICS))
    for key, group, ja, en, fmt, unit in METRICS:
        m = report["metrics"][key]
        _, li, ui, _ = m["advisory_band"]
        ideal = f"{li:g}–{ui:g}" if fonts.cjk else f"{li:g}-{ui:g}"
        draw.text((cols_x[0], ty), _fit_text(draw, f"{group} {t(ja, en)}", f_body, 280), font=f_body, fill=(30, 30, 30))
        draw.text((cols_x[1], ty), _mval(report, key), font=f_body, fill=(30, 30, 30))
        draw.text((cols_x[2], ty), _fit_text(draw, ideal, f_small, 130), font=f_small, fill=(90, 90, 90))
        col, label = _CELL_STYLE[_metric_cell(report, key)]
        _draw_badge(draw, cols_x[3], ty + 1, t(label, label.replace("調査", "INV")), col, f_small, w=50)
        ty += row_step

    # --- 下部の判定帯：ゲート状態・失格・警告・改善アクション ---------------------------------------
    _draw_verdict_band(draw, fonts, report, 0, row_h * 2, COL_W * 3, BAR_H)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return out


def _draw_verdict_band(draw: ImageDraw.ImageDraw, fonts: SheetFonts, report: Dict[str, Any],
                       x: int, y: int, width: int, height: int) -> None:
    """ゲート状態（総合点ではない）・失格と警告の一覧・改善アクションを横帯に描く。"""
    t = fonts.t
    f_body, f_small, f_title = fonts.get(13), fonts.get(12), fonts.get(16, bold=True)
    draw.rectangle([x + 4, y + 4, x + width - 5, y + height - 5], fill=(255, 255, 255), outline=(215, 215, 210))
    st = report["gate_status"]
    f_big = fonts.get(40, bold=True)
    draw.text((x + 20, y + 14), t("ゲート判定（総合点は廃止）", "Gate status (no overall score)"), font=f_body, fill=(90, 90, 90))
    draw.rounded_rectangle([x + 20, y + 38, x + 160, y + 92], radius=6, fill=_GATE_COLOR[st])
    sw_ = draw.textlength(st, font=f_big)
    draw.text((x + 90 - sw_ / 2, y + 40), st, font=f_big, fill=(255, 255, 255))
    counts = t(f"失格 {len(report['hard_fails'])}・警告 {len(report['warnings'])}・調査 {len(report['investigate'])}",
               f"hard {len(report['hard_fails'])} / warn {len(report['warnings'])} / inv {len(report['investigate'])}")
    draw.text((x + 172, y + 44), counts, font=f_body, fill=(40, 40, 40))
    meta = f"{report['profile']} / {report['polarity']} / {report['resolution']['width']}x{report['resolution']['height']}"
    draw.text((x + 172, y + 66), _fit_text(draw, meta, f_small, 215), font=f_small, fill=(90, 90, 90))
    reg = report["regions"]
    info = t(f"除外マスク {len(reg['masks'])}（有効域 {reg['valid_pct']:.0f}%）・ROI {len(reg['rois'])}",
             f"masks {len(reg['masks'])} (valid {reg['valid_pct']:.0f}%) / ROIs {len(reg['rois'])}")
    draw.text((x + 20, y + 102), info, font=f_small, fill=(70, 70, 70))
    cmp = report["comparison"]
    if cmp:
        txt = t(f"改修前 {cmp['gate_status_before']} → 改修後 {cmp['gate_status_after']}・改善 {cmp['summary']['improved']} 悪化 {cmp['summary']['worsened']}",
                f"before {cmp['gate_status_before']} -> after {cmp['gate_status_after']} / improved {cmp['summary']['improved']} worsened {cmp['summary']['worsened']}")
        draw.text((x + 20, y + 122), _fit_text(draw, txt, f_small, 370), font=f_small, fill=(40, 40, 40))
    # 参考帯の素性（較正日・標本・小標本の注意）を左下に折り返して書く
    note_lines = _wrap_text(draw, t(CALIBRATION["label"], CALIBRATION["label_en"]), f_small, 370)[:3]
    ny = y + height - 12 - 16 * len(note_lines)
    for line in note_lines:
        draw.text((x + 20, ny), line, font=f_small, fill=(120, 120, 120))
        ny += 16

    # 失格・警告の一覧（失格を先に）
    lx, lw = x + 410, 560
    draw.text((lx, y + 14), t("絶対失格ゲートと警告", "Hard fails & warnings"), font=f_body, fill=(90, 90, 90))
    ly = y + 36
    items = [("FAIL", h["message"] + (f"（{h['metric']}={h['value']}）" if h["metric"] else "")) for h in report["hard_fails"]]
    items += [("WARN", wn["message"] if wn["id"] != "far_outside_band" else f"{wn['metric']}={wn['value']} 参考帯から大きく外れています")
              for wn in report["warnings"]]
    if not items:
        items = [("PASS", t("失格・警告なし。数値改善のための追加調整はしない（テーマ純度と課題の意味確認へ進む）",
                            "No hard fails or warnings. Do not tweak further for numbers."))]
    for kind, msg in items:
        lines = _wrap_text(draw, msg if fonts.cjk else kind.lower() + " item", f_small, lw - 56)[:2]
        if ly + 16 * len(lines) > y + height - 10:
            break
        _draw_badge(draw, lx, ly, kind, _GATE_COLOR.get(kind, (34, 139, 76)), f_small, w=46)
        for line in lines:
            draw.text((lx + 54, ly), line, font=f_small, fill=(40, 40, 40))
            ly += 16
        ly += 3

    # 改善アクション
    ax0, aw = x + 990, width - 990 - 20
    draw.text((ax0, y + 14), t("改善アクション（失格→警告→調査の順）", "Recommended actions"), font=f_body, fill=(90, 90, 90))
    ay = y + 36
    for act in report["recommended_actions"]:
        text = act if fonts.cjk else act.split("]")[0] + "]"
        lines = _wrap_text(draw, text, f_small, aw)
        if ay + 16 * len(lines[:2]) > y + height - 10:
            break
        for line in lines[:2]:
            draw.text((ax0, ay), _fit_text(draw, line, f_small, aw), font=f_small, fill=(40, 40, 40))
            ay += 16
        ay += 3


def render_compare_sheet(report: Dict[str, Any], maps: Dict[str, Any], other: Dict[str, Any],
                         other_maps: Dict[str, Any], out_path: Any, mode: str = "before",
                         fonts: Optional[SheetFonts] = None) -> Path:
    """比較シート：上段が改修前（または参照画像）、下段が候補。4 種の患部パネル＋下部に指標の Δ 表。

    mode="before" は report["comparison"]、mode="reference" は report["reference"] の中身を表にする。
    """
    if mode not in ("before", "reference"):
        raise ValueError(f"unknown compare mode: {mode}")
    if report["comparison" if mode == "before" else "reference"] is None:
        raise ValueError(f"report has no {mode} comparison; call attach_{mode} first")
    fonts = fonts or SheetFonts(find_cjk_font())
    t = fonts.t
    COL_W, PAD, TITLE_H = 450, 8, 28
    W_SHEET = COL_W * 4
    f_title, f_body, f_small = fonts.get(14, bold=True), fonts.get(13), fonts.get(12)

    def panel_dims(mp: Dict[str, Any]) -> Tuple[int, int]:
        H, W = mp["orig"].shape[:2]
        sc = min((COL_W - 2 * PAD) / W, 560.0 / H)
        return max(1, int(round(W * sc))), max(1, int(round(H * sc)))

    rows = [(other, other_maps, t("改修前", "Before") if mode == "before" else t("参照画像", "Reference")),
            (report, maps, t("改修後", "After") if mode == "before" else t("候補", "Candidate"))]
    row_hs = [TITLE_H + panel_dims(mp)[1] + 16 for _, mp, _ in rows]
    TABLE_H = 330
    sheet = Image.new("RGB", (W_SHEET, sum(row_hs) + TABLE_H), (246, 246, 244))
    draw = ImageDraw.Draw(sheet)
    y = 0
    kinds = [t("原画像＋患部", "original + defects"), t("目を細めた像", "squint"), t("顕著性", "saliency"),
             t("混雑度＋罫線＋ピル", "congestion + lines + pills")]
    for (rep, mp, label), rh in zip(rows, row_hs):
        pw, ph = panel_dims(mp)
        imgs = [_panel_original(mp, pw, ph, fonts), _panel_squint(mp, pw, ph, fonts), _panel_saliency(mp, pw, ph),
                _panel_congestion(mp, pw, ph)]
        for k, (img, kind) in enumerate(zip(imgs, kinds)):
            cx = k * COL_W
            draw.rectangle([cx + 3, y + 3, cx + COL_W - 4, y + rh - 4], fill=(255, 255, 255), outline=(215, 215, 210))
            title = f"{label}［{rep['gate_status']}］ {kind}" if k == 0 else f"{label} {kind}"
            draw.text((cx + PAD + 2, y + 7), _fit_text(draw, title, f_title, COL_W - 2 * PAD - 4), font=f_title,
                      fill=_GATE_COLOR[rep["gate_status"]] if k == 0 else (30, 30, 30))
            sheet.paste(img, (cx + (COL_W - pw) // 2, y + TITLE_H))
        y += rh

    # --- 下部：Δ 表 ------------------------------------------------------------------------------
    draw.rectangle([4, y + 4, W_SHEET - 5, y + TABLE_H - 5], fill=(255, 255, 255), outline=(215, 215, 210))
    if mode == "before":
        cmp = report["comparison"]
        head = t(f"前後比較  改修前 {cmp['gate_status_before']} → 改修後 {cmp['gate_status_after']}　"
                 f"解消した失格: {', '.join(cmp['hard_fails_resolved']) or 'なし'}　新しい失格: {', '.join(cmp['hard_fails_new']) or 'なし'}　"
                 f"ピル反復塊 {cmp['pill_soup']['before']} → {cmp['pill_soup']['after']}",
                 f"Before {cmp['gate_status_before']} -> After {cmp['gate_status_after']}")
        table = [(k, r["before"], r["after"], r["delta"], r["change"]) for k, r in cmp["metrics"].items()]
        notes = cmp["notes"]
        cols = [t("指標", "metric"), t("改修前", "before"), t("改修後", "after"), "Δ", t("判定", "change")]
    else:
        ref = report["reference"]
        head = t("参照比較（参考の手掛かり・合否に使わない）　Δref = 候補 − 参照", "Reference hints (advisory only): delta = candidate - reference")
        table = [(k, r["reference"], r["candidate"], r["delta_ref"], "n/a") for k, r in ref["metrics"].items()]
        notes = ref["notes"]
        cols = [t("指標", "metric"), t("参照", "reference"), t("候補", "candidate"), "Δref", ""]
    draw.text((20, y + 14), _fit_text(draw, head, f_body, W_SHEET - 40), font=f_body, fill=(30, 30, 30))
    labels = {m[0]: m[2] for m in METRICS}
    labels["saliency_spread"] = "顕著性の広がり"
    half = (len(table) + 1) // 2
    change_ja = {"improved": "改善", "worsened": "悪化", "unchanged": "差なし", "n/a": "—"}
    for part, chunk in enumerate([table[:half], table[half:]]):
        bx = 20 + part * (W_SHEET // 2)
        cxs = [bx, bx + 330, bx + 440, bx + 550, bx + 660]
        ty = y + 40
        for cxp, txt in zip(cxs, cols):
            draw.text((cxp, ty), txt, font=f_small, fill=(110, 110, 110))
        ty += 18
        for key, va, vb, dv, change in chunk:
            fmt = METRIC_FMT.get(key, "{:.3f}")
            name = t(labels.get(key, key), key)
            draw.text((cxs[0], ty), _fit_text(draw, name, f_body, 320), font=f_body, fill=(30, 30, 30))
            draw.text((cxs[1], ty), "n/a" if va is None else fmt.format(va), font=f_body, fill=(30, 30, 30))
            draw.text((cxs[2], ty), "n/a" if vb is None else fmt.format(vb), font=f_body, fill=(30, 30, 30))
            draw.text((cxs[3], ty), "n/a" if dv is None else ("+" if dv > 0 else "") + fmt.format(dv), font=f_body,
                      fill=(30, 30, 30))
            if mode == "before":
                _draw_badge(draw, cxs[4], ty + 1, t(change_ja[change], change[:4]), _CHANGE_COLOR[change], f_small, w=56)
            ty += 21
    ny = y + TABLE_H - 22 - 16 * min(2, len(notes))
    for note in notes[:2]:
        draw.text((20, ny), _fit_text(draw, ("! " + note) if fonts.cjk else "! comparability note", f_small, W_SHEET - 40),
                  font=f_small, fill=(200, 40, 40))
        ny += 16
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return out


# =============================================================================
# 8. CLI
# =============================================================================
def write_json(report: Dict[str, Any], out_path: Any) -> Path:
    """レポートを UTF-8 の JSON で保存する（NaN・Infinity は不正な JSON なので許さない）。"""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return out


class _Parser(argparse.ArgumentParser):
    """引数の誤りを入力エラー（終了コード 1）にそろえる。argparse 既定の 2 は FAIL と紛らわしいため。"""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(1, f"error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    p = _Parser(description="人間の初期視覚モデルに基づく UI 視認性の定量診断（総合点なし・絶対失格ゲート＋警告＋前後比較）",
                epilog="矩形は元画像の画素座標 x,y,w,h。終了コード: 0=PASS/WARN、2=FAIL、1=入力エラー")
    p.add_argument("image", help="診断するスクリーンショット（PNG など）")
    p.add_argument("--profile", default="workspace", choices=sorted(set(PROFILES) | set(PROFILE_ALIASES)),
                   help="アプリ種別の参考帯と失格しきい値（既定: workspace）")
    p.add_argument("--out-json", help="JSON レポートの保存先")
    p.add_argument("--out-sheet", help="6 パネル診断シート（患部ヒートマップ）PNG の保存先")
    p.add_argument("--mask", action="append", type=parse_rect, default=[], metavar="x,y,w,h",
                   help="計測から除外する写真・動画サムネ・UGC 領域（複数可）。原画で計算し集計だけ外す")
    p.add_argument("--roi", action="append", type=parse_rect, default=[], metavar="x,y,w,h",
                   help="この画面の主役領域（複数可）。顕著性上位 15%% の集中度を測る。座標は DOM や UI ツリーから取る")
    p.add_argument("--before", help="同一タスク・同一状態の改修前スクリーンショット（各指標の Δ と改善・悪化を出す）")
    p.add_argument("--before-mask", action="append", type=parse_rect, default=[], metavar="x,y,w,h",
                   help="改修前画像の除外域（省略時は改修前をマスクなしで測り、その旨を notes に残す）")
    p.add_argument("--before-roi", action="append", type=parse_rect, default=[], metavar="x,y,w,h",
                   help="改修前画像の主役領域（同じ要素の改修前の位置）")
    p.add_argument("--reference", help="参照する名作 UI のスクリーンショット（構造指標の Δref を参考の手掛かりとして出す）")
    p.add_argument("--reference-mask", action="append", type=parse_rect, default=[], metavar="x,y,w,h",
                   help="参照画像の除外域（YouTube のサムネイルなど）")
    p.add_argument("--out-compare", help="比較シート PNG の保存先（--before があれば前後比較、無ければ参照比較。"
                                         "両方あるときは参照比較を <名前>_reference.png に別保存）")
    return p


def _print_summary(report: Dict[str, Any]) -> None:
    print(f"{report['gate_status']}  profile={report['profile']}  analysis={report['elapsed_ms']:.0f}ms"
          + (f" sheet={report['sheet_ms']:.0f}ms" if "sheet_ms" in report else ""))
    for hf in report["hard_fails"]:
        print(f"  FAIL {hf['id']}: {hf['message']}" + (f" ({hf['metric']}={hf['value']}, threshold {hf['threshold']})"
                                                     if hf["metric"] else ""))
    for wn in report["warnings"]:
        print(f"  WARN {wn['id']}: " + (wn["message"] if wn["id"] != "far_outside_band"
                                        else f"{wn['metric']}={wn['value']} far outside band {wn['advisory_band']}"))
    ps = report["pill_soup"]
    print(f"  pills={ps['filled_pill_count']} (borderless {ps['borderless_pill_count']}) soup_clusters={ps['soup_cluster_count']}"
          f" max_run={ps['max_run']}")
    if report["roi_capture"] and report["roi_capture"].get("union"):
        u = report["roi_capture"]["union"]
        print(f"  roi capture={u['capture_ratio']:.3f} area={u['area_share']:.3f} enrichment={u['enrichment']:.2f}")
    cmp = report["comparison"]
    if cmp:
        print(f"  before {cmp['gate_status_before']} -> after {cmp['gate_status_after']}  {cmp['summary']}"
              f"  resolved={cmp['hard_fails_resolved']} new={cmp['hard_fails_new']}")
    if report["reference"]:
        for k, r in report["reference"]["metrics"].items():
            print(f"  ref {k}: candidate={r['candidate']} reference={r['reference']} delta={r['delta_ref']}")
    for act in report["recommended_actions"][:6]:
        print(f"  - {act}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    if args.out_compare and not (args.before or args.reference):
        print("error: --out-compare には --before か --reference が必要です", file=sys.stderr)
        return 1

    t0 = time.perf_counter()
    try:
        report, maps = audit_image(Path(args.image), args.profile, masks=args.mask, rois=args.roi)
        before = ref = None
        if args.before:
            before = audit_image(Path(args.before), args.profile, masks=args.before_mask, rois=args.before_roi)
            attach_before(report, before[0])
        if args.reference:
            ref = audit_image(Path(args.reference), args.profile, masks=args.reference_mask)
            attach_reference(report, ref[0])
    except (FileNotFoundError, UnidentifiedImageError, Image.DecompressionBombError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.out_sheet:
        t1 = time.perf_counter()
        render_sheet(report, maps, args.out_sheet)
        report["sheet_ms"] = round((time.perf_counter() - t1) * 1000.0, 1)
    if args.out_compare:
        out_cmp = Path(args.out_compare)
        if before is not None:
            render_compare_sheet(report, maps, before[0], before[1], out_cmp, mode="before")
            if ref is not None:
                render_compare_sheet(report, maps, ref[0], ref[1],
                                     out_cmp.with_name(f"{out_cmp.stem}_reference{out_cmp.suffix}"), mode="reference")
        elif ref is not None:
            render_compare_sheet(report, maps, ref[0], ref[1], out_cmp, mode="reference")
    report["total_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
    if args.out_json:
        write_json(report, args.out_json)
    _print_summary(report)
    return 2 if report["gate_status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
