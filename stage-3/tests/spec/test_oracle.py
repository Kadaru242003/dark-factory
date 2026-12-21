import unittest
from oracle import cmp
from test_versions2 import CHAINS


class OracleSelfCheck(unittest.TestCase):
    """The prediction helper agrees with the ascending chains written from the specification."""
    def test_req_21_s2_16_oracle_agrees_with_spec_chains(self):
        for eco, groups in CHAINS.items():
            for i, gi in enumerate(groups):
                for j, gj in enumerate(groups):
                    for a in gi:
                        for b in gj:
                            self.assertEqual(cmp(eco, a, b), (i > j) - (i < j), (eco, a, b))
