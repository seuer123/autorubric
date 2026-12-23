from prepare import HERE,sha,load,put
INTAKE=HERE.parent/"oro_intake"
EXPECTED="5925ffb341303bc1d9c03c46be647bc06a4737b3e77468dd9294a0c1e4ebb172"
IDS=["TF8-composed-503550","TF8-composed-501210","TF8-composed-504221","TF8-composed-506082"]
def bound():
    lock=INTAKE/"registration.lock.json"
    assert sha(lock)==EXPECTED
    paths=load(lock)["files_relative_experiments"]
    for name in ["roster.json","protocol.json"]:
        p=INTAKE/name
        assert paths[p.relative_to(INTAKE.parents[1]).as_posix()]==sha(p)
    roster=load(INTAKE/"roster.json")
    assert roster['reference_shards']['part1']==IDS
    a=load(INTAKE/"protocol.json");b=load(HERE/"protocol.json")
    assert a['endpoints']==b['endpoints'] and a['policy']==b['policy']
    return {r['task']:r['held_out_query']['episode'] for r in roster['tasks'] if r['task'] in IDS}
if __name__=="__main__":
    put("role_binding.json",{"query":bound(),"registration_sha256":EXPECTED,"own_protocol_sha256":sha(HERE/"protocol.lock.json")})
