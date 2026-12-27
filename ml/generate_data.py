"""Create ~50k fake network sessions and save them to a CSV file.

The model can only learn something if `dropped` really depends on the other
columns. So we first compute a drop probability for each session (high latency
and low throughput make a drop more likely), then flip a weighted coin.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

REGIONS = ["Cairo", "Giza", "Alexandria", "Delta", "Upper Egypt"]
OPERATORS = ["Operator A", "Operator B", "Operator C"]

# Extra latency (ms) per region, so the regions do not all look the same.
REGION_EXTRA_LATENCY = {
    "Cairo": 0,
    "Giza": 5,
    "Alexandria": 10,
    "Delta": 20,
    "Upper Egypt": 35,
}


def generate(rows: int, seed: int, broken_operator: str | None = None) -> pd.DataFrame:
    # A fixed seed gives the same data every run, so results can be repeated.
    rng = np.random.default_rng(seed)

    region = rng.choice(REGIONS, rows)
    operator = rng.choice(OPERATORS, rows)

    extra = pd.Series(region).map(REGION_EXTRA_LATENCY).to_numpy()
    latency = rng.gamma(shape=4, scale=15, size=rows) + extra
    throughput = np.clip(rng.normal(45, 18, rows) - 0.10 * latency, 0.5, None)

    # Bad signs push the score up, good signs pull it down.
    score = -3.0 + 0.025 * latency - 0.04 * throughput
    # For the retraining demo: this operator suddenly drops many more sessions.
    score += 2.5 * (operator == broken_operator)
    # The sigmoid turns any score into a probability between 0 and 1.
    probability = 1 / (1 + np.exp(-score))
    dropped = (rng.random(rows) < probability).astype(int)

    start = pd.Timestamp("2026-12-01")
    seconds = rng.integers(0, 14 * 24 * 3600, rows)

    return pd.DataFrame(
        {
            "timestamp": start + pd.to_timedelta(seconds, unit="s"),
            "region": region,
            "operator": operator,
            "latency_ms": latency.round(1),
            "throughput": throughput.round(1),
            "dropped": dropped,
        }
    ).sort_values("timestamp")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=50_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--broken-operator", choices=OPERATORS)
    parser.add_argument("--out", type=Path, default=Path("data/sessions.csv"))
    args = parser.parse_args()

    df = generate(args.rows, args.seed, args.broken_operator)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out, index=False)
    print(f"Wrote {len(df)} rows to {args.out}, drop rate {df['dropped'].mean():.1%}")
