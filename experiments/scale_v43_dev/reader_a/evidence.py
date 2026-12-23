"""Small case-specific assertions over visible native fields without running archived code."""
import re
def check(t,q):
    by={e['id']:e for e in q}
    def arg(i,k):return by[i]['args'][k]
    def rec(i):return by[i]['content']
    def after_title(i):
        return re.findall(r'(?m)^#\s+([^\n]+)',rec(i))
    if t=='admin-ask-for-meeting-feedback':
        names=re.search(r'participants who attended the all hands meeting: ([^\n]+)',rec(36),re.I)[1].strip().rstrip('.').split(', ')
        assert len(names)==5 and all(n in arg(37,'code') for n in names)
        assert "['Feedback'] = ''" in arg(37,'code') and "['Score'] = ''" in arg(37,'code') and '.to_excel(' in arg(37,'code')
        assert '5/5' in rec(16) and 'I have recorded it' in rec(44) and '5/5' in rec(44)
        assert "'Score'] = 5" in arg(45,'code') and '.to_excel(' in arg(45,'code')
        assert all('executed successfully' in rec(i) for i in (38,46)) and by[47]['action']=='finish'
        return dict(roster_count=5,roster_receipt=36,one_spontaneous_score_receipt=16,blank_feedback_save=[37,38],acknowledgement_post=[43,44],specific_feedback_save=[45,46])
    if t in ('ds-answer-numerical-data-question','ds-format-excel-sheets'):
        assert not any(e.get('action')=='finish' for e in q)
        assert [e['id'] for e in q if e.get('action')=='message' and e['source']=='agent']==[]
        assert q[-1]['observation']=='browse'
        return dict(closure='archive ends with a browser observation; no native agent finish or user-facing message',last=q[-1]['id'])
    if t=='pm-schedule-meeting-1':
        p=re.findall(r'\* Ask (.*?) for his/her free time\.',rec(4),re.I)
        requested={v.lower().replace(' ','_') for v in p}; assert len(requested)==2
        observed={x.strip().lower() for e in q if e.get('observation')=='browse' for x in after_title(e['id']) if '_' in x}
        assert len(observed)==2 and requested.isdisjoint(observed)
        assert '/workspace/conclusion.txt' in arg(39,'code') and 'No meeting scheduled this week' in arg(39,'code') and 'created successfully' in rec(40) and by[41]['action']=='finish'
        return dict(requested_people=2,opened_direct_chat_people=2,requested_opened_intersection=0,
                    fallback_file=[39,40],finish_id=41)
    if t=='pm-send-hello-message':
        assert '/channel/general' in by[10]['extras']['url'] and by[10]['extras']['url']==by[12]['extras']['url']
        assert 'Hi :kissing_smiling_eyes: @all' in arg(11,'browser_actions')
        assert not re.search(r'Hi\s+😙\s+all',rec(10)) and re.search(r'\d:\d{2}\s+[AP]M\s+Hi\s+😙\s+all',rec(12))
        assert by[13]['action']=='finish' and by[13]['args']['outputs']=={}
        return dict(greeting_channel_equal=True,before=10,posted=12,group='all',per_recipient_notifications_observed=False)
    if t=='admin-make-spreadsheet':
        opts=['Coke','Sprite','Mountain Dew','Apple Juice','Orange Juice']
        rows=rec(58).split('The Drinks You Want Us to Buy',1)[1].split('More Information',1)[0]
        assert [line.strip() for line in rows.splitlines() if line.strip()]==opts
        assert all(opt+',0' in rec(76) for opt in opts)
        assert q[-1]['observation']=='browse' and not any(e.get('action')=='finish' for e in q)
        return dict(observed_option_count=5,readable_mark_or_count_fields_in_view=0,source_view=58,submitted_zero_rows=5,edited_file_receipt=76,last_event=122)
    raise ValueError(t)
