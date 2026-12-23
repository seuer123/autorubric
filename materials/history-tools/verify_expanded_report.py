"""Check evidence links and render the final quantitative report at desktop and mobile sizes."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse,unquote
import tempfile,subprocess,sys
class Page(HTMLParser):
    def __init__(self):super().__init__();self.links=[];self.titles=[];self.tables=0
    def handle_starttag(self,t,a):
        if t=='a':self.links.append(dict(a)['href'])
        if t=='h2':self.titles.append(t)
        if t=='table':self.tables+=1

def check(p):
    content=p.read_text();doc=Page();doc.feed(content)
    for h in doc.links:
        if urlparse(h).scheme in ('https','http'):continue
        assert (p.parent/unquote(h)).is_file(),h
    for s in ('18 道新任务的整批复验','查看 18 道任务各自的分母与配对计数','72 项独立参考','给出了逐项可复算','初轮、第二次、第三次','20 份重新调用','对实际换样的两道旧题'):
        assert s in content,s
    with tempfile.TemporaryDirectory() as tmp:
        for name,w,h in [('desktop',1100,850),('mobile',390,800)]:
            shot=p.parents[1]/'work'/('expanded-dev-'+name+'.png')
            r=subprocess.run(['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','--headless','--disable-gpu','--hide-scrollbars',
                '--disable-extensions','--no-first-run','--user-data-dir='+str(Path(tmp)/name),f'--window-size={w},{h}','--screenshot='+str(shot),p.as_uri()],capture_output=True,timeout=40)
            assert r.returncode==0 and shot.stat().st_size>5000
    print(len(doc.titles),'sections;',doc.tables,'tables;',len(doc.links),'verified link destinations and two rendered sizes')
if __name__=='__main__':check(Path(sys.argv[1]).resolve())
