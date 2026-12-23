"""Measure a replay of the existing shared selector on the frozen development pools."""
import platform
import statistics
import time

from select_pairs import choose
from study_io import BASE, key, load, materials, save, task_ids


def main():
    target = BASE/'runs/selection_profile.json'
    if target.exists():
        print('Archived replay already present:',target)
        return
    rows=[]
    for domain in ('tool','coding','web'):
        for task in task_ids(domain):
            pool=materials(domain,task)['support_pool']
            saved=load(BASE/'runs'/domain/'selection'/(task+'.json'))
            cpu=[]
            elapsed=[]
            for _ in range(7):
                start=time.perf_counter_ns()
                cpu_start=time.process_time_ns()
                result=choose(task,pool)
                cpu.append((time.process_time_ns()-cpu_start)/1e6)
                elapsed.append((time.perf_counter_ns()-start)/1e6)
                if result!={k:v for k,v in saved.items() if k not in ('task','pool_bytes')}:
                    raise ValueError('Selection replay mismatch '+task)
            rows.append({'domain':domain,'task':task,'full_pool_sha256':key(pool),
                'pool_event_count':sum(len(t['events']) for t in pool),'median_cpu_ms':statistics.median(cpu),
                'median_wall_ms':statistics.median(elapsed),'repeats':len(cpu)})
    save(target,{'scope':'Median of seven warmed in-memory replays of the entire joint selector including all-pool features, random, greedy coverage and contrast search; excludes I/O and model time, does not estimate the cost of running each strategy in isolation.',
                 'python':platform.python_version(),'machine':platform.machine(),'rows':rows})
    print(target)


if __name__=='__main__':
    main()
