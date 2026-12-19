"""Validate a native single-sheet PDF against sheet.py metadata and optionally a second plot."""
import argparse,hashlib,json,sys
from pathlib import Path
import fitz

def layout_checks(page,drawings):
    """Screen axis-aligned printed labels against vector strokes, independent of DXF handles."""
    k=25.4/72
    def segments():
        for drawing in drawings:
            for seg in drawing['items']:
                typ=seg[0]
                if typ=='l':pts=seg[1:]
                elif typ=='qu':
                    q=seg[1];pts=(q.ul,q.ur,q.lr,q.ll,q.ul)
                elif typ=='re':
                    r=seg[1];pts=(r.tl,r.tr,r.br,r.bl,r.tl)
                elif typ=='c':
                    a,b,c,d=seg[1:]
                    pts=[a*((1-t)**3)+b*(3*t*(1-t)**2)+c*(3*t*t*(1-t))+d*(t**3) for t in (i/12 for i in range(13))]
                else:continue
                for a,b in zip(pts,pts[1:]):
                    yield min(a.x,b.x),min(a.y,b.y),max(a.x,b.x),max(a.y,b.y),a,b
    def crosses(a,b,box):
        low=0.;high=1.
        for p,q,l,u in [(a.x,b.x,box[0],box[2]),(a.y,b.y,box[1],box[3])]:
            if abs(q-p)<1.e-7:
                if p<=l or p>=u:return False
            else:
                f,g=(l-p)/(q-p),(u-p)/(q-p)
                low=max(low,min(f,g));high=min(high,max(f,g))
                if low>=high:return False
        return high>low
    strokes=list(segments());hits=[];labels=[];manual=[]
    matrix=page.rotation_matrix
    for block in page.get_text('dict',flags=0)['blocks']:
        for line in block.get('lines',[]):
            dx,dy=line['dir']
            for span in line['spans']:
                s=span['text'].strip()
                if not s:continue
                r=fitz.Rect(span['bbox']);p=(r*matrix)
                info={'text':s,'center_mm':[round((p.x0+p.x1)*k/2,2),round((page.rect.height-(p.y0+p.y1)/2)*k,2)]}
                if min(abs(dx),abs(dy))>.001:
                    manual.append(info);continue
                # Ignore typeface whitespace, including ascender/descender allowances.
                xpad=r.width*(.17 if abs(dy)>.99 else .04)
                ypad=r.height*(.17 if abs(dx)>.99 else .04)
                box=(r.x0+xpad,r.y0+ypad,r.x1-xpad,r.y1-ypad)
                labels.append((box,info))
                for x,y,u,v,a,b in strokes:
                    if x<box[2] and y<box[3] and u>box[0] and v>box[1] and crosses(a,b,box):
                        hits.append(info);break
    pairs=[]
    for i,(a,x) in enumerate(labels):
        for b,y in labels[:i]:
            if min(a[2],b[2])>max(a[0],b[0]) and min(a[3],b[3])>max(a[1],b[1]):pairs.append((x,y))
    return dict(checked=len(labels),stroke_conflicts=hits,text_conflicts=pairs,rotated_for_review=manual)

def inspect(path,meta):
    errors=[]
    with fitz.open(path) as pdf:
        if pdf.page_count!=1:raise ValueError('Expected one PDF page')
        p=pdf[0];k=25.4/72
        width,height=meta['mm']
        margin=10 if meta['paper'] in ('A0','A1') else 5
        size=[round(v*k,3) for v in (p.rect.width,p.rect.height)]
        if any(abs(v-w)>.45 for v,w in zip(size,meta['mm'])):errors.append('media size')
        drawings=p.get_drawings()
        rects=[tuple(round(v*k,3) for v in obj['rect']*p.rotation_matrix) for obj in drawings]
        layout={}
        if meta.get('profile')=='review':
            layout=layout_checks(p,drawings)
            if layout['stroke_conflicts'] or layout['text_conflicts']:errors.append('printed labels need review')
        if not rects:raise ValueError('No vector content')
        bounds=[min(t[i] for t in rects) if i<2 else max(t[i] for t in rects) for i in range(4)]
        frame=max(rects,key=lambda t:(t[2]-t[0])*(t[3]-t[1]))
        expected=(25,margin,width-margin,height-margin)
        for key,box in [('drawing bounds',bounds),('border',frame)]:
            if any(abs(v-w)>.45 for v,w in zip(box,expected)):errors.append(key)
        lines=[s.strip() for s in p.get_text().splitlines()]
        if meta['id'] not in lines:errors.append('drawing number')
        if any('\ufffd' in s for s in lines):errors.append('unmapped glyphs')
        if any(s.strip() not in lines for s in meta['notes']):errors.append('missing or wrapped notes')
        if p.get_images():errors.append('unexpected images')
        if max(size)>1250:raise ValueError('Oversized PDF')
        pix=p.get_pixmap(dpi=96,colorspace=fitz.csGRAY,alpha=False,annots=False)
        return dict(pdf=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                    rendered_96dpi=hashlib.sha256(pix.samples_mv).hexdigest(),size_mm=size,
                    frame_mm=frame,width_mm=round(frame[2]-frame[0],3),height_mm=round(frame[3]-frame[1],3),
                    objects=len(rects),layout=layout,lines=lines,failures=errors)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('pdf',type=Path);ap.add_argument('report',type=Path)
    ap.add_argument('--sheet',type=Path,required=True);ap.add_argument('--repeat',type=Path)
    a=ap.parse_args()
    meta=json.loads(a.sheet.read_text(encoding='utf-8-sig'))
    result=inspect(a.pdf,meta)
    if a.repeat:
        other=inspect(a.repeat,meta)
        result['repeat']=other
        if other['failures']:result['failures'].append('repeat page check')
        equal=other['rendered_96dpi']==result['rendered_96dpi']
        result['same_pixels']=equal
        if not equal:result['failures'].append('repeat rendering changed')
    with a.report.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print('frame mm',result['frame_mm'],'same pixels',result.get('same_pixels'),'failures',result['failures'])
    if result['failures']:sys.exit(2)

if __name__=='__main__':main()
