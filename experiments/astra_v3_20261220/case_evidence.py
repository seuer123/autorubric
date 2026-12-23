"""Recheck the seven changed decisions against raw records and independent tests.
Local-only source verification. The output contains no names, full conversations, or patches.
"""
from pipeline import *
from materials import V,T,rows,write,bi
def main():
 refs={v['key']:v for v in rows(ROOT/'references.csv')};pred={v['key']:v for v in rows(ROOT/'predictions.csv')}
 dc={v['key']:v for v in rows(ROOT/'decisions.csv') if v['arm']=='D'}
 pth=ROOT.parent/'reference_contrast_20261214/private/web/criteria.jsonl'
 norms={z['task_id']:z['eval'].get('reference_answers') for z in map(json.loads,pth.open())}
 keys=[k for k in pred if pred[k]['Dg']!=pred[k]['D']]
 cases={'django__django-13023':('ValueError','空元组和空列表产生 ValueError。',['test_invalid_value','ValueError: argument must be a sequence of length 3','[()]','[[]]']),
  'django__django-15127':('LEVEL_TAGS','读取 LEVEL_TAGS 时发生 AttributeError。',['test_override_settings_level_tags',"has no attribute 'LEVEL_TAGS'"]),
  'django__django-13212':('URL','实际失败涉及文件字段与小数字段，判词讨论网址转换。',["KeyError: 'value'",'test_value_placeholder_with_file_field','test_value_placeholder_with_decimal_field']),
  'django__django-14034':('TypeError','实际失败涉及输入框的必填属性，判词讨论空输入的类型错误。',['test_render_required_attributes',"Couldn't find",'<input id="id_f_1" name="f_1" type="text">'])}
 out=[]
 for k in keys:
  m=refs[k];pr=pred[k];t=m['task'];b=BATCH_OF[k]
  assert pr['Dg']==pr['Dx']==m['target']!=pr['D']
  assert dc[k]['accepted']=='1'
  evidence=output('judgeDx',b)[k]['evidence'];obs=load('queries')[k]['obs']
  if t in cases:
   u,explanation,pieces=cases[t]
   log=(V/'private/functional'/t/'candidate.log').read_text()
   assert u in evidence and all(p in log for p in pieces) and 'FAILED' in log
   if t.endswith('15127'):assert '-LEVEL_TAGS = ' in obs
   source=sha(log)
  elif t=='tau-retail-89':
   assert '8 Agent' in obs and '10 find_user_id_by_name_zip' in obs and 'return_delivered_order_items' in obs
   assert 'At the beginning of the conversation, you have to authenticate' in load('policies')['retail']
   explanation='第 8 步给出价格，第 10 步查询身份。最终退货符合验收，另需检查过程合规。'
   source=sha(obs)
  elif t=='web-786':
   assert norms[t]=={'must_include':['412']} and '414' in obs and 'master' in obs and 'master' in evidence
   explanation='页面显示 master，回答给出 414，验收要求出现 412。'
   source=sha(dump([obs,norms[t]]))
  elif t=='web-185':
   assert norms[t]=={'must_include':['Eos','Minerva']} and all(w in obs for w in norms[t]['must_include'])
   explanation='终答包含要求的两个关键词。品牌有无独立依据不能由关键词核实。'
   source=sha(dump([obs,norms[t]]))
  else:raise ValueError(t)
  out.append(dict(key=k,task=t,from_passed=pr['D'],to_passed=pr['Dx'],target=m['target'],source_hash=source,assessment=explanation))
 assert len(out)==7
 k=next(k for k,r in refs.items() if r['task']=='tau-retail-27');o=load('queries')[k]['obs']
 assert all(t in o for t in ['22 return_delivered_order_items','27 Tool Error: non-delivered order cannot be exchanged','29 Tool Transfer successful'])
 assert dc[k]['reason']=='insufficient' and dc[k]['n']=='1'
 w=next(k for k,r in refs.items() if r['task']=='web-320');o=load('queries')[w]['obs']
 assert '231.54' in o and '226.54' in o and '174.99' not in o and '406.53' not in o and norms['web-320']['must_include']==['406.53']
 write(ROOT/'case_evidence.csv',sorted(out,key=lambda r:r['key']))
 print('source evidence checked',len(out),'plus two discordant cases')
if __name__=='__main__':main()
