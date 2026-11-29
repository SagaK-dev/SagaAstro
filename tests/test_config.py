import unittest
from sagaastro.config import defaults, validate, calibration_after_edit, readiness

class ConfigurationTests(unittest.TestCase):
    def test_defaults_safe_and_nullable(self):
        c = validate(defaults())
        self.assertIsNone(c["site"]["latitude_deg"])
        self.assertFalse(c["runtime"]["external_api"])
        self.assertFalse(c["storage"]["auto_delete"])
        self.assertFalse(c["storage"]["share"])

    def test_invalid_latitude(self):
        c = defaults()
        c["site"]["latitude_deg"] = 91
        with self.assertRaises(ValueError):
            validate(c)

    def test_nonfinite_and_boolean_numbers(self):
        for value in (float("nan"), float("inf"), True, 10**1000):
            c = defaults()
            c["camera"]["fps"] = value
            with self.subTest(value=type(value)), self.assertRaises(ValueError):
                validate(c)

    def test_azimuth_normalization(self):
        c = defaults()
        c["optics"]["azimuth_deg"] = 360
        self.assertEqual(validate(c)["optics"]["azimuth_deg"], 0)

    def test_invalid_range(self):
        c = defaults()
        c["detection"].update(min_duration_s=2, max_duration_s=1)
        with self.assertRaises(ValueError):
            validate(c)

    def test_offline_conflict(self):
        c = defaults()
        c["runtime"]["network"] = True
        with self.assertRaises(ValueError):
            validate(c)

    def test_reject_unknown_key(self):
        c = defaults()
        c["runtime"]["api_key"] = "not allowed"
        with self.assertRaises(ValueError):
            validate(c)

    def test_calibration_invalidation(self):
        old = defaults()
        new = defaults()
        new["camera"]["width_px"] = 1920
        self.assertEqual(calibration_after_edit(old,new,"VALID"), "INVALID")
        self.assertEqual(calibration_after_edit(old,new,"NOT_CALIBRATED"), "NOT_CALIBRATED")

    def test_readiness_never_claims_observation(self):
        c = defaults()
        c["site"].update(latitude_deg=35, longitude_deg=138)
        self.assertEqual(readiness(c)["site_coordinates"], "ENTERED")
        self.assertEqual(readiness(c)["celestial_coordinates"], "NOT_ESTABLISHED")
