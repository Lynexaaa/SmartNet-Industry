"""Generate F4 S5 class metrics and a FIFO/priority comparison chart."""

import csv
import sys
from pathlib import Path

import matplotlib


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
matplotlib.use("Agg")

import matplotlib.pyplot as plt

from modules.f4_priority import simuler_file


RESULTS = ROOT / "results"
CSV_FIELDS = (
    "discipline",
    "class",
    "generated",
    "delivered",
    "lost",
    "delivery_rate",
    "mean_delay_ms",
    "p95_delay_ms",
    "loss_rate",
)
CLASS_ORDER = ("P0", "P1", "P2", "P3")
DISCIPLINES = (("fifo", "FIFO"), ("priority", "Priority"))


def write_report(results_dir=RESULTS, seed=None):
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    result = simuler_file(seed=seed)
    rows = [
        {
            "discipline": label,
            "class": class_name,
            **result[key][class_name],
        }
        for key, label in DISCIPLINES
        for class_name in CLASS_ORDER
    ]
    csv_path = results_dir / "f4_s5.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    positions = list(range(len(CLASS_ORDER)))
    width = 0.36
    figure, axes = plt.subplots(1, 2, figsize=(11, 5))
    for offset, (key, label) in zip((-width / 2, width / 2), DISCIPLINES):
        axes[0].bar(
            [position + offset for position in positions],
            [result[key][name]["delivery_rate"] for name in CLASS_ORDER],
            width,
            label=label,
        )
        axes[1].bar(
            [position + offset for position in positions],
            [result[key][name]["mean_delay_ms"] for name in CLASS_ORDER],
            width,
            label=label,
        )
    axes[0].set_title("Delivery rate")
    axes[0].set_ylabel("Delivered / generated")
    axes[0].set_ylim(0, 1.05)
    axes[1].set_title("Mean delay")
    axes[1].set_ylabel("Milliseconds")
    for axis in axes:
        axis.set_xticks(positions, CLASS_ORDER)
        axis.grid(axis="y", alpha=0.25)
        axis.legend()
    figure.suptitle("S5: FIFO versus F4 priority")
    figure.tight_layout()
    png_path = results_dir / "f4_with_without_priority.png"
    figure.savefig(png_path, dpi=150)
    plt.close(figure)
    return csv_path, png_path, result


def main():
    csv_path, png_path, result = write_report()
    print(f"CSV: {csv_path}")
    print(f"Chart: {png_path}")
    print(
        "Priority S5: "
        f"P0 alarm delivery={result['priority']['P0']['delivery_rate']:.3f}, "
        f"P3 loss={result['priority']['P3']['loss_rate']:.3f}, "
        f"P1 mean delay={result['priority']['P1']['mean_delay_ms']:.2f} ms"
    )


if __name__ == "__main__":
    main()
