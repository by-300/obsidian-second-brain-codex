"""SpreadsheetML cell evidence. Store formula caches exactly as found in the package."""
import re
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile
from coverage_support import Coverage, column_name, coordinate, rectangle
from office_coverage import R, st


def rich_text(node):
    if node is None:return ''
    direct=node.find(st('t'))
    if direct is not None:return direct.text or ''
    return ''.join(t.text or '' for run in node.findall(st('r')) for t in run.findall(st('t')))


def literal(kind,raw,shared):
    if raw is None:return None
    if kind=='s':
        index=int(raw)
        if not 0<=index<len(shared):raise ValueError('invalid shared string index')
        return shared[index]
    if kind=='b':
        if raw not in ('0','1'):raise ValueError('invalid boolean')
        return raw=='1'
    # Numeric text is also returned in stored_xml_value. Never round a large identifier.
    if kind=='n' and re.fullmatch(r'-?(?:0|[1-9][0-9]{0,14})',raw):return int(raw)
    return raw


def cell_value(cell,shared):
    if cell is None:return {'state':'blank','value':None}
    f=cell.find(st('f'));v=cell.find(st('v'));raw=v.text if v is not None else None
    kind=cell.get('t','n')
    if f is not None:
        formula=('='+f.text) if f.text else None
        if kind=='str' and v is not None and raw is None:raw=''
        return {'state':'formula','formula':formula,'formula_type':f.get('t','normal'),
                'cache_state':'absent' if raw is None else 'saved_error' if kind=='e' else 'saved',
                'value':literal(kind,raw,shared),'stored_xml_value':raw,'storage_type':kind}
    if kind=='inlineStr':
        return {'state':'text','value':rich_text(cell.find(st('is'))),'storage_type':kind}
    if raw is None:return {'state':'blank','value':None}
    return {'state':{'n':'number','b':'boolean','d':'date','e':'error'}.get(kind,'text'),
            'value':literal(kind,raw,shared),'stored_xml_value':raw,'storage_type':kind}


def dependencies(formula, sheets):
    if not formula:return [],False
    pattern=r"(?:'((?:[^']|'')+)'|([\w.]+))!"
    named=list(dict.fromkeys((a or b).replace("''","'") for a,b in re.findall(pattern,formula)))
    external=any('[' in n and ']' in n for n in named) or bool(re.search(r'\[[^\]]+\][^!\s]*!',formula))
    return [{'sheet':n,'visibility':sheets.get(n,'outside_or_unknown')} for n in named],external


def cell_references(formula):
    if not formula:
        return []
    expression = re.sub(r'"(?:[^"]|"")*"', ' ', formula)
    token = r"(?<![\w.])(?:(?:'(?:[^']|'')+'|[\w.]+)!)?\$?[A-Z]{1,3}\$?[1-9]\d{0,6}(?::\$?[A-Z]{1,3}\$?[1-9]\d{0,6})?(?![\w.(])"
    return list(dict.fromkeys(re.findall(token, expression, re.I)))


