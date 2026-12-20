"""Attach a verified parallel PDF to an existing paper in a staged Obsidian copy."""
import argparse, json, re, hashlib, shutil
from pathlib import Path
import fitz

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('note','original','parallel','translation'):
        ap.add_argument(key,type=Path)
    a=ap.parse_args()
    if a.note.is_symlink() or a.original.is_symlink(): ap.error('Use a local staging copy')
    note=a.note.read_text(encoding='utf8')
    data=json.loads(a.translation.read_text(encoding='utf8'))
    digest=hashlib.sha256(a.original.read_bytes()).hexdigest()
    if data['sha256']!=digest:ap.error('Wrong original')
    if a.original.name not in note: ap.error('Confirm original link in this note')
    doi=re.search(r'(?im)^doi:\s*["\x27]?([^"\x27\s]+)',note)
    if doi and data.get('doi') and doi[1].lower()!=data['doi'].lower(): ap.error('DOI conflict')
    with fitz.open(a.parallel) as pdf:
        index=pdf.get_toc()
        ids=[item['page'] for item in data['pages']]
        if len(index)!=len(ids) or any(not ent[1].startswith('原文第 '+str(n)+' 页') for ent,n in zip(index,ids)): ap.error('Verify source page map')
        if pdf.metadata.get('title')!=data['title']:ap.error('Wrong translation')
    scope='全文对照' if data['scope']=='full' else '节译 · '+data['selection']
    short=hashlib.sha256(a.parallel.read_bytes()).hexdigest()[:8]
    name=a.original.stem+' - 中英对照 '+short+'.pdf'
    if any(c in name for c in '#|[]^'): ap.error('Use a Markdown-escaped link for this name instead')
    target=a.original.with_name(name)
    if target.exists():
        if target.is_symlink() or target.read_bytes()!=a.parallel.read_bytes():ap.error('File conflict')
    else:shutil.copyfile(a.parallel,target)
    if name in note:
        print('Already linked');return
    body=['## 中英对照阅读',scope,'',f'[[{a.original.name}|英文原文]]　·　[[{name}|中英双栏 PDF]]','']
    for entry,n in zip(index,ids):
        if len(ids)<=10 or n==ids[0] or entry[2]!=n:
            body.append(f'- [[{a.original.name}#page={n}|原文第 {n} 页]] → [[{name}#page={entry[2]}|对照版第 {entry[2]} 页]]')
    block='\n'.join(body)+'\n\n'
    pos=note.find('## 我的批注')
    merged=note[:pos]+block+note[pos:] if pos>=0 else note+'\n\n'+block
    a.note.write_text(merged,encoding='utf8')
    print(target.name)
if __name__=='__main__':main()
