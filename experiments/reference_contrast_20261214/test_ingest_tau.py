"""Exercise ingest_tau with synthetic public panels in temporary directories only."""
from hashlib import sha256
import io
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest

import ingest_tau as bridge


class TestIngest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.archive = self.root / 'pairs.tar.gz'
        self.out = self.root / 'private/local_tau'
        self.row = dict(task_id='synthetic', query_job_id='heldout')
        self.jobs, self.panels, self.choices = {}, {}, {}
        for pool, panel in bridge.PANELS.items():
            src = dict(kind='public', study='study', panel=panel)
            tracks = []
            for i in range(6):
                role = 'query' if i == 5 else 'support'
                key = 'heldout' if i == 5 else ('shared' if not i else pool + str(i))
                alias = 'q35_35b' if not i or (i < 5 and pool == 'repeats') else key
                repeat = i + 1 if pool == 'repeats' and i < 5 else 1
                meta = dict(alias=alias, study='study', seed=2, repeat=repeat)
                self.jobs[key] = dict(meta, repeat=str(repeat), role=role, model='private-model')
                steps = [dict(role='user', content='request'),
                         dict(role='assistant', content='response-' + key),
                         dict(role='user', content='Customer: ###STOP###')]
                tracks.append(dict(id=key, role=role, model='private-model', steps=steps,
                                   provenance=dict(**meta, prompt_sha256='same')))
            task = dict(domain='tau', title='synthetic', requirements=[], goal='goal',
                        policy='policy', tools=[], provenance=dict(src, source_id='synthetic'),
                        trajectories=tracks)
            self.panels[pool] = dict(schema_version=1, provenance=src, tasks=[task])
            self.row[pool + '_path'] = f'local-panels/tau/{panel}/visible/tau-0000.json'
            for i, method in enumerate(bridge.METHODS, 1):
                self.choices['synthetic', pool, method] = dict(job_a='shared', job_b=pool + str(i),
                                                                total_turns='2')

    def pack(self, extra=None):
        with tarfile.open(self.archive, 'w:gz') as archive:
            for pool, data in self.panels.items():
                raw = json.dumps(data).encode()
                self.row[pool + '_sha256'] = sha256(raw).hexdigest()
                member = tarfile.TarInfo(self.row[pool + '_path'])
                member.size = len(raw)
                archive.addfile(member, io.BytesIO(raw))
            if extra:
                archive.addfile(tarfile.TarInfo(extra))

    def run_import(self):
        bridge.ingest(self.archive, self.out, [self.row], {'synthetic': self.jobs}, self.choices)

    def rejected(self):
        with self.assertRaises(ValueError):
            self.run_import()
        self.assertEqual(list(self.out.parent.iterdir()), [])

    def test_blind_pairs_and_query(self):
        self.pack()
        self.run_import()
        record, = json.loads((self.out / 'provenance.json').read_text())
        self.assertEqual(len(record['generation']), 6)
        query, = (self.out / 'queries').glob('*.json')
        self.assertIn('response-heldout', query.read_text())
        for gid, item in record['generation'].items():
            data = (self.out / 'generation' / f'{gid}.json').read_bytes()
            self.assertEqual(sha256(data).hexdigest(), item['sha256'])
            for excluded in (b'heldout', b'private-model', b'provenance', b'###STOP###'):
                self.assertNotIn(excluded, data)
            group = json.loads(data)
            self.assertEqual(group['topic'], json.loads(query.read_text())['topic'])
            self.assertEqual([e[1]['content'] for e in group['examples']],
                             ['response-' + job for job in item['jobs']])
        with self.assertRaises(FileExistsError):
            self.run_import()
        self.assertTrue(query.exists())

    def test_hash_and_unexpected_members(self):
        self.pack()
        self.row['repeats_sha256'] = '0' * 64
        self.rejected()
        for extra in ('../unexpected', self.row['multi_path']):
            self.pack(extra)
            self.rejected()
        self.assertFalse((self.root / 'unexpected').exists())

    def test_panel_mismatches_with_valid_hashes(self):
        task = self.panels['repeats']['tasks'][0]
        tracks = task['trajectories']
        for obj, key, value in [(task, 'goal', 'different'), (tracks[0], 'role', 'query'),
                                (tracks[2], 'id', 'multi2'), (tracks[2]['provenance'], 'seed', 8),
                                (tracks[0]['steps'][1], 'content', 'different support'),
                                (tracks[-1]['steps'][1], 'content', 'different query')]:
            with self.subTest(key=key, value=value):
                old, obj[key] = obj[key], value
                self.pack()
                self.rejected()
                obj[key] = old

    def test_query_or_wrong_pool_in_frozen_choices(self):
        self.pack()
        for job in ('heldout', 'multi1', 'shared'):
            self.choices['synthetic', 'repeats', 'limited_distance']['job_b'] = job
            self.rejected()


if __name__ == '__main__':
    unittest.main()
