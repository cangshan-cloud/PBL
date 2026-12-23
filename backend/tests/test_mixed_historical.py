import sys
import unittest
from datetime import date, timedelta
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.db import Base
from app.domain.historical_research import (CUSTOM_WINDOWS, HistoricalBar,
                                            calculate_historical_observations, custom_selection)
from app.domain.walk_forward import historical_scores
from app.domain.research import Observation
from app.models import DatasetVersion
from app.services.runs import create_historical_run


class MixedHistoryTests(unittest.TestCase):
    def test_every_nonempty_subset_canonicalizes(self):
        keys = list(CUSTOM_WINDOWS)
        self.assertEqual(len(keys), 8)
        for n in range(1, 9):
            for selected in combinations(keys, n):
                windows, inverted = custom_selection(list(reversed(selected)))
                self.assertEqual(list(windows), list(selected))
                self.assertEqual(inverted, [k for k in selected if k in ("pe", "pb") and n > 1])
                self.assertEqual(custom_selection(list(selected), [])[1], [])

    def test_rejects_empty_unknown_duplicates_and_unselected_signs(self):
        for args in [(None,), ([],), (["pe","pe"],), (["fake"],), (["roe"], ["pb"]),
                     (["roe","pb"], ["roe","roe"])]:
            with self.assertRaises(ValueError):
                custom_selection(*args)

    def test_short_window_and_sign_apply_before_label(self):
        days = [date(2025, 1, 1) + timedelta(days=i) for i in range(7)]
        bars = {"X": {d: HistoricalBar(10+i, None, 10, "1", "0") for i,d in enumerate(days)}}
        args = days, {days[5]: {"X"}}, bars, "reversal_5d"
        pos, _ = calculate_historical_observations(*args)
        neg, _ = calculate_historical_observations(*args, invert=True)
        self.assertEqual(neg[0].factor, .5)
        self.assertEqual(pos[0].factor, -.5)
        self.assertEqual(pos[0].forward_return, neg[0].forward_return)

    def test_unlabeled_signal_not_removed_before_standardization(self):
        day = date(2025, 1, 2)
        def calculate(label):
            raw = {key: [Observation(day, str(i), value, label if i == 4 else i / 100)
                         for i, value in enumerate(values)] for key, values in
                   [("roe",[1,2,4,8,12]), ("reversal_5d",[5,4,3,1,2])]}
            signals = []
            scores = historical_scores(raw, [day], {}, {"factor_set":"custom"}, [], signals=signals)[0]
            return [x.factor for x in signals], len(scores)
        initial, count = calculate(float("nan"))
        later, complete = calculate(.3)
        self.assertEqual(initial, later)
        self.assertEqual((count, complete), (4,5))

    def test_cap_dataset_requirements_and_retry(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            data = DatasetVersion(dataset_key="hs300_2020_2025", name="test", version="test",
                checksum="0"*64, storage_uri="/test", source_filename="manifest.json",
                quality_report={"dataset_kind":"hs300_bundle_v1"}, status="published")
            session.add(data)
            session.commit()
            params = dict(dataset_version_id=data.id, factor_set="custom", factors=["roe","momentum_20d"])
            with self.assertRaisesRegex(ValueError, "公告日"):
                create_historical_run(session,params)
            data.quality_report = {**data.quality_report, "financial":{"symbols":2}}
            session.commit()
            with self.assertRaisesRegex(ValueError, "上限"):
                create_historical_run(session,dict(params,weighting="optimized",max_weight=.4))
            run = create_historical_run(session,dict(params,weighting="optimized",max_weight=.125,
                                         factors=list(CUSTOM_WINDOWS),inverted_factors=["pb","pe"]))
            stored = run.experiment.parameters
            self.assertEqual(stored["inverted_factors"], ["pe","pb"])
            self.assertEqual(len(stored["components"]), 8)
            self.assertEqual(create_historical_run(session,stored).experiment.parameters, stored)
            with self.assertRaisesRegex(ValueError, "跨年验证"):
                create_historical_run(session, dict(params, screening={}))
            screened = create_historical_run(session, dict(params, screening={}, validation_start_date="2025-01-01"))
            config = screened.experiment.parameters
            self.assertEqual(config["screening"], {"min_abs_rank_ic":.01, "max_correlation":.8})
            self.assertEqual(create_historical_run(session, config).experiment.parameters, config)
            for extra in [dict(screening=None),dict(training_window=59)]:
                with self.assertRaisesRegex(ValueError,"滚动筛选"):
                    create_historical_run(session,dict(config,weighting="rolling_screen",**extra))
            dynamic = create_historical_run(session,dict(config,weighting="rolling_screen",training_window=120))
            stored = dynamic.experiment.parameters
            self.assertEqual(create_historical_run(session,stored).experiment.parameters,stored)
