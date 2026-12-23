"""Pure static v23 DOM access. Keep identities and native line witnesses across an archived click."""
import re
from hashlib import sha256

ARTICLE=re.compile(r"^\s*\[(\d+)\] article\b")
HEADING=re.compile(r"^\s*\[\d+\] heading '(.*)'(?:,|$)")
LINK=re.compile(r"^\s*\[\d+\] link '(.*?)'(?:,|$)")
VOTE=re.compile(r"^\s*\[(\d+)\] button '(Downvote|Retract downvote)'")
CLICK=re.compile(r"""^click\(['"]\[?(\d+)\]?['"]\)$""")

def widgets(step):
    """Nearest enclosing article; vote, title and forum must come from that same subtree."""
    lines=step["axtree"].splitlines(); result={};article=None
    for i,l in enumerate(lines):
        m=ARTICLE.search(l);indent=len(l)-len(l.lstrip())
        if m:article=dict(id=m[1],indent=indent,article_line=i+1);continue
        if article is None:continue
        if l.strip() and indent<=article["indent"]:article=None;continue
        title=HEADING.search(l)
        if title and "title" not in article:article.update(title=title[1],heading_line=i+1)
        forum=LINK.search(l)
        if forum and i and lines[i-1].strip()=="StaticText 'in'":article.update(forum=forum[1],forum_line=i+1)
        v=VOTE.search(l)
        if v and "title" in article and "forum" in article:
            result[v[1]]=dict(article=article["id"],title=article["title"],forum=article["forum"],control=v[2],button=v[1],
                               lines={k:lines[n-1].strip() for k,n in (("article",article["article_line"]),("title",article["heading_line"]),
                                     ("forum",article["forum_line"]),("control",i+1))},
                               line_numbers={k:n for k,n in (("article",article["article_line"]),("title",article["heading_line"]),("forum",article["forum_line"]),("control",i+1))})
    return result

def identity(o):
    return (o["article"],o["title"],o["forum"])

def receipt_rows(doc):
    pages=[widgets(step) for step in doc["steps"]];rows=[]
    for i,step in enumerate(doc["steps"][:-1]):
        m=CLICK.fullmatch(step["action"] or "")
        if not m or m[1] not in pages[i] or m[1] not in pages[i+1]:continue
        before,after=pages[i][m[1]],pages[i+1][m[1]]
        if identity(before)!=identity(after) or before["control"]==after["control"]:continue
        rows.append(dict(step=i,button=m[1],before=before,after=after,action=step["action"],events=[f"p{i:03}o",f"p{i:03}a",f"p{i+1:03}o"]))
    return pages,rows

def retained_votes(doc):
    pages,rows=receipt_rows(doc)
    retained={}
    for r in rows:
        a=r["before"];b=r["after"];bid=r["button"]
        if a["control"]!="Downvote" or b["control"]!="Retract downvote":continue
        if bid not in pages[0] or bid not in pages[-1]:continue
        first,last=pages[0][bid],pages[-1][bid]
        if not (identity(first)==identity(a)==identity(last) and first["control"]=="Downvote" and last["control"]=="Retract downvote"):continue
        retained.setdefault(identity(a),r)
    return list(retained.values())
