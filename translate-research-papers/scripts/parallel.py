"""Lay out GPT-authored translations opposite unmodified source pages. No network calls."""
import argparse, json, io, re, hashlib, unicodedata
from pathlib import Path
import fitz
import reportlab
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont

W,H=1230,850
LEFT=fitz.Rect(15,37,604,820)
X,R=646,1195
NAVY='#102E46'
INK='#182D3B'
TEAL='#006B70'
GRAY='#516B7C'
FONT_DIR=Path(reportlab.__file__).parent/'fonts'

def setup():
    for name,src in [('SC',io.BytesIO(fitz.Font('china-s').buffer)),('Latin',str(FONT_DIR/'Vera.ttf')),('Bold',str(FONT_DIR/'VeraBd.ttf'))]:
        fm.registerFont(TTFont(name,src))
    for path in ['/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf','/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf']:
        if Path(path).exists():
            fm.registerFont(TTFont('Extra',path))
            break

def face(ch,bold=False):
    for key in ['Bold' if bold else 'Latin','SC','Extra']:
        if key in fm.getRegisteredFontNames() and ord(ch) in fm.getFont(key).face.charToGlyph:
            return key
    raise ValueError(f'Glyph unavailable: {ch!r} (U+{ord(ch):04X}). Add a suitable font or use a verified formula crop.')

def width(s,sz,b=False):
    return sum(fm.stringWidth(c,face(c,b),sz) for c in s)

def put(c,x,y,s,sz,color=INK,b=False):
    c.setFillColor(color)
    t=c.beginText(x,H-y)
    last=None
    for ch in s:
        f=face(ch,b)
        if f!=last: t.setFont(f,sz); last=f
        t.textOut(ch)
    c.drawText(t)

def rule(c,x1,y1,x2,y2):
    c.setStrokeColor('#CBDADF');c.setLineWidth(.7);c.line(x1,H-y1,x2,H-y2)

def lines(s,sz,bold=False):
    buf=''
    length=0
    for token in re.findall(r'[A-Za-z0-9]+(?:[.\-/][A-Za-z0-9]+)*|.',s):
        chunks=list(token) if width(token,sz,bold)>R-X-20 else [token]
        for tok in chunks:
            tw=width(tok,sz,bold)
            if buf and length+tw>R-X-1.5*sz and tok not in '。！？、，；：”’）】％,.':
                carry=buf[-1] if buf[-1] in '（“‘【' else ''
                line=buf[:-1] if carry else buf
                if line.strip(): yield line.rstrip()
                buf=carry;length=width(buf,sz,bold)
            if not buf and tok==' ': continue
            buf+=tok;length+=tw
    if buf.strip(): yield buf.rstrip()

def arrange(blocks,sz):
    out=[];y=58
    for item in blocks:
        kind=item['kind']; text=item['text'].strip()
        if not text: raise ValueError('Empty translation block')
        size,color,lead,gap={'title':(21,NAVY,30,11),'h':(sz+2,TEAL,sz*1.55,8),
         'p':(sz,INK,sz*1.63,9),'caption':(sz-.6,INK,sz*1.55,5),
         'meta':(10.5,GRAY,16,9),'note':(11,GRAY,17,8)}[kind]
        bold=kind in ('title','h')
        for para in text.splitlines():
            for ln in lines(para.strip(),size,bold):
                out.append((kind,ln,size,color,lead)); y+=lead
        if out: out[-1]=(*out[-1][:-1],out[-1][-1]+gap);y+=gap
    return out,y

