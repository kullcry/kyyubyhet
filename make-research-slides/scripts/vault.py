"""Build a new portable Obsidian folder from verified bibliographic records."""
import argparse, hashlib, json, re, shutil, unicodedata
from pathlib import Path
from urllib.parse import quote
from zipfile import ZIP_DEFLATED, ZipFile
import fitz

def label(s):
    return re.sub(r'[\x00-\x1f\\/:*?"<>|#^\[\]]+', ' ', str(s)).strip(' .')[:65] or '未命名'

def directory_name(s):
    # Use explicit, portable directory components; never accept paths.
    if not isinstance(s,str) or not s or s!=label(s) or s in ('.','..','汇报索引') or re.fullmatch(r'(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?',s):
        raise ValueError('Invalid subject/category directory name: '+repr(s))
    return s

def normalize_doi(raw):
    value=re.sub(r'^doi\s*:\s*','',(raw or '').strip(),flags=re.I)
    value=re.sub(r'^https?://(?:dx\.)?doi\.org/','',value,flags=re.I).strip().lower()
    if value and not re.fullmatch(r'10\.\d{4,9}/\S+',value):
        raise ValueError('Invalid DOI: '+value)
    return value

def citation_key(p):
    # Keep meaningful punctuation in technical titles (e.g. charge signs).
    return tuple(' '.join(unicodedata.normalize('NFKC',str(p[k])).casefold().split())
                 for k in ('title','author','year'))

def identity(p,known):
    doi=normalize_doi(p.get('doi'))
    matches=known.get(citation_key(p),set())
    if not doi and len(matches)>1:
        raise ValueError('Several DOIs match this citation; verify version: '+p['title'])
    if not doi and matches:
        doi=next(iter(matches))
    # Keep existing IDs stable for records without a DOI.
    k=doi or re.sub(r'\W+','',unicodedata.normalize('NFKC',p['title']+p['author']+str(p['year'])).casefold())
    return doi,hashlib.sha256(k.encode()).hexdigest()[:12]

