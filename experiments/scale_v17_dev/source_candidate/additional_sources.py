"""Reproduce the public archive lookup from saved public catalogue snapshots, optionally reread pinned Git trees."""
import sys,re
from audit import CACHE,H,REV,h,json,urllib,emit
def fetched(name):return (CACHE/name).read_bytes()
def paths(tree):
    return [r['path'] for r in tree if r['type']=='blob' and
            re.search(r'(?:outputs?[^/]*\.zip|travel/run\d/|(?:rollouts?|runs?|traces?|trajectories|outputs?|results?)/.*travel.*\.(?:jsonl?|parquet)|(?:^|/)travel.*(?:rollout|trace|run)[^/]*\.(?:jsonl?|parquet))',r['path'],re.I)
            and 'train_task_trajectories' not in r['path']]
def run(online=False):
    issues=json.loads(fetched('issue-index.json'));comments=json.loads(fetched('issues-comments.json'))
    archive={}
    for r in issues:
        if r.get('pull_request'):continue
        vals=sorted(set(re.findall(r'https://github.com/user-attachments/files/\d+/[^\s\])>]+\.zip',r.get('body') or '',re.I)))
        if vals:archive[str(r['number'])]=vals
    assert set(archive)=={'48','51'}
    comments_scope=[r for r in comments if int(r['issue_url'].rsplit('/',1)[1]) in [33,42,43,48,50,51]]
    assert not any(re.search(r'https?://',r['body']) for r in comments_scope)
    trees=json.loads(fetched('additional-tree-probes.json'));result=[]
    for row in trees:
        assert row['complete'];result.append({'repo':row['repo'],'tree_sha':row['commit_or_tree'],'source_at_check':row['uri'],'candidate_paths':row['matching_paths']})
    for n,repo in [('gaia-multitude-forge','gaialogicag/gaia-multitude-forge'),('capybara','pkc000pkc/capybara'),('agent_rl_state_bench','geostigma-hj/agent_rl_state_bench')]:
        tree=json.loads(fetched(n+'-repository-tree.json'));assert not tree['truncated']
        result.append({'repo':repo,'tree_sha':tree['sha'],'source_at_check':f'https://github.com/{repo}','candidate_paths':paths(tree['tree'])})
    if online:
        for row in result:
            base='https://api.github.com/repos/'+row['repo']+'/git/trees/'+row['tree_sha']+'?recursive=1'
            data=json.loads(urllib.request.urlopen(base,timeout=20).read())
            assert not data['truncated'] and data['sha']==row['tree_sha']
            old=[p['path'] if isinstance(p,dict) else p for p in row['candidate_paths']]
            assert paths(data['tree'])==old
    snapshots=['issue-index.json','issues-comments.json','official-branches.json','official-forks.json','additional-tree-probes.json','capybara-results-card.source','official-leaderboard-script.source']
    out={'public_source_pages':{'issue_index':'https://api.github.com/repos/microsoft/STATE-Bench/issues?state=all&per_page=100&page=1',
           'comments':'https://api.github.com/repos/microsoft/STATE-Bench/issues/comments?per_page=100','submission_spec':'https://github.com/microsoft/STATE-Bench/blob/'+REV+'/docs/SUBMIT.md',
           'lead_33':'https://github.com/microsoft/STATE-Bench/issues/33','lead_50':'https://github.com/microsoft/STATE-Bench/issues/50',
           'lead_50_report':'https://github.com/pkc000pkc/capybara/blob/8d172fa789219bdd001efe8f1e489676791cd7d6/examples/state-bench/RESULTS.md'},
        'issue_rows_including_pr':len(issues),'actual_issue_rows':sum(not r.get('pull_request') for r in issues),'submission_zip_links':archive,
        'relevant_comments_searched':len(comments_scope),'repository_tree_searches':result,
        'all_named_candidate_archive_paths':sum(len(r['candidate_paths']) for r in result),
        'full_fork_list':len(json.loads(fetched('official-forks.json'))),'default_branch_forks_inspected':len(trees)-3,
        'third_submission_verified':False,'fourth_submission_verified':False,
        'scope':'Official issue upload route, relevant comments, main/dev/leaderboard trees, forks whose last push postdated fork creation, and three specifically identified repositories. Filename-pattern search of trees and publisher-result links. Repositories, remote artifacts or branches not appearing in these checked locations may exist. A leaderboard line, tool harness, training data, score table or usage log is not a same-task public test trajectory.',
        'public_snapshot_hashes':{k:h(fetched(k)) for k in snapshots}}
    emit('additional_sources.json',out);return out
if __name__=='__main__':print(run('--recheck-online' in sys.argv)['all_named_candidate_archive_paths'])
