import unittest
from datetime import datetime,timedelta,timezone
import random
from analysis.ac_simulation import fit_model,detect


def live_demo_rows():
    rng=random.Random(42);rows=[];start=datetime(2026,11,24,tzinfo=timezone.utc)
    for i in range(75):
        voltage=round(rng.uniform(225,235),2);power=round(rng.uniform(45,55),2)
        if 15<=i<40:power=round(power+8,2)
        if 50<=i<55:power=100.
        rows.append(dict(device_id="ac-demo-01",source="simulator",voltage=voltage,power=power,power_factor=.8,
                         measured_at=(start+timedelta(seconds=1.08*i)).isoformat()))
    return rows

class AcV2Tests(unittest.TestCase):
    def test_small_live_demo_shift_is_detected_by_ai(self):
        bundle=fit_model(algorithm="elliptic")
        flags=detect(bundle,live_demo_rows())
        self.assertTrue(any(flags["ai"][15:40]))
        self.assertFalse(any(flags["rule"][15:40]))
        self.assertEqual(bundle["metadata"]["model_version"],2)
    def test_old_backend_can_still_be_reproduced(self):
        bundle=fit_model(train_count=600,calibration_count=600,algorithm="isolation_forest")
        self.assertEqual(bundle["metadata"]["model_version"],1)
        self.assertEqual(len(detect(bundle,live_demo_rows())["hybrid"]),75)

    def test_rule_spike_cannot_create_ai_echo_after_normal_return(self):
        bundle=fit_model(algorithm="elliptic")
        rows=live_demo_rows()
        # Isolate the five-sample high-power pulse; preceding load remains normal.
        rng=random.Random(55)
        for i,row in enumerate(rows):row["power"]=100. if 50<=i<55 else rng.uniform(45,55)
        flags=detect(bundle,rows)
        self.assertFalse(any(flags["ai"][55:65]))
