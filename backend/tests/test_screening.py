import sys
from pathlib import Path
from datetime import date, timedelta
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.verify_research_result_consistency import verify_screening
from app.domain.research import Observation
from app.domain.screening import analyze
from app.domain.walk_forward import historical_scores
from app.schemas import ScreeningConfig
from app.services.reports import _screening_section


class ScreeningTests(TestCase):
    def calculate(self, flip=False, minimum=.01, days=65, rolling=False):
        dates = [date(2024, 12, 31)+timedelta(days=i-days) for i in range(days+6)]
        members = {day:set("ABCDE") for day in dates[:-1]}
        series = {"roe":[1,2,3,4,5], "pb":[2,4,6,8,10], "pe":[4,2,5,1,3], "netprofit_yoy":[1]*5}
        raw = {k:[Observation(d, name, values[i], (-1 if flip and d >= dates[days] else 1) * (5-i)/100)
                  for d in members for i,name in enumerate("ABCDE")] for k,values in series.items()}
        params = dict(factor_set="custom", groups=2, validation_start_date="2025-01-01",
                      inverted_factors=["pb"], screening=ScreeningConfig(min_abs_rank_ic=minimum).model_dump())
        if rolling:
            params.update(weighting="rolling_ic", training_window=20, rebalance_interval=2, transaction_cost_bps=10.)
            del raw["netprofit_yoy"]
        return historical_scores(raw, dates, members, params, [])[2]["screening"]

    def test_frozen_directions_redundancy_and_embargo(self):
        before, after = self.calculate(), self.calculate(True)
        self.assertEqual(before["selected"], ["roe","pe"])
        self.assertEqual(before["inverted"], ["roe"])
        self.assertEqual(before["embargo"], "2024-12-31")
        self.assertEqual(before["train_end"], "2024-12-30")
        self.assertEqual(before["selected"], after["selected"])
        self.assertEqual(before["inverted"], after["inverted"])
        for a,b in zip(before["factors"],after["factors"]):
            self.assertEqual(a["rank_ic"], b["rank_ic"])
            self.assertEqual(a["omission"]["days"],4)
            self.assertAlmostEqual(a["omission"]["delta_ic"], -b["omission"]["delta_ic"])
        self.assertEqual(before["factors"][1]["reason"], "相关性过高")
        self.assertEqual(before["factors"][-1]["reason"], "有效日不足")
        self.assertGreater(before["shortlist"]["variant_ic"],0)
        self.assertLess(after["shortlist"]["variant_ic"],0)

    def test_short_training_and_strict_thresholds(self):
        data = self.calculate(days=59)
        self.assertEqual(data["selected"], [])
        self.assertIsNone(data["shortlist"]["delta_ic"])
        self.assertEqual(self.calculate(minimum=.9)["selected"],["roe"])
        for config in [dict(min_abs_rank_ic=-.1),dict(max_correlation=0),dict(max_correlation=True),dict(extra=1)]:
            with self.assertRaises(ValueError):
                ScreeningConfig(**config)

    def test_rolling_and_report(self):
        data = self.calculate(rolling=True)
        self.assertEqual(data["shortlist"]["days"],4)
        self.assertEqual(_screening_section({}),"")
        report = _screening_section({"composite":{"screening":data}})
        self.assertIn("Δ Rank IC",report)
        self.assertIn("相关性过高",report)

    def test_audit_rejects_tampered_marginal_and_direction(self):
        data = self.calculate()
        params = dict(validation_start_date="2025-01-01", factors=[x["key"] for x in data["factors"]],
                      inverted_factors=["pb"], screening=ScreeningConfig().model_dump())
        result = {"composite":{"screening":data}}
        self.assertEqual(verify_screening(result, params)["selected_factors"],2)
        data["inverted"] = []
        with self.assertRaises(ValueError):
            verify_screening(result, params)
        data["inverted"] = ["roe"]
        data["factors"][0]["omission"]["delta_bp"] += 1
        with self.assertRaises(ValueError):
            verify_screening(result, params)

    def test_zero_residual_weight_is_not_a_zero_contribution(self):
        days = [date(2025,1,i) for i in range(1,4)]
        common = [(d,str(i)) for d in days for i in range(4)]
        indexed = {k:{s:Observation(*s,float(s[1])*sign,float(s[1])*.01) for s in common}
                   for k,sign in [("pe",1),("pb",-1)]}
        params = dict(validation_start_date=str(days[-1]), groups=2, inverted_factors=[],
                      screening=ScreeningConfig().model_dump())
        fold = dict(test_start=str(days[-1]), test_end=str(days[-1]), weights={"pe":1.,"pb":0.})
        data = analyze(indexed, common, days, [], params, indexed["pe"].values(), [fold])
        pe,pb = (x["omission"] for x in data["factors"])
        self.assertIsNone(pe["delta_ic"])
        self.assertEqual(pb["delta_ic"],0)
        self.assertAlmostEqual(pb["full_bp"],200)

    def test_rolling_screen_refits_only_after_embargo_and_verifies(self):
        from tools.verify_research_result_consistency import _verify_dynamic
        days = [date(2024,11,1)+timedelta(days=i) for i in range(68)]
        params = dict(factor_set="custom", factors=["roe","pb"], inverted_factors=["pb"],
                      weighting="rolling_screen", validation_start_date=str(days[61]), groups=2,
                      screening=ScreeningConfig().model_dump(), training_window=60,
                      rebalance_interval=2, transaction_cost_bps=10.)
        def run(flip):
            raw = {k:[Observation(d, str(i), i*scale, i*.01*(-1 if flip and d>=days[60] else 1))
                      for d in days[:-1] for i in range(5)] for k,scale in [("roe",1),("pb",-1)]}
            return historical_scores(raw, days, dict.fromkeys(days[:-1], set("01234")), params, [])[3]
        plan, changed = run(False),run(True)
        folds = plan["folds"]
        self.assertEqual(folds[0],changed["folds"][0])
        self.assertNotEqual(folds[1]["mean_ic"],changed["folds"][1]["mean_ic"])
        self.assertEqual(folds[0]["weights"],{"roe":1.,"pb":0.})
        self.assertEqual(folds[1]["selection"]["entered"],[])
        train = list(map(str, days[:60]))
        _verify_dynamic(plan,params,train,0,60)
        folds[0]["weights"]["roe"] = .1
        with self.assertRaises(ValueError):
            _verify_dynamic(plan,params,train,0,60)
        params["screening"]["min_abs_rank_ic"] = 1
        fallback = run(True)["folds"][1]
        self.assertTrue(fallback["selection"]["fallback"])
        self.assertEqual(fallback["weights"],{"roe":.5,"pb":.5})
        self.assertEqual(fallback["selection"]["exited"],["roe"])
