"""Freeze what has been fetched, verifiable against each exact S3 listing, without network."""
from fetch import H,C,P,ns,digest,json,ET
def main():
    rows=[]
    for t in P['cases']:
        for r in P['runs']:
            for role in ['trajs','logs']:
                path=C/r/t/role;index=path/'listing.xml'
                row={'task':t,'run':r,'role':role,'objects':[],'unretrieved_registered_objects':[]}
                if index.exists():
                    row['index_sha256']=digest(index.read_bytes());root=ET.fromstring(index.read_bytes())
                    for entry in root.findall(ns+'Contents'):
                        key=entry.findtext(ns+'Key');n=key.rsplit('/',1)[-1]
                        if not (n.endswith(('.traj','.pred','.patch','.eval.log')) or n in ['patch.diff','test_output.txt','report.json']):continue
                        f=path/'objects'/n;size=int(entry.findtext(ns+'Size'))
                        if not f.exists():row['unretrieved_registered_objects'].append({'key':key,'size':size});continue
                        data=f.read_bytes();assert len(data)==size
                        row['objects'].append({'file':n,'key':key,'size':size,'sha256':digest(data),'etag':entry.findtext(ns+'ETag')})
                else:row['missing_listing']=True
                rows.append(row)
    (H/'sources.json').write_text(json.dumps({'preselection_sha256':digest((H/'protocol.json').read_bytes()),'rows':rows},indent=2)+'\n')
if __name__=='__main__':main()
