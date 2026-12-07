"""Read ordinary OOXML flow and scoped worksheet data without opening linked files."""
import io
import posixpath
from urllib.parse import unquote
from xml.etree import ElementTree as ET
import zipfile

from coverage_support import Coverage

W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
S='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
P='http://schemas.openxmlformats.org/package/2006/relationships'
def wt(name):return '{'+W+'}'+name
def st(name):return '{'+S+'}'+name


class Package:
    def __init__(self, archive):
        self.archive=archive
        items=archive.infolist()
        if len(items)>4096 or sum(x.file_size for x in items)>128*1024*1024:
            raise ValueError('OOXML expansion exceeds reader limit')
        self.names=set(archive.namelist())
        if len(self.names)!=len(items):
            raise ValueError('ambiguous OOXML members')

    def xml(self,name):
        if self.archive.getinfo(name).file_size>20*1024*1024:
            raise ValueError('OOXML part exceeds reader limit')
        data=self.archive.read(name)
        declarations = data.replace(b'\0', b'').upper()
        if b'<!DOCTYPE' in declarations or b'<!ENTITY' in declarations:
            raise ValueError('unsupported XML declarations')
        return ET.fromstring(data)

    def relations(self,owner):
        parent, filename=posixpath.split(owner)
        rel=posixpath.join(parent,'_rels',filename+'.rels')
        if rel not in self.names:return {}
        result={}
        for item in self.xml(rel).findall('{'+P+'}Relationship'):
            target=unquote(item.get('Target',''))
            if item.get('TargetMode')=='External':
                result[item.get('Id')]=(None,item.get('Type',''))
            else:
                path=posixpath.normpath(posixpath.join(parent,target)) if not target.startswith('/') else target.lstrip('/')
                result[item.get('Id')]=(path,item.get('Type',''))
        return result

    def main(self):
        originals=[p for p,t in self.relations('').values() if t.endswith('/officeDocument') and p]
        if len(originals)!=1:raise ValueError('missing or ambiguous main document')
        return originals[0]


def paragraph_text(p):
    parts=[]
    skipped={wt(n) for n in ('drawing','pict','object','txbxContent','del','moveFrom')}
    def visit(node):
        if node.tag in skipped:
            return
        if node.tag==wt('t'):
            parts.append(node.text or '')
        elif node.tag in {wt('br'),wt('cr'),wt('tab')}:
            parts.append('\t' if node.tag==wt('tab') else '\n')
        else:
            for child in node:visit(child)
    visit(p)
    return ''.join(parts)


def visual_gaps(node, location, coverage):
    found={element.tag for element in node.iter()}
    checks=[(('drawing','pict','object'),'image_or_object_not_extracted'),
            (('txbxContent',),'textbox_not_extracted'),
            (('ins','del','moveFrom','moveTo'),'tracked_changes_require_review'),
            (('commentReference','footnoteReference','endnoteReference'),'linked_note_not_extracted'),
            (('fldChar','fldSimple','instrText'),'field_semantics_not_verified'),
            (('sym','altChunk','oMath','oMathPara'),'special_content_not_extracted')]
    for names,reason in checks:
        if any(wt(n) in found for n in names) or any(t.rsplit('}',1)[-1] in names for t in found):
            coverage.gap(location,reason)


def word(pkg,request):
    c=Coverage();main=pkg.main();root=pkg.xml(main);body=root.find(wt('body'))
    if body is None:raise ValueError('missing Word document body')
    selected=request.get('table');para=table=0;section=None;found=False
    for item in body:
        if item.tag==wt('p'):
            para+=1;style=item.find('./'+wt('pPr')+'/'+wt('pStyle'))
            label=style.get(wt('val'),'') if style is not None else ''
            value=paragraph_text(item)
            if label.lower().startswith(('heading','title','标题')):section=value
            if selected is None:
                loc=f'P{para}';visual_gaps(item,loc,c)
                if value:c.add(location=loc,kind='paragraph',style=label,section=section,text=value)
        elif item.tag==wt('tbl'):
            table+=1
            if selected is not None and table!=selected:continue
            found=True;loc=f'T{table}'
            visual_gaps(item,loc,c)
            if any(x.tag in {wt('gridSpan'),wt('vMerge'),wt('hMerge')} for x in item.iter()) or item.findall('.//'+wt('tbl')):
                c.gap(loc,'merged_or_nested_table_alignment_unverified')
            headers=[]
            if any(x.tag not in {wt(n) for n in ('tblPr','tblGrid','tr')} for x in item):c.gap(loc,'unsupported_table_structure')
            for i,tr in enumerate(item.findall(wt('tr')),1):
                row=[]
                for tc in tr.findall(wt('tc')):
                    if any(x.tag not in {wt('p'),wt('tcPr')} for x in tc):c.gap(f'{loc}/R{i}','unsupported_cell_content')
                    row.append('\n'.join(paragraph_text(p) for p in tc.findall(wt('p'))))
                if i==1:headers=row
                if i>1 and len(row)!=len(headers):c.gap(f'{loc}/R{i}','uneven_columns')
                c.add(location=f'{loc}/R{i}',kind='table_row',table=table,row=i,
                      section=section,first_row=headers,cells=row)
        elif selected is None and item.tag!=wt('sectPr'):
            c.gap('document', 'unsupported_body_block_'+item.tag.rsplit('}',1)[-1])
    if selected is not None and not found:c.gap(f'T{selected}','selected_table_not_found')
    if selected is None:
        for path,kind in pkg.relations(main).values():
            if kind.rsplit('/',1)[-1] in ('header','footer','footnotes','endnotes','comments','aFChunk'):
                c.gap(path or 'document','ancillary_part_not_extracted')
    c.inventory={'main_part':main,'top_level_paragraphs':para,'top_level_tables':table,
                 'selected_table':selected,'table_header_convention':'first physical row retained; verify whether it is a header'}
    return c.result()


def inspect_office(data, extension, request):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        package=Package(z)
        if extension=='.docx':return word(package,request)
        from sheet_coverage import spreadsheet
        return spreadsheet(package,request)
