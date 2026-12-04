import unittest

import numpy as np
import pandas as pd
from ml_demo import d1_reader
from ml_demo.experiments import analyze


class ModelComparisonTests(unittest.TestCase):
    def test_grid_search_keeps_the_holdout_out_of_model_selection(self):
        group = np.repeat(np.arange(10), 5)
        train = pd.DataFrame(
            {
                "recording": group.astype(str),
                "cv_fold": group % 5,
                "x": group / 4,
                "y": group % 3,
                **{
                    beacon: -50 - group * i
                    for i, beacon in enumerate(d1_reader.BEACONS, 1)
                },
            }
        )
        holdout = train.iloc[:9].drop(columns="cv_fold").assign(recording="holdout")
        first, _ = analyze(train, holdout)
        second, _ = analyze(train, holdout.assign(x=9, y=9))

        self.assertEqual(len(first["candidates"]), 12)
        self.assertTrue(
            all(len(candidate["fold_m"]) == 5 for candidate in first["candidates"])
        )
        self.assertEqual(first["candidates"], second["candidates"])
        self.assertEqual(
            {name: row["params"] for name, row in first["models"].items()},
            {name: row["params"] for name, row in second["models"].items()},
        )
        self.assertEqual(
            set(first["models"]), {"center", "knn", "cart", "random_forest", "ridge"}
        )
        self.assertEqual(first["holdout_windows"], 9)
        self.assertNotEqual(
            first["models"]["ridge"]["holdout"], second["models"]["ridge"]["holdout"]
        )


if __name__ == "__main__":
    unittest.main()
