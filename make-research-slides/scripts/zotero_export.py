"""Offline RIS and XLSX handoff for reviewed papers. Never opens a live library."""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import quote, urlsplit
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

def clean(value):
    return ' '.join(str(value or '').split())

def prepare(papers):
    ids, dois, rows, ris = set(), set(), [], []
    for raw in papers:
        p = {k: clean(v) for k, v in raw.items()}
        authors = raw.get('authors', [])
        if not isinstance(authors, list):
            raise ValueError('authors must be a list')
        authors = [clean(a) for a in authors if clean(a)]
        ident = p['id']
        if not ident or ident in ids or not all(p.get(k) for k in ('title','category','status')):
            raise ValueError('Check ID, title, category and status: '+ident)
        ids.add(ident)
        doi = re.sub(r'^(?:doi\s*:\s*)?(?:https?://(?:dx\.)?doi\.org/)?', '', p.get('doi',''), flags=re.I).strip()
        if doi:
            if not re.fullmatch(r'10\.\d{4,9}/\S+',doi) or doi.casefold() in dois:
                raise ValueError('Invalid or repeated DOI, review before export: '+doi)
            dois.add(doi.casefold())
        url = p.get('url') or ('https://doi.org/'+quote(doi, safe='/') if doi else '')
        state = p['record']
        if state not in ('existing','new','unknown','review') or p['fulltext'] not in ('verified','missing','unavailable'):
            raise ValueError('Check record/fulltext: '+ident)
        if url or state != 'review':
            link = urlsplit(url)
            if link.scheme not in ('https','http') or not link.hostname or link.username or ' ' in url:
                raise ValueError('Provide a verified article URL or DOI: '+ident)
        label = dict(existing='已有条目',new='待导入',unknown='导入前查重',review='待核查')[state]
        full = dict(verified='已核验全文',missing='待补全文',unavailable='需提供已有原件')[p['fulltext']]
        row = [ident,p['title'],' / '.join(authors),p.get('year',''),p['category'],doi,url,full,
               p['status'],p.get('uses',''),label,p.get('item_key',''),p.get('attachment',''),'']
        rows.append((p['fulltext'],row))
        if state in ('existing','review'):
            continue
        kind = p.get('ris','JOUR')
        if kind not in ('JOUR','CONF','BOOK','CHAP','THES','RPRT','GEN'):
            raise ValueError('Unknown RIS type: '+kind)
        fields = [('TY',kind),('TI',p['title'])]+[('AU',a) for a in authors]
        fields += [(t,p.get(k)) for t,k in [('PY','year'),('JO','journal'),('VL','volume'),
                   ('IS','issue'),('SP','start'),('EP','end'),('PB','publisher')]]
        fields += [('DO',doi),('UR',url),('KW',p['category'])]
        ris.extend(f'{tag}  - {value}' for tag,value in fields if value)
        ris.extend(['ER  -',''])
    return rows,ris

def workbook(path,rows):
    wb = Workbook()
    ws = wb.active
    ws.title = '文献'
    ws.freeze_panes = 'C2'
    widths = [10,52,27,10,24,32,30,20,30,30,18,15,28,16]
    for i,width in enumerate(widths,1):
        ws.column_dimensions[get_column_letter(i)].width = width
    headers = '编号 题名 作者 年份 分类 DOI 原文入口 全文状态 原因或进度 引用页与用途 条目状态 条目键 附件文件名 补充状态'.split()
    for i,row in enumerate([headers]+rows,1):
        for j,value in enumerate(row,1):
            cell = ws.cell(i,j)
            cell.value = value
            cell.data_type = 's'
            if j == 7 and i > 1 and value:
                cell.hyperlink = value
                cell.value = '打开原文入口'
                cell.style = 'Hyperlink'
            if i == 1:
                cell.font = Font(bold=True,color='FFFFFF')
                cell.fill = PatternFill('solid',fgColor='14375C')
            cell.alignment = Alignment(wrap_text=True,vertical='center')
    ws.auto_filter.ref = ws.dimensions
    wb.save(path)
    check = load_workbook(path)
    assert check.active.max_row == len(rows)+1
    for i,row in enumerate(rows,2):
        if row[6]:
            assert check.active.cell(i,7).hyperlink.target == row[6]
    check.close()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('records',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    data = json.loads(args.records.read_text(encoding='utf-8'))
    subject = clean(data['subject'])
    if not subject or subject in ('.','..') or re.search(r'[\\/:*?"<>|]',subject):
        raise ValueError('Use a single topic name')
    rows, ris = prepare(data['papers'])
    if not rows:
        raise ValueError('No papers')
    args.out.mkdir(parents=True,exist_ok=False)
    workbook(args.out/(subject+'_文献索引.xlsx'),[row for _,row in rows])
    missing = [row for state,row in rows if state != 'verified']
    if missing:
        workbook(args.out/(subject+'_待补全文.xlsx'),missing)
    if ris:
        (args.out/(subject+'_候选导入.ris')).write_text('\n'.join(ris),encoding='utf-8')

if __name__ == '__main__':
    main()
