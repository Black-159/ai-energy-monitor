import unittest
from datetime import datetime, timedelta, timezone
from analysis.ac_simulation import make_rows, window_features, fit_model, detect, evaluate

class AcTrainingTests(unittest.TestCase):
    def test_generator_is_reproducible_and_runs_are_distinct(self):
        a=make_rows(1,100);b=make_rows(2,100)
        self.assertEqual(a,make_rows(1,100))
        self.assertNotEqual(a,b)
        self.assertTrue(all(r["source"]=="simulator" for r in a))

    def test_window_is_causal_and_resets_on_gap_and_off(self):
        rows=make_rows(3,100)
        features=window_features(rows)
        self.assertEqual(features[:40],window_features(rows[:40]))
        changed=[dict(r) for r in rows]
        changed[50]["measured_at"]=(datetime.fromisoformat(changed[50]["measured_at"])+timedelta(seconds=5)).isoformat()
        self.assertIsNone(window_features(changed)[50])
        changed=[dict(r) for r in rows];changed[50]["power"]=0
        self.assertIsNone(window_features(changed)[50])
        self.assertIsNone(window_features(changed)[51])

    def test_fitted_bundle_records_separate_normal_seeds(self):
        bundle=fit_model(train_count=600,calibration_count=600)
        self.assertNotEqual(bundle["metadata"]["train_seed"],bundle["metadata"]["calibration_seed"])
        self.assertEqual(bundle["metadata"]["scope"],"synthetic_ac_45_55w")
        self.assertGreater(bundle["metadata"]["train_features"],100)

    def test_detection_does_not_depend_on_evaluation_labels(self):
        bundle=fit_model(train_count=600,calibration_count=600)
        rows=make_rows(901,1800,events=True)
        flags=detect(bundle,rows)
        report=evaluate(rows,flags)
        self.assertEqual(len(flags["hybrid"]),len(rows))
        self.assertEqual(len(report["hybrid"]["events"]),4)
        self.assertEqual(flags,detect(bundle,rows))
        self.assertEqual(rows[0]["source"],"simulator")

    def test_evaluation_separates_alarm_tail_from_new_false_alarm(self):
        rows=make_rows(901,1800,events=True)
        decisions=[False]*len(rows)
        decisions[150:154]=[True]*4
        decisions[200:202]=[True]*2
        result=evaluate(rows,{"hybrid":decisions})["hybrid"]
        self.assertEqual(result["false_alarm_episodes"],1)
        self.assertEqual(result["outside_event_periods"],2)
        self.assertEqual(result["false_positive_samples"],3)

    def test_saved_model_binds_inference_settings(self):
        import tempfile
        import joblib
        from pathlib import Path
        from unittest.mock import patch
        import analysis.ac_simulation as ac
        bundle=fit_model(train_count=600,calibration_count=600)
        rows=make_rows(901,1800,events=True)
        expected=detect(bundle,rows)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"trusted-local-test.joblib"
            joblib.dump(bundle,path)
            loaded=joblib.load(path)
            with patch.object(ac,"WINDOW",20),patch.object(ac,"STREAK",100),patch.object(ac,"RULE_W",1000):
                self.assertEqual(expected,detect(loaded,rows))