def read_sheet(pkg,part,name,visibility,sheets,request,shared,formats,c):
    root=pkg.xml(part);sheet_data=root.find(st('sheetData'))
    if sheet_data is None:raise ValueError('worksheet has no sheetData')
    rect=rectangle(request['range']) if 'range' in request else None
    def selected(col,row):
        return not rect or (rect[0][0]<=col<=rect[1][0] and rect[0][1]<=row<=rect[1][1])
    grid={};first_labels={};occupied=set()
    for row in sheet_data.findall(st('row')):
        for element in row.findall(st('c')):
            address=element.get('r','')
            if not address:
                c.gap(name,'cell_without_explicit_address');continue
            col,n=coordinate(address)
            if selected(col,n):
                if address in occupied:c.gap(f'{name}!{address}','duplicate_cell_address')
                occupied.add(address);grid[address]=element
            if col not in first_labels and (not rect or (rect[0][0]<=col<=rect[1][0] and n<=rect[1][1])):
                val=cell_value(element,shared)
                if val['state'] in ('text','number','boolean','formula','date','error'):
                    first_labels[col]={'address':address,'text':val.get('value')} if val['state']=='text' else None
    if rect:
        addresses=(column_name(col)+str(row) for row in range(rect[0][1],rect[1][1]+1)
                   for col in range(rect[0][0],rect[1][0]+1))
    else:addresses=grid.keys()
    for address in addresses:
        element=grid.get(address);col,_=coordinate(address);loc=f'{name}!{address}'
        value=cell_value(element,shared)
        if value['state']=='formula':
            deps,external=dependencies(value['formula'],sheets);value['sheet_references']=deps
            value['cell_references']=cell_references(value['formula'])
            if value['cache_state']=='absent':c.gap(loc,'formula_has_no_saved_result')
            if value['cache_state']=='saved_error':c.gap(loc,'saved_formula_error')
            if not value['formula'] or value['formula_type']!='normal':c.gap(loc,'special_or_shared_formula_not_expanded')
            if external:c.gap(loc,'external_workbook_not_verified')
            if any(d['sheet']!=name and d['sheet'] in sheets for d in deps) and request['goal']=='extract':
                c.gap(loc,'referenced_sheet_outside_selection')
        style=element.get('s') if element is not None else None
        fmt=formats.get(style) if style else None
        if not c.add(location=loc,kind='cell',sheet=name,visibility=visibility,address=address,
                     first_column_label=first_labels.get(col),number_format=fmt,**value):break
    for item in root.findall('./'+st('mergeCells')+'/'+st('mergeCell')):
        bounds=item.get('ref','')
        if not rect:
            c.gap(f'{name}!{bounds}','merged_cell_alignment_not_resolved')
        else:
            parts=bounds.split(':');a,b=coordinate(parts[0]),coordinate(parts[-1])
            if a[0]<=rect[1][0] and a[1]<=rect[1][1] and b[0]>=rect[0][0] and b[1]>=rect[0][1]:
                c.gap(f'{name}!{bounds}','merged_cell_alignment_not_resolved')
    extras=('drawing','legacyDrawing','oleObjects','picture','controls','pivotTableParts','tableParts')
    for tag in extras:
        if root.find(st(tag)) is not None:c.gap(name,tag+'_content_not_extracted')


def spreadsheet(pkg,request):
    c=Coverage();main=pkg.main();book=pkg.xml(main);relations=pkg.relations(main)
    tabs=book.find(st('sheets'))
    if tabs is None:raise ValueError('workbook has no sheets collection')
    shared=[];formats={}
    for path,kind in relations.values():
        if path and kind.endswith('/sharedStrings'):
            shared=[rich_text(s) for s in pkg.xml(path).findall(st('si'))]
        if path and kind.endswith('/styles'):
            style=pkg.xml(path);custom={x.get('numFmtId'):x.get('formatCode') for x in style.findall('./'+st('numFmts')+'/'+st('numFmt'))}
            xfs=style.find(st('cellXfs'))
            if xfs is not None:formats={str(i):{'id':v.get('numFmtId','0'),'custom_code':custom.get(v.get('numFmtId'))} for i,v in enumerate(xfs)}
    sheets={t.get('name'):t.get('state','visible') for t in tabs}
    selected=request.get('sheet'); inventory=[]
    for tab in tabs:
        name=tab.get('name');vis=sheets[name];part,kind=relations.get(tab.get('{'+R+'}id'),(None,''))
        chosen=selected is None or selected==name
        row={'sheet':name,'visibility':vis,'selection':'selected' if chosen else 'outside_selection'}
        inventory.append(row)
        if not chosen:continue
        if not part or not kind.endswith('/worksheet'):
            c.gap(name,'unsupported_or_missing_sheet_part');continue
        try:read_sheet(pkg,part,name,vis,sheets,request,shared,formats,c)
        except (KeyError,ValueError,IndexError,ParseError,BadZipFile) as exc:c.gap(name,'worksheet_unreadable: '+str(exc)[:120])
    if selected is not None and selected not in sheets:c.gap(selected,'selected_sheet_not_found')
    if book.find(st('externalReferences')) is not None:c.gap('workbook','declared_external_links_not_verified')
    if selected is None and book.find(st('definedNames')) is not None and list(book.find(st('definedNames'))):
        c.gap('workbook','defined_names_not_expanded')
    c.inventory={'sheets':inventory,'range':request.get('range'),'implicit_blank_policy':'selected rectangles enumerate absent cells; full sheets list stored cells',
                 'calculation':'saved XML values only; formulas not evaluated','header_policy':'first populated text cell in a column is a labelled reference, not an inferred unit'}
    return c.result()
