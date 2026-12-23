"""No external calls and no official annotation access."""
import itertools
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import join_reference as j

class GuardTests(unittest.TestCase):
    def test_grid_rejects_duplicate_missing_or_unknown_rows(self):
        pairs={('t','q')}
        rows=[dict(task='t',query='q',arm=a,endpoint=e,state='satisfied',reason='test',evidence=['p1'])
              for a,e in itertools.product(j.ARMS,j.ENDPOINTS)]
        j.validate_forecasts(rows,pairs)
        for bad in [rows+[rows[0]], rows[1:], [{**r,'endpoint':'other'}for r in rows], [{**r,'state':'ok'}for r in rows]]:
            with self.assertRaises(ValueError): j.validate_forecasts(bad,pairs)

    def test_missing_locks_cannot_call_join_even_when_requested(self):
        with TemporaryDirectory() as directory,patch.object(j,'RUN',Path(directory)),patch.object(j,'join') as join,patch.object(sys,'argv',['join_reference','--join']):
            with self.assertRaises(FileNotFoundError):j.main()
            join.assert_not_called()

    def test_tampering_and_unsafe_members_rejected(self):
        with TemporaryDirectory() as d,patch.object(j,'SCALE',Path(d)):
            f=Path(d)/'fixture.json';f.write_text('x')
            lock=Path(d)/'lock.json'
            for name,hash_,stage,valid in [('fixture.json',j.sha(f),'generation',True),
                                          ('fixture.json','0'*64,'generation',False),
                                          ('fixture.json',j.sha(f),'predictions',False),
                                          ('../fixture.json',j.sha(f),'generation',False)]:
                lock.write_text(json.dumps(dict(stage=stage,files={name:hash_})))
                if valid:self.assertEqual(j.freeze_files(lock,'generation'),{f})
                else:
                    with self.assertRaises(ValueError):j.freeze_files(lock,'generation')

    def test_full_synthetic_chain_replays_and_rejects_rehashed_forecast_change(self):
        with TemporaryDirectory() as directory:
            scale=Path(directory); root=scale/'web'; run=scale/'runs/web'
            def write(folder,name,data):
                path=folder/name
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(json.dumps(data,ensure_ascii=False))
                return path
            def lock(name,stage,files):
                return write(run,name,dict(stage=stage,files={str(p.relative_to(scale)):j.sha(p) for p in files}))
            def trace(tid):
                return {'trajectory_id':tid,'events':[{'id':'e1','role':'tool','text':'fixture evidence'}]}
            tasks=[f'fixture-{i}' for i in range(10)]
            generations={}; scoring={}; sources=[]; gen_index={}; score_index={}; forecasts=[]
            gen_files=set();score_files=set()
            for task in tasks:
                shared=dict(objective=f'Fixture {task}',policy=[],endpoints={e:'fixture' for e in j.ENDPOINTS})
                pool=[trace(i) for i in ['S1','S2','S3']]
                query=trace('Q1')
                generations[task]=j.sha(write(root/'generation',task+'.json',{**shared,'support_pool':pool}))
                scoring[task]=j.sha(write(root/'scoring',task+'.json',{**shared,'queries':[query]}))
                sources.append(dict(task_id=task,trajectory_id='Q1'))
                gen_files.add(write(run/'selection',task+'.json',{k:['S1','S2'] for k in ['random','coverage','contrast']}))
                rules=[dict(endpoint=e,rule='A long synthetic judging rule.') for e in j.ENDPOINTS]
                gi=dict(input=shared,support=[j.projection(x,'web') for x in pool[:2]])
                gh=j.key(gi);gen_index[task]={a:gh for a in j.ARMS}
                gen_files.add(write(run/'gen_inputs',gh+'.json',gi))
                gen_files.add(write(run/'gen_outputs',gh+'.json',dict(raw=json.dumps(dict(criteria=rules)))))
                si=dict(input=shared,rubric=rules,queries=[j.projection(query,'web',query=True)])
                sh=j.key(si);score_index[task]={a:sh for a in j.ARMS}
                judgments=[dict(endpoint=e,state='satisfied',reason='fictional test',query='Q1',evidence=['e1']) for e in j.ENDPOINTS]
                score_files.add(write(run/'score_inputs',sh+'.json',si))
                score_files.add(write(run/'score_outputs',sh+'.json',dict(raw=json.dumps(dict(judgments=judgments)))))
                forecasts.extend(dict(task=task,arm=a,**r) for a in j.ARMS for r in judgments)
            write(root,'sample_manifest.json',dict(tasks=tasks,generation_hashes=generations,scoring_hashes=scoring))
            write(root,'development.json',dict(tasks=tasks));write(root,'source_manifest.json',sources)
            gen_files.add(write(run,'gen_index.json',gen_index))
            score_files.add(lock('generation.lock.json','generation',gen_files))
            score_files.add(write(run,'score_index.json',score_index))
            forecast_path=write(run,'predictions.json',dict(rows=forecasts));score_files.add(forecast_path)
            lock('predictions.lock.json','predictions',score_files)
            with patch.object(j,'ROOT',root),patch.object(j,'RUN',run),patch.object(j,'SCALE',scale):
                self.assertEqual(len(j.validate()[0]),80)
                forecasts[0]['state']='unknown'
                write(run,'predictions.json',dict(rows=forecasts))
                lock('predictions.lock.json','predictions',score_files)
                with self.assertRaisesRegex(ValueError,'differ from frozen blind score'):
                    j.validate()

    def test_ambiguous_or_missing_official_values_are_preserved(self):
        mapping={'yes':'violated','no':'satisfied'}
        self.assertEqual(j.resolve(['No','No'],mapping),'satisfied')
        for val in [[],['Yes','No'],['Partial']]:self.assertIsNone(j.resolve(val,mapping))

if __name__=='__main__':unittest.main()
