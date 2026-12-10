import json,unittest
from pathlib import Path
from report_quality import summarize_quality,load_archived_quality


class QualityTests(unittest.TestCase):
    def test_exact_archive(self):
        result=load_archived_quality(Path(__file__).with_name('cfg_workspace_result.json'))
        self.assertEqual((result['cases'],result['full_checked'],result['effect_checked']),(992,808,256))
        self.assertEqual(result['effect_only_interval'],(128,128))
        self.assertEqual(result['any_checked_interval'],(936,936))
        self.assertEqual(result['neither_checked_interval'],(56,56))
        self.assertEqual(result['full_checked_reports'],10)
        self.assertEqual(result['candidate_values'],None)
    def test_overlap_not_invented_for_partial_counts(self):
        r=summarize_quality([dict(packet='toy',cases=4,status={'RETURN':2,'UNKNOWN_RETURN':2},source_complete=2,source_effects=2)])
        self.assertEqual(r['effect_only_interval'],(0,2))
        self.assertEqual(r['any_checked_interval'],(2,4))
        self.assertEqual(r['neither_checked_interval'],(0,2))
    def test_invalid_counts_and_duplicate_identity(self):
        row=dict(packet='toy',cases=4,status={'RETURN':2,'UNKNOWN_RETURN':2},source_complete=2,source_effects=2)
        for rows in ([row,row],[{**row,'source_effects':5}],[{**row,'source_complete':3}],[{**row,'status':{'RETURN':2}}],[{**row,'cases':True}],[{**row,'source_effects':-1}]):
            with self.assertRaises(ValueError):summarize_quality(rows)
    def test_unverified_archive_rejected(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'copy.json';p.write_text('{}')
            with self.assertRaises(ValueError):load_archived_quality(p)
    def test_all_small_overlap_cases(self):
        # Enumerate actual sets independently; compare attainable extrema.
        for n in range(1,6):
            sets=[{i for i in range(n) if mask>>i&1} for mask in range(1<<n)]
            for f in range(n+1):
                for e in range(n+1):
                    row=dict(packet='toy',cases=n,status={k:v for k,v in [('RETURN',f),('UNKNOWN_RETURN',n-f)] if v},source_complete=f,source_effects=e)
                    r=summarize_quality([row]);pairs=[(a,b) for a in sets for b in sets if len(a)==f and len(b)==e]
                    for key,vals in [('effect_only_interval',[len(b-a) for a,b in pairs]),('any_checked_interval',[len(a|b) for a,b in pairs]),('neither_checked_interval',[n-len(a|b) for a,b in pairs])]:
                        self.assertEqual(r[key],(min(vals),max(vals)))