def split(blocks):
    for sz in [14,13.5,13,12.5,12,11.5,11]:
        rows,h=arrange(blocks,sz)
        if h<=812: return [rows]
    rows,_=arrange(blocks,12)
    parts=[]
    while rows:
        y=58;count=0
        for row in rows:
            if y+row[-1]>812:break
            y+=row[-1];count+=1
        while 1<count<len(rows) and rows[count-1][0] in ('title','h'):count-=1
        if count==0:raise ValueError('Line too tall')
        parts.append(rows[:count]); rows=rows[count:]
    return parts

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source',type=Path);ap.add_argument('translation',type=Path);ap.add_argument('output',type=Path)
    a=ap.parse_args()
    if a.output.exists():ap.error('Use a new output file')
    doc=fitz.open(a.source)
    if not doc.is_pdf or doc.needs_pass:ap.error('Need a readable original PDF')
    data=json.loads(a.translation.read_text(encoding='utf8'))
    if data['sha256']!=hashlib.sha256(a.source.read_bytes()).hexdigest():ap.error('Source PDF mismatch')
    pages=data['pages']; ids=[p['page'] for p in pages]
    if not ids or any(type(n) is not int for n in ids) or ids!=sorted(set(ids)) or min(ids)<1 or max(ids)>len(doc):ap.error('Invalid page list')
    if data['scope']=='full':
        if ids!=list(range(1,len(doc)+1)):ap.error('Missing source pages')
    elif data['scope']!='excerpt' or not data.get('selection'):ap.error('Specify full or describe excerpt')
    setup()
    plan=[];toc=[]
    for p in pages:
        blocks=p['blocks']
        if not blocks:ap.error('Each page needs a translation or an explicit explanation')
        chunks=split(blocks)
        toc.append([1,'原文第 '+str(p['page'])+' 页  '+p.get('label',''),len(plan)+1])
        plan.extend((p,k,len(chunks),rows) for k,rows in enumerate(chunks,1))
    stream=io.BytesIO()
    c=canvas.Canvas(stream,pagesize=(W,H),pageCompression=1)
    for i,(p,k,total,rows) in enumerate(plan,1):
        n=p['page']
        c.setFillColor('#F8FBFC');c.rect(614,0,W-614,H,fill=1,stroke=0)
        rule(c,614,0,614,H)
        put(c,26,24,'ORIGINAL',10,GRAY,True)
        put(c,110,24,'原文  /  '+str(n)+'  ·  '+str(len(doc))+' 页',10.5,GRAY)
        put(c,X,24,'中文译文' if data['scope']=='full' else '中文节译',11,TEAL)
        lab=p.get('label','')
        if total>1:lab+=f'   ·   续页 {k}/{total}'
        if width(lab,10.5)>R-X-110:raise ValueError('Shorten label')
        put(c,R-width(lab,10.5),24,lab,10.5,GRAY)
        rule(c,24,34,592,34);rule(c,X,34,R,34)
        y=58
        for kind,ln,sz,color,lead in rows:
            if width(ln,sz,kind in ('h','title'))>R-X:raise ValueError('Line too wide, adjust punctuation')
            put(c,X,y+sz*.75,ln,sz,color,kind in ('h','title')); y+=lead
        footer=data.get('doi','')
        if width(footer,10)>500:raise ValueError('Shorten footer')
        put(c,26,836,footer,10,GRAY)
        note=data.get('selection','中英对照') if data['scope']=='excerpt' else '中英对照'
        if width(note,10)>R-X-100:raise ValueError('Shorten selection')
        rule(c,X,816,R,816)
        put(c,X,836,note,10,GRAY)
        page_no=f'{i:02d} / {len(plan):02d}'
        put(c,R-width(page_no,10,True),836,page_no,10,NAVY,True)
        c.showPage()
    c.save()
    pdf=fitz.open(stream=stream.getvalue(),filetype='pdf')
    for i,(p,_,_,_) in enumerate(plan):
        pdf[i].show_pdf_page(LEFT,doc,p['page']-1,keep_proportion=True)
    pdf.set_toc(toc)
    fingerprint=hashlib.sha256(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    pdf.set_metadata({'title':data['title'],'subject':data['selection'] if data['scope']=='excerpt' else '中英对照',
                      'keywords':'translation-v1:'+fingerprint,'creator':'GPT · Research Translation'})
    rendered=pdf.tobytes(deflate=True,garbage=3)
    with fitz.open(stream=rendered,filetype='pdf') as check:
        if len(check)!=len(plan): raise ValueError('Bad page count')
        for i,(p,_,_,rows) in enumerate(plan):
            right=check[i].get_text(clip=fitz.Rect(620,36,W,815))
            norm=lambda s:re.sub(r'\s','',unicodedata.normalize('NFKC',s))
            if norm(''.join(row[1] for row in rows))!=norm(right):raise ValueError(f'Inspect rendered text page {i+1}')
    with a.output.open('xb') as f:
        f.write(rendered)
    print(json.dumps({'source_pages':ids,'output_pages':len(plan),'first_output_page':dict(zip(ids,[v[2] for v in toc]))}))
if __name__=='__main__':main()
