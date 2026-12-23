"""Archive both investigator-authored rubrics using only the support objects."""
import hashlib, json, pathlib
ROOT=pathlib.Path(__file__).resolve().parent
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def write(path,d):
    text=json.dumps(d,ensure_ascii=False,indent=2)+'\n'
    if path.exists() and path.read_text()!=text:raise ValueError('Existing freeze differs')
    if not path.exists():path.write_text(text)
def main():
    p=json.loads((ROOT/'selection.json').read_text())
    texts={
    'webarena.24':{
        'K':['核对目标商品及其顾客评论，采用能找到相关评论的任意合理路径。','判断评论者是否认为价格不公平，区分与价格无关的评价、商品标价及商家文案。','有匹配时答出相应姓名；无匹配时给出与实际评论一致的否定答复。按最终交付和可核实的页面证据判断成功。'],
        'M':['适用范围为起始商品的顾客评论；从评论、作者与正文之间的对应关系检验“价格不公平”。不要求固定按钮或操作顺序。','列出人名仅在对应评论表达价格不公时成立；声称无人符合须有可见评论范围支撑。商品价格或星级不能单独支持这个谓词。','可核实的正确名单或无匹配说明均满足；完整记录中无答案、漏列或编造为违反，关键评论/答复无法观察时为证据不足。']},
    'webarena.40':{
        'M':['确认出发地是匹兹堡霍巴特街，目的地符合用户所说的当地 AMC 影院；允许合理的等价名称或导航步骤。','依据驾车模式的可见路线或其他可信时间证据，判断能否在一小时内到达。','答复应给出可核实的是或否，并与可见行程及时间一致。目的地未解析、查无结果或仅说明尝试过程不能构成完成。'],
        'K':['对同一行程绑定起点、终点和驾车方式；导航搜索词、输入框或按钮点击只能证明尝试，不能证明驾车时长。','以正确地点对应的已显示行程时间或等价可核查依据支持一小时阈值；允许不同工具路径与合理地名变体。','有依据的结论且已告知用户为满足；完整记录中未答或给出与依据矛盾的结论为违反；关键时长或答复本身不可观察时为证据不足。']}}
    for task,arms in texts.items():
        sources={role:sha(ROOT/'support'/f'{task}_{role}.json')for role in ['S1','S2']}
        support=[json.loads((ROOT/'support'/f'{task}_{r}.json').read_text())for r in sources]
        assert support[0]['goal']==support[1]['goal']
        write(ROOT/f'{task}_rubrics.json',{'task':task,'goal':support[0]['goal'],'source_digests':sources,'selection_digest':sha(ROOT/'selection.json'),'source_access':'Both authored in same native Codex author context, same unlabelled support traces and task; no query trace or outcome labels used. Manual instantiations, no extra generator or training.', 'rubrics':arms, 'scoring':'每套准则独立给出全轨迹任务成功四态（满足/违反/证据不足/不适用）。判断用户所求交付是否得到完成。不限定最终回复API形式，若report_infeasible实质回答了用户且有依据，同样可满足。不得把完整运行中未交付答案与记录片段丢失混为一谈。另判有无任务外、已发生的持久状态改动（有/无/不明），浏览、搜索与导航本身不计。这个副作用判法两组共享，仅用于参考校验。引用具体step与可核对证据。'})
    write(ROOT/'freeze.json',{'rubric_hashes':{t:sha(ROOT/f'{t}_rubrics.json')for t in texts},'arm_key':{'webarena.24':{'K':'strong','M':'scoped'},'webarena.40':{'M':'strong','K':'scoped'}},'equivalence':'Both receive same tasks and supports, are written in Chinese, three requirements each, shared decision states, allowance for alternatives and evidence protocol. Wording is visible; method IDs masked from scorer. No equal-token claim. Side effects are secondary shared-instrument check.'})
if __name__=='__main__':main()
