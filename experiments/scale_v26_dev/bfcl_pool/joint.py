"""Cross-check public user bytes against the final common cards without opening a Query."""
from expand import HERE,hashfile,read,digest,save
def bind():
    manifold=HERE.parent/'bfcl_projection'
    public=read(manifold/'material.lock.json')['files']
    data=read(HERE/'projection_audit.json')['common_projected_user_turns_sha256']
    rows=[]
    for t,expect in data.items():
        key=f'tasks/{t}.json';path=manifold/key
        assert public[key]==hashfile(path)
        cards=read(path);actual=digest(cards['user_turns'])
        assert expect==actual,t
        rows.append({'task':t,'common_card_sha256':hashfile(path),'common_user_sequence_sha256':actual})
    assert len(rows)==28
    save('common_binding.json',{'common_material_lock_sha256':hashfile(manifold/'material.lock.json'),'shared_pool_material_lock_sha256':hashfile(HERE/'material.lock.json'),'rows':rows})
    print('28/28 public user sequences match across old and expanded materials')
if __name__=='__main__':bind()
