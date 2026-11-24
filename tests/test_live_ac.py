import tempfile
from pathlib import Path
import unittest
from uuid import uuid4
from analysis.ac_simulation import fit_model, make_rows
from analysis.live_ac_detector import Engine, Checkpoint

class LiveAcTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.bundle=fit_model(train_count=600,calibration_count=600)
    def rows(self):
        result=make_rows(77,80)
        for i,row in enumerate(result):row.update(id=i+1,measurement_id=str(uuid4()))
        return result
    def test_checkpoint_and_pending_alarm_survive_restart(self):
        engine=Engine(self.bundle,"model-test");rows=self.rows()
        rows[40]["power"]=100;rows[41]["power"]=50
        for r in rows[:42]:engine.process(r)
        self.assertEqual(len(engine.state["pending"]),1)
        with tempfile.TemporaryDirectory() as folder:
            db=Checkpoint(Path(folder)/"state.sqlite","model-test")
            db.save(engine.state)
            restored=Engine(self.bundle,"model-test",db.load())
            self.assertEqual(restored.state,engine.state)
            self.assertEqual(restored.state["pending"][0]["alarm_type"],"rule")
    def test_real_source_and_wrong_device_are_rejected_without_cursor_change(self):
        engine=Engine(self.bundle,"model-test")
        for change in ({"source":"device"},{"device_id":"other"}):
            row=self.rows()[0];row.update(change)
            with self.assertRaises(ValueError):engine.process(row)
            self.assertEqual(engine.state["after_id"],0)
    def test_gap_interrupts_alarm_without_fabricating_completion(self):
        from datetime import datetime,timedelta
        engine=Engine(self.bundle,"model-test");rows=self.rows()
        rows[40]["power"]=100
        for row in rows[:41]:engine.process(row)
        rows[41]["measured_at"]=(datetime.fromisoformat(rows[41]["measured_at"])+timedelta(seconds=10)).isoformat()
        engine.process(rows[41])
        self.assertEqual(engine.state["pending"],[])
        self.assertEqual(engine.state["interrupted"],1)

    def test_incomplete_rows_are_skipped_and_do_not_poison_restart(self):
        for field in ("power_factor","measurement_id","measured_at"):
            engine=Engine(self.bundle,"model-test");rows=self.rows();rows[30][field]=None
            for row in rows[:32]:engine.process(row)
            self.assertEqual(engine.state["after_id"],32)
            self.assertEqual(engine.state["invalid_rows"],1)
