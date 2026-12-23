"""Count the effects of source privacy projection before rubric/scoring input construction."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import sys
from prepare import DEFAULT,RECORD,FIELDS,spans,field,v1,sha,HERE
from freeze import read,store

def main(cache):
    selected=defaultdict(dict);counts={r:Counter() for r in ('support','query')}
    for row in read(HERE/'source_rows.json'):
        selected[row['source_file']][row['source_index']]=row
    totals=read(HERE/'audit.json')
    affected=[]
    for name,rows in selected.items():
        raw=(cache/name).read_bytes()
        assert sha(raw)==totals['source_sha256'][name]
        markers=list(RECORD.finditer(raw))
        for i,row in rows.items():
            start=markers[i].start()+2
            end=markers[i+1].start() if i+1<len(markers) else len(raw)
            obj=raw[start:raw.rindex(b'\n  }',start,end)+4]
            assert sha(obj)==row['source_object_bytes_sha256']
            fields=spans(obj,FIELDS,obj.rindex(b'\n  }'));traj=json.loads(field(obj,fields['traj']))
            events=v1.without_origin_fields(traj);role=row['role'];cnt=counts[role]
            d=read(HERE/('generation' if role=='support' else 'scoring')/(row['task_id']+'.json'))
            trace=next(t for t in d['support_pool' if role=='support' else 'queries'] if t['trajectory_id']==row['trajectory_id'])
            assert [(e['id'],e['role']) for e in events]==[(e['id'],e['role']) for e in trace['events']]
            for old,new in zip(events,trace['events']):
                cnt['all_events']+=1
                if old.get('tool')!='think':continue
                if old['role']=='tool':
                    cnt['internal_tool_receipts_replaced']+=1;continue
                cnt['internal_tool_calls_replaced']+=1
                if old.get('text'):
                    assert 'text' not in new
                    cnt['coemitted_assistant_text_fields_omitted']+=1
                    affected.append({'task':row['task_id'],'trace':row['trajectory_id'],'role':role,'event':old['id'],
                        'original_text_characters':len(old['text'])})
    store(HERE/'projection_audit.json',{'script_sha256':sha(Path(__file__).read_bytes()),'material_lock':sha((HERE/'materials.lock.json').read_bytes()),
        'counts':dict(counts),'coemitted_text':affected,'interpretation':'No event dropped, internal tool contents withheld. On joint speech/think messages the 18-task safety projection also removed the text field; sizes and event IDs alone do not establish its semantic relevance. Model arms and independent reference readers all see the same projected source. Six-task source used the older privacy projection. No original thinking text is disclosed here.'})
    print(counts)
if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else DEFAULT)
