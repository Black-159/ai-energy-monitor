import unittest
from measurement_schema import Measurement
from pydantic import ValidationError

class AcTests(unittest.TestCase):
    def test_active_power_is_not_overwritten_by_vi(self):
        m=Measurement(device_id="ac-01", voltage=230,current=1,power=115,power_factor=.5,energy_wh=12,frequency_hz=50)
        self.assertEqual(m.power,115)
    def test_invalid_values_rejected(self):
        for extra in ({"power_factor":1.1},{"current":-1},{"power":float("nan")},{"frequency_hz":float("inf")}):
            data=dict(device_id="ac-01",voltage=230,current=1,power=115);data.update(extra)
            with self.subTest(extra=extra), self.assertRaises(ValidationError): Measurement(**data)
    def test_dc_legacy_payload_still_accepted(self):
        self.assertEqual(Measurement(device_id="dc",voltage=5,current=.2,power=1).power,1)