def wiki(name,title):
    return '[['+name+'|'+title+']]'

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('records',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--library-first',action='store_true',help='Archive references before assigning slides')
    args=ap.parse_args()
    first=args.library_first
    dest=args.out
    zpath=dest.parent/(dest.name+'.zip')
    mpath=dest.parent/(dest.name+'_待补全文.json')
    if zpath.exists() or dest.exists() or mpath.exists(): ap.error('Choose a new output path')
    records=json.loads(args.records.read_text(encoding='utf8'))
    subject=directory_name(records['subject'])
    if dest.name!=subject: ap.error('Output folder name must equal subject; choose a different parent directory for each stage')
    navigation=subject+'文献导航'
    projects=records['projects']
    known={}
    for project in projects:
        for paper in project['papers']:
            doi=normalize_doi(paper.get('doi'))
            if doi: known.setdefault(citation_key(paper),set()).add(doi)
    catalog={}
    guides={}
    for task in projects:
        name='汇报 - '+subject+' · '+label(task['name'])
        if name in guides: raise ValueError('Duplicate or ambiguous project name')
        guides[name]=['# '+task['name'],wiki(navigation,navigation),'## 备选文献与证据' if first else '## 逐页图源']
        for p in task['papers']:
            doi,key=identity(p,known)
            category=directory_name(p['category'])
            if key not in catalog:
                catalog[key]=dict(doi=doi,p=p,filename=label(str(p['year'])+' '+p['author']+' - '+p['topic'])+' '+key,
                                  category=category,tags=[],uses=[],src=None,count=0)
            a=catalog[key]
            if not doi and citation_key(a['p'])!=citation_key(p):
                raise ValueError('Ambiguous paper identifier, check title and version')
            if a['category']!=category:
                print('Keeping primary category',a['category'],'and tagging',category,'for',key)
            for t in [*p.get('tags',[]),*([category] if a['category']!=category else [])]:
                tag=re.sub(r'[^\w\-]+','_',t.strip()).strip('_')
                if tag and tag not in a['tags']: a['tags'].append(tag)
            if p.get('pdf'):
                src=(args.records.parent/p['pdf']).resolve()
                if a['src'] and src!=a['src'] and src.read_bytes()!=a['src'].read_bytes():
                    raise ValueError('Multiple PDF versions for '+(doi or p['title'])+', verify pagination first')
                if src.read_bytes()[:5]!=b'%PDF-': raise ValueError('Invalid PDF signature')
                with fitz.open(src) as doc:
                    if not doc.is_pdf or doc.needs_pass or not len(doc): raise ValueError('Unreadable PDF')
                    a['count']=len(doc)
                a['src']=src
            evidence=p.get('uses') or []
            if first:
                evidence=[dict(item,pages='候选' if not item.get('pages') or item['pages']=='候选'
                               else '候选（拟用：'+str(item['pages'])+'）') for item in evidence] or [dict(pages='候选')]
            for u in evidence:
                if not str(u.get('pages') or '').strip(): raise ValueError('Missing report location')
                n=u.get('pdfpage')
                if n is not None and not re.fullmatch(r'[1-9][0-9]*',str(n)):
                    raise ValueError('PDF page numbers start at 1')
                if (name,u) not in a['uses']: a['uses'].append((name,u))
    if not catalog: ap.error('No records')
    for record in catalog.values():
        for _,use in record['uses']:
            if record['src'] and use.get('pdfpage') is not None and int(use['pdfpage'])>record['count']:
                raise ValueError('Invalid PDF page')
    categories=sorted({a['category'] for a in catalog.values()})
    if len({x.casefold() for x in categories})!=len(categories): raise ValueError('Ambiguous directory names')
    dest.mkdir(parents=True,exist_ok=False)
    for d in categories+['汇报索引']: (dest/d).mkdir()
    topics={}
    groups={}
    pending=[]
    missing_records=[]
    for key,a in catalog.items():
        p=a['p']
        fn=a['filename']
        doi=a['doi']
        url=p.get('url') or ('https://doi.org/'+quote(doi,safe='/') if doi else '')
        if not re.match('https?://',url): raise ValueError('Missing stable URL')
        status='已收录 PDF' if a['src'] else p.get('status','仅链接，待补全文')
        ref=wiki(fn,p['topic'])+'（'+str(p['year'])+'，'+p['author']+'）'
        fields=dict(title=p['title'],year=p['year'],doi=doi,subject=subject,category=a['category'],tags=a['tags'],status=status)
        body=['---']+[k+': '+json.dumps(v,ensure_ascii=False) for k,v in fields.items()]+['---','# '+p['topic'],p['title'],'[论文入口]('+url+')']
        if doi: body.append('[DOI '+doi+'](https://doi.org/'+quote(doi,safe='/')+')')
        if a['src']:
            shutil.copyfile(a['src'],dest/a['category']/(fn+'.pdf'))
            body.append(wiki(fn+'.pdf','打开 PDF')+' · '+str(a['count'])+' 页')
        else:
            body.append(status)
            pending.append('- '+ref+' · [原文]('+url+')')
            locations=list(dict.fromkeys(name.removeprefix('汇报 - ')+' / '+str(u['pages']) for name,u in a['uses']))
            missing_records.append(dict(title=p['title'],author=p['author'],year=p['year'],
                category=a['category'],doi=doi,doi_url='https://doi.org/'+quote(doi,safe='/') if doi else '',
                url=url,status=status,uses=locations,record_id=key))
        body.extend(['## 研究要点',p.get('summary',''),'## 备选证据' if first else '## 在哪些汇报中使用'])
        for name,u in a['uses']:
            loc=u.get('fig','')
            n=u.get('pdfpage')
            if n and a['src']:
                if not 1<=int(n)<=a['count']: raise ValueError('Invalid PDF page')
                loc=wiki(fn+'.pdf#page='+str(n),loc or 'PDF 第 '+str(n)+' 页')
            entry=' · '.join(str(t) for t in [u['pages'],loc,u.get('note')] if t)
            body.append('- '+wiki(name,name.removeprefix('汇报 - '))+' · '+entry)
            guides[name].append('- '+entry+' · '+ref)
        if not a['uses']: body.append('已归档，本次未引用。')
        body.extend(['## 参考文献',p['citation'],'## 我的批注',''])
        (dest/a['category']/(fn+'.md')).write_text('\n'.join(body),encoding='utf8')
        groups.setdefault(a['category'],[]).append('- '+ref)
        for t in a['tags'] or ['待分类']: topics.setdefault(t,[]).append('- '+ref)
    index=['# '+navigation,f'共 {len(catalog)} 篇，已收录 {len(catalog)-len(pending)} 份 PDF，待补全文 {len(pending)} 篇。','## 按汇报查找']
    for task,(name,body) in zip(projects,guides.items()):
        index.append('- '+wiki(name,name.removeprefix('汇报 - ')))
        if not first and task.get('brief'): body.extend(['',task['brief']])
        (dest/'汇报索引'/(name+'.md')).write_text('\n'.join(body)+'\n',encoding='utf8')
    if pending: index+=['## 待补全文']+pending
    index+=['## 按分类目录查找']
    for category,items in groups.items(): index+=['### '+category+'（'+str(len(items))+' 篇）']+items
    index+=['## 按主题标签查找']
    for t,items in topics.items(): index+=['### '+t]+items
    (dest/(navigation+'.md')).write_text('\n'.join(index)+'\n',encoding='utf8')
    files=[p for p in dest.rglob('*') if p.is_file()]
    targets={p.stem if p.suffix=='.md' else p.name for p in files}
    for note in dest.rglob('*.md'):
        for link in re.findall(r'\[\[([^\]|#]+)',note.read_text(encoding='utf8')):
            if link not in targets: raise ValueError('Broken internal link: '+link)
    with ZipFile(zpath,'x',ZIP_DEFLATED) as archive:
        for f in sorted(files): archive.write(f,f.relative_to(dest.parent))
    with ZipFile(zpath) as archive:
        if archive.testzip(): raise ValueError('ZIP integrity failed')
    if missing_records:
        with mpath.open('x',encoding='utf8') as f:
            json.dump(dict(subject=subject,papers=missing_records),f,ensure_ascii=False,indent=2)
            f.write('\n')
    print('papers',len(catalog),'PDFs',len(catalog)-len(pending),'projects',len(projects),'missing',len(missing_records))
if __name__=='__main__': main()
