"""Local PDF text reader. Physical page numbers start at one; visual content stays explicit."""
import io
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from coverage_support import Coverage, MAX_SOURCE

PAINT={b'S',b's',b'f',b'F',b'f*',b'B',b'B*',b'b',b'b*',b'sh'}
BLANK_OPERATORS = set(b'q Q cm BT ET Tf Tc Tw Tz TL Tr Ts Tm Td TD T* rg g RG G k K w J j M d ri i gs m l c v y h re n W W* CS cs SC sc SCN scn BMC BDC EMC MP DP'.split())
SHOW={b'Tj',b'TJ',b"'",b'"'}


def inspect_pdf(data,request):
    from pypdf import PdfReader
    c=Coverage();r=PdfReader(io.BytesIO(data),strict=False)
    if r.is_encrypted:
        c.gap('PDF','encrypted_pdf');return c.result(blocked=True)
    total=len(r.pages);selected=request.get('pages')
    chosen=selected if selected is not None else list(range(1,min(total,500)+1))
    if selected is None and total>500:c.gap('PDF','page_limit_remaining_after_500')
    c.inventory={'physical_pages':total,'selected_pages':chosen,'ocr':'not_run','text_order':'PDF text stream, verify complex layout visually'}
    if not total:c.gap('PDF','no_physical_pages')
    for n in chosen:
        loc=f'page {n}'
        if n>total:c.gap(loc,'page_outside_document');continue
        try:
            page=r.pages[n-1];stream=page.get_contents();ops=stream.operations if stream is not None else []
            output=page.extract_text() or ''; operators={op for _,op in ops}
            objects=page.get('/Resources',{}).get_object().get('/XObject',{}) if page.get('/Resources') else {}
            objects=objects.get_object() if objects else {}
            invoked=[objects.get(str(a[0])) for a,op in ops if op==b'Do' and a]
            types=[obj.get_object().get('/Subtype') for obj in invoked if obj is not None]
            images=b'INLINE IMAGE' in operators or '/Image' in types
            other=bool(operators&PAINT or any(t!='/Image' for t in types) or len(types)<len(invoked) or page.get('/Annots'))
            text=bool(output.strip())
            if text:kind='text_with_unread_visuals' if images or other else 'text'
            elif images:kind='image_only_no_ocr'
            elif other or operators&SHOW or operators - BLANK_OPERATORS:kind='no_extractable_text'
            else:kind='blank_no_painted_content'
            if kind in ('text_with_unread_visuals','image_only_no_ocr','no_extractable_text'):c.gap(loc,kind)
            if '\ufffd' in output:c.gap(loc,'unresolved_text_encoding')
            if not c.add(location=loc,kind='page',physical_page=n,page_state=kind,text=output):break
        except Exception as exc:
            c.gap(loc,'page_read_failed: '+type(exc).__name__)
            c.add(location=loc,kind='page',physical_page=n,page_state='unreadable',text=None)
    return c.result()


if __name__=='__main__':
    try:
        data=sys.stdin.buffer.read(MAX_SOURCE+1)
        if len(data)>MAX_SOURCE:raise ValueError('PDF size limit')
        print(json.dumps(inspect_pdf(data,json.loads(sys.argv[1])),ensure_ascii=True))
    except Exception as exc:
        c=Coverage();c.gap('PDF','pdf_reader_unavailable_or_failed: '+type(exc).__name__)
        print(json.dumps(c.result(blocked=True)))
