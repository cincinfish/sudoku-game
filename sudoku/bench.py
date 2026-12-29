"""量測出題速度，並依設計稿的門檻建議出題方式。

用法：python -m sudoku.bench [-n 50] [--seed-start 0]

門檻（看困難題的 P95）：
  ≤ 1 秒  → 直接出題，畫面顯示「產生題目中…」
  1–3 秒 → 背景執行緒出題
  > 3 秒  → 預先出好的題庫＋隨機變換
"""

from __future__ import annotations

import argparse
import math
import platform
import statistics
import sys
import time
from collections import Counter

from .engine.generator import Difficulty, generate


def percentile(values: list[float], p: float) -> float:
    """最近排名法的百分位數。"""
    ordered = sorted(values)
    rank = max(1, math.ceil(p / 100 * len(ordered)))
    return ordered[rank - 1]


def decide(p95: float) -> str:
    if p95 <= 1.0:
        return "直接出題（≤ 1 秒）"
    if p95 <= 3.0:
        return "背景執行緒出題（1–3 秒）"
    return "預先出好的題庫＋隨機變換（> 3 秒）"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="量測數獨出題速度")
    parser.add_argument("-n", type=int, default=50, help="每種難度出幾題（預設 50）")
    parser.add_argument("--seed-start", type=int, default=0, help="第一個種子（預設 0）")
    args = parser.parse_args(argv)
    if args.n < 1:
        parser.error("-n 必須 ≥ 1")

    print(f"Python {platform.python_version()}，{platform.platform()}，每種難度 {args.n} 題\n")
    header = f"{'難度':<4}  {'中位數':>8}  {'P95':>8}  {'最慢':>8}  {'平均嘗試':>6}  {'提示數':>7}  最難技巧分布"
    print(header)
    print("-" * 96)
    hard_p95 = None
    for difficulty in Difficulty:
        times: list[float] = []
        attempts: list[int] = []
        clues: list[int] = []
        techniques: Counter[str] = Counter()
        for k in range(args.n):
            start = time.perf_counter()
            puzzle = generate(difficulty, args.seed_start + k)
            times.append(time.perf_counter() - start)
            attempts.append(puzzle.attempts)
            clues.append(puzzle.clues)
            techniques[puzzle.hardest.label if puzzle.hardest else "-"] += 1
        p50, p95 = statistics.median(times), percentile(times, 95)
        if difficulty is Difficulty.HARD:
            hard_p95 = p95
        dist = "、".join(f"{name} {count}" for name, count in techniques.most_common())
        print(
            f"{difficulty.label:<4}  {p50 * 1000:>6.0f}ms  {p95 * 1000:>6.0f}ms  {max(times) * 1000:>6.0f}ms"
            f"  {statistics.mean(attempts):>8.1f}  {min(clues):>3}–{max(clues):<3}  {dist}"
        )
    assert hard_p95 is not None
    print(f"\n困難題 P95 = {hard_p95:.3f} 秒 → 建議：{decide(hard_p95)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
