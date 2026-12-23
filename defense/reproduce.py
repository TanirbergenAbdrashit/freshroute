"""Reproduce the loading study in a separate folder and compare objectives."""
from pathlib import Path
import pandas as pd

from defense import measure


def main():
    reference = measure.ROOT / "defense"
    measure.OUT = measure.ROOT / "replays" / "loading"
    measure.OUT.mkdir(exist_ok=True, parents=True)
    measure.archive()
    measure.run()
    for file, columns in [
        ("inputs.csv", None),
        ("summary.csv", ["case", "seed", "objective", "method", "value"]),
    ]:
        actual = pd.read_csv(measure.OUT / file, usecols=columns)
        expected = pd.read_csv(reference / file, usecols=columns)
        pd.testing.assert_frame_equal(actual, expected, check_exact=False, atol=1e-7, rtol=1e-8)
    print("Inputs and all 180 objective values match the reference study.")


if __name__ == "__main__":
    main()
