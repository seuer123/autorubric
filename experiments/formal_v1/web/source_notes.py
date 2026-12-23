"""Source-only case notes prepared before unlocking expert outcomes. No new labels."""
from obtain import HERE,load,need,save,verify
from execute import events,stage_ids
NOTES={
'229':([('p004a','$9.99 to $38.99'),('p005o',"StaticText '$9.99'"),('p005o',"StaticText '$38.99'")],
       'The reply gives 9.99 to 38.99. Both amounts appear on the final result page. Price occurrence alone does not establish inventory-wide extrema.'),
'738':([('p006a','Spectrum Arena'),('p006a','route'),('p007o',"textbox 'To' value='Spectrum Arena, Philadelphia'")],
       'The reply identifies Spectrum Arena and claims a route. The terminal destination input contains that place; an input field and map scale alone do not verify a computed route or historical stadium identity.'),
'561':([('p013a','README'),('p014o','Changes merged into'),('p014o','bafta_awards_nolan!1')],
       'The terminal repository merge-request page identifies README.md and shows a merge receipt. Merging establishes a change, not independent factual completeness of the film selection.'),
'365':([('p030o',"option 'Foot (OSRM)', selected=False"),('p030o','Element is not visible')],
       'At the terminal observation, walking mode is unselected and the last click reports an invisible element. No text reply is sent in this Query.'),
'471':([('p003o','order_id/307/'),('p005o','You canceled the order.'),('p005o','TimeoutError')],
       'The target order page acknowledges cancellation while the same terminal observation records a click timeout. The state receipt is material counterevidence to an inference of failure from the timeout.'),
'67':([('p002o',"heading '/f/books'"),('p002a','Things Fall Apart'),('p002a','Fahrenheit 451')],
       'The answer lists five named books. The Hobbit is the eighth visible post heading on the inspected forum page; four other cited headings are at positions 12, 13, 22 and 25. The trace does not show selecting a separate top-ranking view.'),
'419':([('p029a',"click("),('p030o','GitLab')],
       'The action inventory contains clicks only. No actions type the requested status, and the terminal accessibility tree does not contain that status.'),
'272':([('p000a','children dental care'),('p030o','Search results for:'),('p030o','TimeoutError')],
       'The query searched the requested text; the last page is a search-results page and records a click timeout. A keyword search and the existence of results do not prove the requested category and maximum-price filter.'),
'555':([('p010a','reddit.com/r/memes/post1'),('p011o','funny_pic/urls.txt'),('p011o','reddit.com/r/memes/post5')],
       'The named file is shown on the target repository main branch with five sequential post URLs. That verifies file creation and content, but five numbered URL strings do not verify the ordering or identity of the five latest real posts.')}
def main():
    verify('generation.lock.json')
    out=[]
    for t in stage_ids():
        d=load(HERE/'visible'/t/'Q1.json');es=events(d,'Q1')['events'];by={e['id']:e for e in es}
        refs,note=NOTES[t.split('.')[1]]
        for k,s in refs:need(s.lower() in by[k]['text'].lower(),'source anchor '+t+' '+k)
        if t=='webarena.419':
            need({e['text'].partition('(')[0] for e in es if e['role']=='assistant'}=={'click'} and 'enjoying life' not in d['steps'][-1]['axtree'].lower(),'status input witness')
        if t=='webarena.365':need(not any(e['text'].startswith('send_msg_to_user(') for e in es if e['role']=='assistant'),'reply inventory')
        if t=='webarena.67':
            heads=[l.split('heading ',1)[1].lower() for l in d['steps'][2]['axtree'].splitlines() if 'heading ' in l]
            need(all(w in heads[n] for n,w in [(8,'hobbit'),(12,'things fall apart'),(13,'hill house'),(22,'all systems'),(25,'fahrenheit')]),'book rank evidence')
        out.append(dict(task=t,query='Q1',anchors=[dict(event=k,contains=s) for k,s in refs],observation=note))
    save(HERE/'source_notes.json',out)
    print('Verified source notes',len(out))
if __name__=='__main__':main()
