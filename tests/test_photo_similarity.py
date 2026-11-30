import unittest
from importlib.util import find_spec
@unittest.skipUnless(find_spec("numpy"),"numpy absent")
class SimilarityTests(unittest.TestCase):
    def fixture(self):
        import numpy as np
        a=np.array([(20,25),(60,37),(113,24),(166,64),(32,92),(85,83),(133,108),(52,145),(105,162),(172,157),(145,185),(19,172)],float)
        b=(a[:,0]+1j*a[:,1]-complex(30,10))/(1.2*np.exp(.22j))
        return a,np.column_stack((b.real,b.imag))
    def test_rotated_scaled_reordered(self):
        import numpy as np
        from sagaastro.photo_similarity import match_similarity
        a,b=self.fixture();order=np.array([5,3,7,1,4,0,8,2,10,9,6,11])
        # Center both arrays inside a plausible image domain.
        b=b+50
        pairs,meta=match_similarity(a,np.vstack((b[order],[[300,300]])))
        self.assertEqual(len(pairs),12)
        self.assertTrue(all(i==order[j] for i,j in pairs))
        self.assertGreater(meta["evaluated_hypotheses"],0)
    def test_search_budget(self):
        from sagaastro.photo_similarity import match_similarity
        a,b=self.fixture()
        with self.assertRaisesRegex(ValueError,"budget"):match_similarity(a,b,max_hypotheses=1)
    def test_repeated_field_refused(self):
        import numpy as np
        from sagaastro.photo_similarity import match_similarity
        a,b=self.fixture();a=a[:9]
        with self.assertRaisesRegex(ValueError,"ambiguous"):
            match_similarity(np.vstack((a,a+[300,0])),a,seed_sources=20)
