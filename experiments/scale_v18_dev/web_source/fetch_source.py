"""Optional reconstruction downloads: static metadata and exactly one recipe case's four action summaries."""
import argparse
from pathlib import Path
import subprocess
from audit import GH, HF, KEY, MODEL

def main():
    arg=argparse.ArgumentParser()
    arg.add_argument('directory',type=Path)
    arg.add_argument('--proxy')
    opt=arg.parse_args()
    opt.directory.mkdir(parents=True,exist_ok=True)
    slug='KailaiChen/hybridwebagent-baseline-trajectories'
    base=f'https://huggingface.co/datasets/{slug}/resolve/{HF}'
    api=f'https://huggingface.co/api/datasets/{slug}'
    github=f'https://raw.githubusercontent.com/MinorJerry/WebVoyager/{GH}/data'
    files={'hybridweb-meta-v18.json':f'{api}/revision/{HF}',
           'v18-hybrid-tars.json':f'{api}/tree/{HF}/trajectories',
           'hybridweb-manifest-v18.jsonl':f'{base}/manifest.jsonl'}
    for model in MODEL:
        files[f'v18-hybrid-{model}.json']=f'{base}/summaries/{model}/webvoyager/{KEY}.json'
    for name in ('WebVoyager_data.jsonl','reference_answer.json'):
        files['v18-wv-'+name]=f'{github}/{name}'
    for filename,url in files.items():
        dest=opt.directory/filename
        cmd=['curl','--fail','--silent','--show-error','--location','--max-time','35','--retry','2','--retry-all-errors','--max-filesize','6000000']
        if opt.proxy: cmd.extend(['--proxy',opt.proxy])
        temp=dest.with_suffix(dest.suffix+'.partial')
        subprocess.run([*cmd,url,'-o',str(temp)],check=True)
        temp.replace(dest)
if __name__=='__main__':
    main()
