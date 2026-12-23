from project import *
def main():
 p='src/benchmark_api_mcp.py';b=urllib.request.urlopen(BASE+p,timeout=18).read();ls=b.decode().splitlines()
 excerpt={str(i+1):l.strip() for i,l in enumerate(ls) if 715<=i<=775 or 'clear_all_carts' in l or 'reset_all' in l or ('cart' in l.lower() and any(k in l.lower() for k in ('clear','reset','setup','prepopulat')))}
 write(H/'state_contract.json',{'source_path':p,'source_sha256':sh(b),'url':BASE+p,'lines':excerpt})
 print('\n'.join(f'{i} {s}' for i,s in excerpt.items() if 'cart' in s.lower() or 'for task' in s.lower())[:2500])
if __name__=='__main__':main()
