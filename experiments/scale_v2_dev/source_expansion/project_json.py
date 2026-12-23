"""Structural JSON traversal. Deselected value spans are skipped lexically, never decoded."""
import json
import re

TOKEN=re.compile(rb'"(?:[^"\\]|\\.)*"|[\[\]{}:,]|[^\s\[\]{},:"]+')
class Document:
    def __init__(self, blob):
        self.raw=blob
    def ws(self,i):
        raw=self.raw
        while i<len(raw) and raw[i] in b' \t\n\r':i+=1
        return i
    def end(self,i):
        raw=self.raw;n=len(raw);i=self.ws(i)
        if raw[i] in (91,123):
            depth=0
            for m in TOKEN.finditer(raw,i):
                tag=raw[m.start()]
                if tag in (91,123):depth+=1
                elif tag in (93,125):
                    depth-=1
                    if depth==0:return m.end()
            raise ValueError('unterminated container')
        m=TOKEN.match(raw,i)
        if not m:raise ValueError('invalid JSON scalar')
        return m.end()
    def fields(self,i=0):
        raw=self.raw;i=self.ws(i)
        if raw[i]!=123:return {}
        i=self.ws(i+1);res={}
        while raw[i]!=125:
            j=self.end(i);key=json.loads(raw[i:j]);i=self.ws(j)
            if raw[i]!=58:raise ValueError('colon expected')
            i=self.ws(i+1);j=self.end(i);res[key]=(i,j);i=self.ws(j)
            if raw[i]==44:i=self.ws(i+1)
        return res
    def array(self,span):
        raw=self.raw;i=self.ws(span[0]);stop=span[1]
        if raw[i]!=91:raise ValueError('not array')
        i=self.ws(i+1)
        while i<stop and raw[i]!=93:
            j=self.end(i);yield (i,j);i=self.ws(j)
            if raw[i]==44:i=self.ws(i+1)
    def scalar(self,span):
        a,b=span
        if self.raw[a] in (123,91):raise ValueError('expected metadata scalar')
        return json.loads(self.raw[a:b])
