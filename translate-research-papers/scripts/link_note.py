"""Attach a verified parallel PDF to an existing paper in a staged Obsidian copy."""
import argparse, json, re, hashlib, shutil
from pathlib import Path
import fitz

def normalize_doi(value):
    value=re.sub(r'^doi\s*:\s*','',(value or '').strip(),flags=re.I)
    return re.sub(r'^https?://(?:dx\.)?doi\.org/','',value,flags=re.I).strip().lower()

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
    if not re.search(r'\[\[(?:[^\]\n|#]+/)?'+re.escape(a.original.name)+r'(?=\||#|\]\])',note):
        ap.error('Confirm the exact original wiki link in this note')
    doi=re.search(r'(?im)^doi:[ \t]*["\x27]?([^"\x27\r\n]+)',note)
    if doi and data.get('doi') and normalize_doi(doi[1])!=normalize_doi(data['doi']): ap.error('DOI conflict')
    with fitz.open(a.original) as original:
        if not original.is_pdf or original.needs_pass: ap.error('Unreadable source PDF')
        count=len(original)
    ids=[item['page'] for item in data['pages']]
    if not ids or any(type(n) is not int or not 1<=n<=count for n in ids) or ids!=sorted(set(ids)):
        ap.error('Invalid source page list')
    if data['scope']=='full':
        if ids!=list(range(1,count+1)): ap.error('Cannot mark missing pages as a full translation')
    elif data['scope']!='excerpt' or not data.get('selection'): ap.error('Invalid translation scope')
    fingerprint=hashlib.sha256(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    with fitz.open(a.parallel) as pdf:
        if not pdf.is_pdf or pdf.needs_pass: ap.error('Unreadable translation')
        index=pdf.get_toc()
        if len(index)!=len(ids) or any(not ent[1].startswith('原文第 '+str(n)+' 页') for ent,n in zip(index,ids)): ap.error('Verify source page map')
        targets=[ent[2] for ent in index]
        if targets[0]!=1 or targets!=sorted(set(targets)) or targets[-1]>len(pdf): ap.error('Invalid translation bookmarks')
        if pdf.metadata.get('title')!=data['title']:ap.error('Wrong translation')
        if pdf.metadata.get('keywords')!='translation-v1:'+fingerprint:
            ap.error('PDF does not match the supplied translation data. Verify older editions separately or regenerate with parallel.py.')
        expected='中文译文' if data['scope']=='full' else '中文节译'
        for page in pdf:
            if expected not in re.sub(r'\s','',page.get_text(clip=fitz.Rect(620,0,850,35))):
                ap.error('Translation scope disagrees with PDF')
    scope='全文对照' if data['scope']=='full' else '节译 · '+data['selection']
    # Repeated exports of the same translation can have different PDF timestamps.
    for old in a.original.parent.iterdir():
        if not old.name.startswith(a.original.stem+' - 中英对照 ') or old.suffix!='.pdf' or old.is_symlink() or not old.is_file():
            continue
        if '[['+old.name+'|' not in note: continue
        try:
            with fitz.open(old) as prev:
                if not prev.needs_pass and prev.metadata.get('keywords')=='translation-v1:'+fingerprint and prev.get_toc()==index:
                    print('Already linked');return
        except (RuntimeError,ValueError):
            continue
    short=hashlib.sha256(a.parallel.read_bytes()).hexdigest()[:8]
    name=a.original.stem+' - 中英对照 '+short+'.pdf'
    if any(c in name for c in '#|[]^'): ap.error('Use a Markdown-escaped link for this name instead')
    target=a.original.with_name(name)
    if target.exists():
        if target.is_symlink() or target.read_bytes()!=a.parallel.read_bytes():ap.error('File conflict')
    else:shutil.copyfile(a.parallel,target)
    if '[['+name+'|' in note:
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
