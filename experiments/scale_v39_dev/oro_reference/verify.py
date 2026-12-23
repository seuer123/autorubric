"""Verify the prospective protocol without opening any trajectory or result."""
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def main():
    lock = load(HERE / 'protocol.lock.json')
    assert set(lock['files']) == {'protocol.json', 'README.md', 'verify.py'}
    for name, digest in lock['files'].items():
        assert sha(HERE / name) == digest, name
    rules = load(HERE / 'protocol.json')
    paths = rules['source_files_sha256']
    for name, digest in paths.items():
        assert sha(EXPERIMENTS / name) == digest, name
    earlier_a = load(EXPERIMENTS / 'scale_v30_dev/oro_reference_a/protocol.json')
    earlier_b = load(EXPERIMENTS / 'scale_v30_dev/oro_reference_b/criteria.lock.json')
    assert rules['endpoints'] == earlier_a['endpoints'] == earlier_b['definitions']
    assert rules['policy'] == earlier_a['policy'] == earlier_b['policy']
    assert set(rules['direct_certificates']) == set(rules['endpoints'])
    for criteria in rules['direct_certificates'].values():
        assert set(criteria) == {'unit', 'satisfied', 'violated', 'not_applicable'}
    reserve = load(EXPERIMENTS / 'scale_v36_dev/formal_reserve/inventory.json')['ORO']
    role_rows = reserve['rows']
    assert rules['material_scope']['registered_ids'] == [row['task'] for row in role_rows]
    assert len({row['task'] for row in role_rows}) == 19
    assert all(row['support_count'] == row['distinct_support_models'] == 3
               and row['query_count'] == 1 and row['all_roles_match_dedicated_publisher_definition']
               for row in role_rows)
    assert all(row['initial_snapshot_hash_by_episode'] is None for row in role_rows)
    assert rules['material_scope']['planned_endpoint_cells'] == len(role_rows) * len(rules['endpoints']) == 76
    print('Verified 19 metadata records, 57 Support roles, 19 Query roles and 76 planned cells. No episode bodies opened.')


if __name__ == '__main__':
    main()
