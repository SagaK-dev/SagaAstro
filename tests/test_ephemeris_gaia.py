import tempfile,unittest
from pathlib import Path
from importlib.util import find_spec
from sagaastro.gaia import parse_gaia,propagate,create_manifest,load_gaia
from sagaastro.astronomy import time_quantities
from sagaastro.ephemeris import solar_system
from sagaastro.catalog import predict

DATA=b"source_id,ra,dec,ref_epoch,pmra,pmdec,phot_g_mean_mag\n1234567890123456789,0,0,2016,3600,0,4\n"
class GaiaTests(unittest.TestCase):
    def test_pmra_and_identity(self):
        s=parse_gaia(DATA)[0]
        self.assertEqual(s.id,"1234567890123456789")
        self.assertAlmostEqual(propagate(s,2026)[0],.01,places=8)
        self.assertEqual(propagate(s,2016),(0.,0.))
        with self.assertRaises(ValueError): propagate(s,2200)
    def test_local_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"gaia.csv";m=Path(d)/"meta.json";p.write_bytes(DATA)
            create_manifest(p,m,"SELECT ...")
            c=load_gaia(p,m)
            self.assertEqual(len(c.stars),1)
            p.write_bytes(DATA+b"\n")
            with self.assertRaises(ValueError): load_gaia(p,m)
    def test_invalid_epoch(self):
        with self.assertRaises(ValueError): parse_gaia(DATA.replace(b"2016",b"2000"))

@unittest.skipUnless(find_spec("astropy"),"astropy absent")
class EphemerisTests(unittest.TestCase):
    def test_solar_system(self):
        r=solar_system("2020-03-20T04:00:00Z",0,0,0,bodies=("sun","moon","mars"))
        self.assertEqual(len(r["bodies"]),3)
        self.assertLess(min(r["solar_longitude_deg"],360-r["solar_longitude_deg"]),1)
        for b in r["bodies"]:
            self.assertEqual(b["status"],"PREDICTED")
            self.assertTrue(-90<=b["altitude_deg"]<=90)
            self.assertGreater(b["distance_au"],0)
    def test_prediction_policy(self):
        from astropy.time import Time
        from sagaastro.astronomy import _prediction_table
        table,_=_prediction_table()
        mjd=float(table.meta["predictive_mjd"])+2
        utc=Time(mjd,format="mjd",scale="utc").to_datetime()
        utc=utc.isoformat()+"+00:00"
        r=time_quantities(utc,0,allow_prediction=True)
        self.assertEqual(r["earth_orientation_status"],"PREDICTED_EOP")
        self.assertLess(r["prediction_lead_days"],3)
        with self.assertRaises(ValueError): time_quantities(utc,0,allow_prediction=True,max_prediction_days=1)
    def test_gaia_prediction(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"gaia.csv";m=Path(d)/"meta.json";p.write_bytes(DATA)
            create_manifest(p,m,"SELECT ...")
            r=predict(load_gaia(p,m),"2020-01-01T00:00:00Z",0,0,0)
            self.assertEqual(r["stars"][0]["status"],"PREDICTED")
