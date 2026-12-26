#!/usr/bin/env python3
"""CSV集計ツール

売上CSVなどの表データを読み込み、カテゴリ別・月別に集計して
集計結果CSVとグラフ画像（PNG）を出力します。

使い方:
    python csv_summary.py sample_data/sales.csv
    python csv_summary.py data.csv --category 商品カテゴリ --value 金額 --date 日付
    python csv_summary.py data.csv --out-dir output
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # GUIのない環境でも画像を保存できるようにする
import matplotlib.pyplot as plt
import pandas as pd


def load_csv(path: Path) -> pd.DataFrame:
    """CSVを読み込む。日本語CSVで多いUTF-8 / Shift_JISの両方に対応。"""
    for encoding in ("utf-8-sig", "cp932"):
        try:
            return pd.read_csv(path, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"文字コードを判定できませんでした: {path}")


def summarize_by_category(df: pd.DataFrame, category: str, value: str) -> pd.DataFrame:
    """カテゴリ別に件数・合計・平均・構成比を集計する。"""
    grouped = df.groupby(category)[value]
    summary = pd.DataFrame(
        {
            "件数": grouped.count(),
            "合計": grouped.sum(),
            "平均": grouped.mean().round(1),
            "最大": grouped.max(),
            "最小": grouped.min(),
        }
    ).sort_values("合計", ascending=False)
    total = summary["合計"].sum()
    summary["構成比(%)"] = (summary["合計"] / total * 100).round(1) if total else 0.0
    return summary.reset_index()


def summarize_by_month(df: pd.DataFrame, date_col: str, value: str) -> pd.DataFrame:
    """月別に件数と合計を集計する。"""
    dates = pd.to_datetime(df[date_col], errors="coerce")
    work = df.assign(_month=dates.dt.to_period("M").astype(str))
    work = work[work["_month"] != "NaT"]
    grouped = work.groupby("_month")[value]
    summary = pd.DataFrame({"件数": grouped.count(), "合計": grouped.sum()})
    return summary.reset_index().rename(columns={"_month": "年月"})


def save_charts(
    by_category: pd.DataFrame,
    by_month: pd.DataFrame | None,
    category: str,
    value: str,
    out_dir: Path,
) -> list[Path]:
    """集計結果を棒グラフ・折れ線グラフのPNGとして保存する。"""
    # 日本語フォントがあれば優先して使う（文字化け防止）
    from matplotlib import font_manager

    available = {f.name for f in font_manager.fontManager.ttflist}
    for candidate in ("Noto Sans CJK JP", "Noto Serif CJK JP", "IPAexGothic", "Hiragino Sans", "Yu Gothic", "Meiryo"):
        if candidate in available:
            plt.rcParams["font.family"] = candidate
            break
    saved: list[Path] = []

    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(by_category[category].astype(str), by_category["合計"], color="#4C78A8")
    ax.set_title(f"{category}別 {value}合計")
    ax.set_ylabel(value)
    ax.tick_params(axis="x", rotation=30)
    for label in ax.get_xticklabels():
        label.set_ha("right")
    fig.tight_layout()
    path = out_dir / "chart_by_category.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    saved.append(path)

    if by_month is not None and not by_month.empty:
        fig, ax = plt.subplots(figsize=(8, 4.5))
        ax.plot(by_month["年月"], by_month["合計"], marker="o", color="#F58518")
        ax.set_title(f"月別 {value}合計の推移")
        ax.set_ylabel(value)
        ax.tick_params(axis="x", rotation=30)
        for label in ax.get_xticklabels():
            label.set_ha("right")
        ax.grid(alpha=0.3)
        fig.tight_layout()
        path = out_dir / "chart_by_month.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        saved.append(path)

    return saved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSVをカテゴリ別・月別に集計してCSVとグラフを出力します")
    parser.add_argument("csv", type=Path, help="入力CSVファイル")
    parser.add_argument("--category", default="カテゴリ", help="カテゴリ列名（既定: カテゴリ）")
    parser.add_argument("--value", default="金額", help="集計対象の数値列名（既定: 金額）")
    parser.add_argument("--date", default="日付", help="日付列名。月別集計に使用（既定: 日付）")
    parser.add_argument("--out-dir", type=Path, default=Path("output"), help="出力先フォルダ（既定: output）")
    args = parser.parse_args(argv)

    if not args.csv.exists():
        print(f"ファイルが見つかりません: {args.csv}", file=sys.stderr)
        return 1

    df = load_csv(args.csv)
    missing = [c for c in (args.category, args.value) if c not in df.columns]
    if missing:
        print(f"列が見つかりません: {missing} / 実際の列: {list(df.columns)}", file=sys.stderr)
        return 1

    # 数値列を数値化し、変換できない行は集計から除外する
    df[args.value] = pd.to_numeric(df[args.value], errors="coerce")
    before = len(df)
    df = df.dropna(subset=[args.value])
    if len(df) < before:
        print(f"数値に変換できない行を {before - len(df)} 件除外しました")

    args.out_dir.mkdir(parents=True, exist_ok=True)

    by_category = summarize_by_category(df, args.category, args.value)
    category_csv = args.out_dir / "summary_by_category.csv"
    by_category.to_csv(category_csv, index=False, encoding="utf-8-sig")
    print(f"\n[{args.category}別集計]")
    print(by_category.to_string(index=False))
    print(f"保存: {category_csv}")

    by_month = None
    if args.date in df.columns:
        by_month = summarize_by_month(df, args.date, args.value)
        month_csv = args.out_dir / "summary_by_month.csv"
        by_month.to_csv(month_csv, index=False, encoding="utf-8-sig")
        print("\n[月別集計]")
        print(by_month.to_string(index=False))
        print(f"保存: {month_csv}")

    for chart in save_charts(by_category, by_month, args.category, args.value, args.out_dir):
        print(f"保存: {chart}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
