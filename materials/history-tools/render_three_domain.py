from html import escape
from html.parser import HTMLParser
from pathlib import Path
import re
from urllib.parse import unquote, urlparse
from zipfile import ZipFile

repo = Path('/Users/wangxiangyuan/Desktop/autorubric')
base = repo / 'experiments/three_domain_20261202'
out = Path('outputs/三类任务实验与误判复核_2026-12-02.html')
def inline(s):
    s = escape(s)
    def link(m):
        p = base / m.group(2)
        assert p.is_file()
        return f'<a href="{p.as_uri()}">{m.group(1)}</a>'
    s = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', link, s)
    return re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', s)
parts = []
in_list = in_code = False
for line in (base/'README.md').read_text().splitlines():
    if line.startswith('```'):
        in_code = not in_code
        parts.append('<pre><code>' if in_code else '</code></pre>')
    elif in_code:
        parts.append(escape(line)+'\n')
    else:
        if in_list and not line.startswith('- '):
            parts.append('</ul>')
            in_list=False
        if line.startswith('- '):
            if not in_list:
                parts.append('<ul>');in_list=True
            parts.append('<li>'+inline(line[2:])+'</li>')
        elif line.startswith('#'):
            n=len(line)-len(line.lstrip('#'))
            parts.append(f'<h{n}>'+inline(line[n:].strip())+f'</h{n}>')
        elif line:
            parts.append('<p>'+inline(line)+'</p>')
document='''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>三类任务实验与误判复核</title><style>
*{box-sizing:border-box}body{margin:0;font:16px/1.8 system-ui,"PingFang SC",sans-serif;background:#faf9f6;color:#213830}main{max-width:900px;margin:auto;padding:34px clamp(18px,5vw,74px) 65px}h1{font-size:clamp(24px,4vw,36px);line-height:1.35;margin:0 0 18px;border-top:4px solid #245944;padding-top:18px}h2{font-size:23px;border-bottom:1px solid #b6c7bf;padding-bottom:6px;margin:30px 0 14px}h3{font-size:18px;margin-bottom:6px}p,ul{margin:8px 0 15px}li{margin-bottom:8px}ul{padding-left:1.4rem}a{color:#145741;text-underline-offset:3px}pre{padding:12px;background:#edf2ee;overflow:auto}
</style></head><body><main>'''+''.join(parts)+'</main></body></html>'
out.write_text(document)
class Check(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if tag=='a':
            p=Path(unquote(urlparse(dict(attrs)['href']).path));assert p.is_file()
Check().feed(document)
