"""Check the final slide order, create page images from its PDF, and check untouched pages."""
import argparse
import hashlib
import json
import posixpath
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from xml.etree import ElementTree as ET
import fitz

def part(base, target):
    return posixpath.normpath(posixpath.join(posixpath.dirname(base), target)).lstrip('/')

def relations(z, path):
    name = posixpath.join(posixpath.dirname(path), '_rels', posixpath.basename(path)+'.rels')
    if name not in z.namelist():
        return {}
    return {e.get('Id'):part(path,e.get('Target')) for e in ET.fromstring(z.read(name))
            if e.get('TargetMode') != 'External'}

def inspect(pptx):
    out = []
    with ZipFile(pptx) as z:
        root = 'ppt/presentation.xml'
        index = ET.fromstring(z.read(root))
        rels = relations(z,root)
        for sid in index.find('{*}sldIdLst'):
            path = rels[next(v for k,v in sid.attrib.items() if k.endswith('}id'))]
            tree = ET.fromstring(z.read(path))
            blocks = [''.join(t.text or '' for t in p.findall('.//{*}t')).strip()
                      for p in tree.findall('.//{*}p')]
            blocks = [t for t in blocks if t]
            note = next((p for p in relations(z,path).values() if p.startswith('ppt/notesSlides/notesSlide')),None)
            spoken = []
            if note:
                for sp in ET.fromstring(z.read(note)).findall('.//{*}sp'):
                    ph = sp.find('.//{*}ph')
                    if ph is not None and ph.get('type') in ('dt','sldNum','hdr','ftr','sldImg'):
                        continue
                    spoken.extend(t.text or '' for t in sp.findall('.//{*}t'))
            out.append(dict(chars=sum(map(len,blocks)), pictures=len(tree.findall('.//{*}pic')),
                            text=blocks, notes=''.join(spoken)))
    return out

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('pptx',type=Path)
    ap.add_argument('pdf',type=Path,help='Render of that same PPTX, one slide per page')
    ap.add_argument('output',type=Path,help='New directory, never overwrites a previous run')
    ap.add_argument('--before',type=Path,help='Earlier audit.json for a revision with stable page order')
    ap.add_argument('--allow',default='',help='Comma-separated 1-based page numbers allowed to change')
    ap.add_argument('--width',type=int,default=1920)
    args=ap.parse_args()
    rows=inspect(args.pptx)
    if not rows or args.width<320: ap.error('Need slides and a width of at least 320')
    old=json.loads(args.before.read_text(encoding='utf-8')) if args.before else None
    allow={int(s) for s in args.allow.split(',') if s.strip()}
    if not allow.issubset(range(1,len(rows)+1)): ap.error('Invalid page number')
    if old is not None and (old['width']!=args.width or len(old['pages'])!=len(rows)):
        ap.error('Page count or width differs. Check page mapping before comparing.')
    changed=[]
    flags=[]
    with fitz.open(args.pdf) as doc:
        if len(doc)!=len(rows): ap.error('PDF/PPTX page counts differ')
        args.output.mkdir(parents=True,exist_ok=False)
        with ZipFile(args.output/'逐页预览.zip','w',compression=ZIP_DEFLATED) as archive:
            for i,(page,row) in enumerate(zip(doc,rows),1):
                factor=args.width/page.rect.width
                pic=page.get_pixmap(matrix=fitz.Matrix(factor,factor),alpha=False)
                img=args.output/f'{i:02d}.png'
                pic.save(str(img))
                archive.write(img,img.name)
                row['render']=hashlib.sha256(pic.samples).hexdigest()
                if i not in (1,len(rows)) and row['chars']<20:
                    flags.append(i)
                if old is not None and i not in allow:
                    prior=old['pages'][i-1]
                    keys=[k for k in ('render','text','notes','pictures') if row[k]!=prior[k]]
                    if keys: changed.append([i,keys])
    result=dict(width=args.width,pages=rows,inspect_low_text=flags,unexpected=changed)
    (args.output/'audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(pages=len(rows),inspect_low_text=flags,unexpected=changed)))
    return 1 if changed else 0

if __name__=='__main__':
    raise SystemExit(main())
