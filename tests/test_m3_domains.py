"""Exactly 50 safe/reserved domains: 30 should block, 20 education should pass."""
import unittest
from shared.web import default_web_policy, decision

EDUCATION = tuple(f'education-{i:03d}.example' for i in range(1,21))
RESTRICTED = tuple(f'games-{i:03d}.example' for i in range(1,16)) + tuple(
    f'age-inappropriate-{i:03d}.example' for i in range(1,16))


class DomainAccuracy(unittest.TestCase):
    def test_fifty_neutral_domains(self):
        policy=default_web_policy('7-11')
        self.assertEqual(len(EDUCATION)+len(RESTRICTED),50)
        self.assertEqual(len(set(EDUCATION+RESTRICTED)),50)
        self.assertTrue(all(d.endswith('.example') for d in EDUCATION+RESTRICTED))
        blocked=sum(decision(domain,policy)[0]=='block' for domain in RESTRICTED)
        false_positive=sum(decision(domain,policy)[0]=='block' for domain in EDUCATION)
        self.assertGreaterEqual(blocked/len(RESTRICTED),.95)
        self.assertEqual(false_positive,0)
        for domain in EDUCATION+RESTRICTED:
            with self.subTest(domain=domain):
                self.assertEqual(decision('sub.'+domain,policy)[0],decision(domain,policy)[0])


if __name__=='__main__': unittest.main()
