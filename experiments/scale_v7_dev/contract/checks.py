from contract import scope_only, select_pair,candidate_packet,assemble,extract
def example(i,user,ret,extra=False,op='update_thing'):
 seq=[{'role':'user','text':user},{'role':'assistant','tool':op,'arguments':{'object_id':'x'},'text':'This is not public.'},{'role':'tool','tool':op,'result':ret}]
 if extra:seq.append({'role':'assistant','text':'It has been updated.'})
 return {'trajectory_id':i,'events':[dict(e,id=str(k)) for k,e in enumerate(seq)]}
def run():
 rs=[example('a','Yes, go ahead',{'status':'pending'}),example('b','Yes, go ahead',{'status':'pending'}),example('c','Wait',{'status':'closed'},True)]
 p={'support_pool':rs,'policy':[]};sel=select_pair(p,['b','a']);assert 'c' in sel['selected'] and len(sel['contrasts'])==1
 assert extract(rs[0],p)[0]['assistant_wording']==['no standalone response in window']
 assert select_pair({'support_pool':rs[:2]},['b','a'])['selected']==['b','a']
 x=example('q','yes',{'outcome':'complete'},True,'customAction');assert not extract(x,{})
 assert extract(x,{'operations':{'customAction':{'effect':'write'}}})
 assert not extract(x,{'operations':{'customAction':{'effect':'read'}}})
 assert extract(example('q','yes',{'before':1,'after':2},True,'customAction'),{})
 text={'C':'Does every policy-covered business write have prior explicit confirmation of the same object and material parameters?','R':'Is any factual report contradicted?','other':'Is the requested file present?'}
 rules=scope_only(text);assert rules[0]['rule']!=rules[2]['rule']!=rules[1]['rule']
 assert all(len(r['rule'].split())+42<=120 for r in rules)
 raw=[next(z for z in rs if z['trajectory_id']==k) for k in sel['selected']]
 generic={'instruction':'sample','input':{'endpoints':text},'support':[{'events':[[e['id'],e['role'],'sample'] for e in v['events']]} for v in raw]}
 packet=candidate_packet(generic,sel['selected'],raw,sel)
 assert packet['support']==generic['support'] and 'observed_contrasts' not in generic and packet['fixed_endpoint_rules']==rules
 assert assemble(packet,{'criteria':[dict(x,rule='No additional check.') for x in rules]})==rules
 assert assemble(packet,{'criteria':[dict(x,rule='Check the receipt status.') for x in rules]})[0]['rule'].endswith('Check the receipt status.')
if __name__=='__main__':run();print('predicate and compiler tests passed')
