import unittest
from importlib.util import find_spec

@unittest.skipUnless(all(find_spec(x) for x in ("numpy","scipy","cv2")),"focal solver dependencies absent")
class FocalTests(unittest.TestCase):
    def fixture(self,focal=267.3,duplicate=False):
        import numpy as np
        from sagaastro.distortion import DistortedCamera
        from sagaastro.optics import Orientation,enu_to_horizontal
        from sagaastro.sky_index import build_index
        cam=DistortedCamera(focal,179.5,139.5)
        ori=Orientation(30,45,13)
        points=[(42,35),(111,42),(229,32),(303,51),(70,125),(165,100),(270,136),(47,218),(145,242),(252,224),(308,235),(202,190)]
        yy,xx=np.indices((280,360));img=np.full((280,360),5.,float);refs=[]
        for i,(x,y) in enumerate(points):
            img+=(180-i*3)*np.exp(-((xx-x)**2+(yy-y)**2)/4)
            h=enu_to_horizontal(ori.camera_to_enu(cam.pixel_to_ray(x,y)))
            refs.append(dict(id=f"s{i}",azimuth_deg=h["azimuth_deg"],altitude_deg=h["altitude_deg"]))
        if duplicate:refs += [dict(r,id="copy-"+r["id"],azimuth_deg=(r["azimuth_deg"]+135)%360) for r in refs]
        index=build_index(refs,neighbors=10,radius_deg=45,triangle_gate_deg=.10)
        return img.astype(np.uint8),refs,index
    def test_continuous_focal_non_grid(self):
        from sagaastro.focal_search import proposal_camera
        from sagaastro.photo_attitude import solve_photo_attitude
        image,refs,index=self.fixture()
        cam,r=proposal_camera(image,index)
        self.assertIsNotNone(cam,r)
        self.assertLess(abs(cam.focal_px-267.3),.5)
        fit=solve_photo_attitude(image,cam,refs,shared_index=index)
        self.assertEqual(fit["diagnostic"],"WITHHELD_RESIDUAL_GATE_PASS",fit)
    def test_ambiguity_and_budget(self):
        from sagaastro.focal_search import estimate_focal
        image,_,index=self.fixture(duplicate=True)
        r=estimate_focal(image,index)
        self.assertEqual(r["status"],"AMBIGUOUS_FOCAL_HYPOTHESES",r)
        self.assertEqual(estimate_focal(image,index,max_hypotheses=1)["status"],"FOCAL_SEARCH_LIMIT")

    def test_competing_focal_duplicate_never_selects(self):
        from sagaastro.focal_search import estimate_focal,resolve_competing_focal
        image,refs,index=self.fixture(duplicate=True)
        report=estimate_focal(image,index,include_competitors=True)
        if report["status"]=="COMPETING_FOCAL_PROPOSALS":
            chosen,diagnostic,trials=resolve_competing_focal(image,index,refs,report,seed_catalog_limit=len(refs))
            self.assertIsNone(chosen,diagnostic)
            self.assertEqual(len(trials),report["competitor_count"])
            self.assertTrue(diagnostic["holdout_used_for_model_selection"])
        else:
            self.assertIn(report["status"],("COMPETING_FOCAL_LIMIT","COMPETING_FOCAL_REFINEMENT_UNRESOLVED"))

    def test_competing_selection_policy(self):
        from unittest.mock import patch
        from sagaastro.focal_search import resolve_competing_focal
        image,refs,index=self.fixture()
        proposal=dict(focal_px=267.3,seed_pair_gate_passed=True)
        report=dict(status="COMPETING_FOCAL_PROPOSALS",competitor_count=2,proposals=[proposal,dict(focal_px=280.,seed_pair_gate_passed=True)])
        def fit(status,n=3):
            return dict(diagnostic=status,training_matches=[{}]*6,withheld_matches=[{}]*n,seed=None)
        scenarios=[
            ([fit("WITHHELD_RESIDUAL_GATE_PASS"),fit("INSUFFICIENT_WITHHELD_MATCHES",0)],"COMPETING_FOCAL_SELECTED",True),
            ([fit("WITHHELD_RESIDUAL_GATE_PASS"),fit("WITHHELD_RESIDUAL_GATE_PASS")],"AMBIGUOUS_FOCAL_HYPOTHESES",False),
            ([fit("WITHHELD_RESIDUAL_GATE_PASS"),fit("SEARCH_LIMIT",0)],"COMPETING_FOCAL_EVALUATION_UNRESOLVED",False),
            ([fit("WITHHELD_RESIDUAL_GATE_PASS",2),fit("INSUFFICIENT_WITHHELD_MATCHES",0)],"COMPETING_FOCAL_NO_UNIQUE_PASS",False)]
        for results,status,selected in scenarios:
            with self.subTest(status=status):
                with patch("sagaastro.photo_attitude.solve_photo_attitude",side_effect=results) as mock:
                    choice,diagnostic,trials=resolve_competing_focal(image,index,refs,report,seed_catalog_limit=len(refs))
                self.assertEqual(mock.call_count,2)
                self.assertEqual(diagnostic["status"],status)
                self.assertEqual(choice is not None,selected)
                self.assertEqual(diagnostic["independent_validation"],"NOT_RUN")
                self.assertEqual(len(trials),2)

    def test_radial_focal_initializer_never_published_without_radial_gate(self):
        from unittest.mock import patch
        from sagaastro.focal_search import resolve_radial_focal
        image,refs,index=self.fixture()
        proposal=dict(focal_px=267.3,proposal_kind="COARSE_RADIAL_INITIALIZER")
        report=dict(status="RADIAL_FOCAL_PROPOSAL_ONLY",proposal=proposal)
        fit=dict(diagnostic="WITHHELD_RESIDUAL_GATE_PASS",training_matches=[{}]*6,
            withheld_matches=[{}]*3,seed=dict(status="HYPOTHESIS_ONLY"))
        with patch("sagaastro.photo_attitude.solve_photo_attitude",return_value=fit):
            with patch("sagaastro.radial_refinement.recover_radial",return_value=(None,dict(status="RADIAL_FIT_REJECTED"))):
                choice,diagnostic,trials=resolve_radial_focal(image,index,refs,report,seed_catalog_limit=len(refs))
        self.assertIsNone(choice)
        self.assertEqual(diagnostic["status"],"RADIAL_FOCAL_RECOVERY_UNRESOLVED")
        self.assertEqual(trials[0]["radial_recovery"]["status"],"RADIAL_FIT_REJECTED")
        with patch("sagaastro.photo_attitude.solve_photo_attitude",return_value=dict(fit,seed=None)):
            with patch("sagaastro.radial_refinement.recover_radial") as recover:
                choice,diagnostic,_=resolve_radial_focal(image,index,refs,report,seed_catalog_limit=len(refs))
                recover.assert_not_called()
        self.assertIsNone(choice)
        self.assertEqual(diagnostic["status"],"RADIAL_FOCAL_INITIALIZER_REJECTED")

    def test_pair_inconsistent_rival_must_be_tested_and_cannot_win(self):
        from unittest.mock import patch
        from sagaastro.focal_search import resolve_competing_focal
        image,refs,index=self.fixture()
        report=dict(status="COMPETING_FOCAL_PROPOSALS",competitor_count=2,proposals=[
            dict(focal_px=267.3,seed_pair_gate_passed=True),
            dict(focal_px=280.,seed_pair_gate_passed=False,seed_pair_max_deg=.15)])
        passed=dict(diagnostic="WITHHELD_RESIDUAL_GATE_PASS",training_matches=[{}]*6,
            withheld_matches=[{}]*3,seed=None)
        rejected=dict(passed,diagnostic="SEED_PIXEL_ASSOCIATION_CONFLICT")
        for results,status in (([passed,rejected],"COMPETING_FOCAL_SELECTED"),
            ([passed,passed],"COMPETING_FOCAL_EVALUATION_UNRESOLVED"),
            ([rejected,passed],"COMPETING_FOCAL_EVALUATION_UNRESOLVED")):
            with self.subTest(status=status):
                with patch("sagaastro.photo_attitude.solve_photo_attitude",side_effect=results) as mock:
                    choice,diagnostic,trials=resolve_competing_focal(image,index,refs,report,seed_catalog_limit=len(refs))
                self.assertEqual(mock.call_count,2)
                self.assertEqual(diagnostic["status"],status)
                self.assertEqual(choice is not None,status=="COMPETING_FOCAL_SELECTED")
                self.assertFalse(trials[1]["seed_pair_gate_passed"])
