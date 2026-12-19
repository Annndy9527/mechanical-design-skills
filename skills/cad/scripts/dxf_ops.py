"""Inspect model-space DXF and check native round trips. Edit only scoped model-space handles."""
import argparse, hashlib, json, math, sys
from pathlib import Path
from collections import Counter
import ezdxf
from ezdxf import bbox
from ezdxf.units import unit_name

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def text(e):return e.text if e.dxftype()=='MTEXT' else e.dxf.text

def dim(e):
    typ=e.dxf.dimtype&15
    raw=e.get_measurement()
    value=raw if isinstance(raw,(int,float)) else None
    multiple=e.override().get('dimlfac',1.)
    literal=(e.dxf.get('text','') or '')
    return dict(handle=e.dxf.handle,type=typ,layer=e.dxf.layer,style=e.dxf.dimstyle,
                raw=value,factor=multiple,mm=round(value*multiple,6) if typ in (0,1,3,4) and value is not None and multiple>0 else None,
                override=literal,manual=bool(literal and '<>' not in literal))

def drawing_signature(m):
    """Stable descriptors for common 2D geometry, independent of renumbered handles."""
    def n(v):return round(float(v),5)+0.
    def xyz(p):return tuple(map(n,p))
    def entry(e):
        a=e.dxf;t=e.dxftype()
        if t=='LINE':return xyz(a.start),xyz(a.end)
        if t=='CIRCLE':return xyz(a.center),n(a.radius)
        if t=='ARC':return xyz(a.center),n(a.radius),n(a.start_angle%360)%360,n(a.end_angle%360)%360
        if t=='LWPOLYLINE':return e.closed,tuple(map(xyz,e.get_points('xyseb')))
        if t=='SPLINE':return a.degree,tuple(map(xyz,e.control_points)),tuple(map(n,e.knots)),tuple(map(n,e.weights))
        if t=='ELLIPSE':return xyz(a.center),xyz(a.major_axis),n(a.ratio)
        if t=='TEXT':
            align,one,two=e.get_placement()
            return str(align),xyz(one),xyz(two) if two is not None else None,n(a.height),n(a.rotation)
        if t=='MTEXT':return xyz(a.insert),n(a.char_height),n(a.width)
        if t=='INSERT':return a.name,xyz(a.insert),n(a.rotation)
        if t=='MULTILEADER':
            c=e.context
            text=(c.mtext.default_content,xyz(c.mtext.insert),n(c.char_height)) if c.mtext else None
            return text,tuple(tuple(xyz(v) for v in line.vertices) for r in c.leaders for line in r.lines)
        if t=='HATCH':
            return a.hatch_style,a.pattern_name,tuple((b.path_type_flags,tuple(map(xyz,b.vertices)) if hasattr(b,'vertices') else len(b.edges)) for b in e.paths)
        return None
    groups={}
    for e in m:
        key=e.dxftype()
        groups.setdefault(key,[]).append(repr((e.dxf.layer,entry(e))))
    return {k:hashlib.sha256(repr(sorted(v)).encode('utf8')).hexdigest() for k,v in groups.items()}

def signature(doc):
    m=doc.modelspace();dims=[dim(e) for e in m.query('DIMENSION')]
    texts=[dict(handle=e.dxf.handle,layer=e.dxf.layer,kind=e.dxftype(),value=text(e)) for e in m.query('TEXT MTEXT')]
    notes=[]
    if doc.units!=4:notes.append('INSUNITS not mm. Resolve against a known dimension before using mm values.')
    if any(d['manual'] for d in dims):notes.append('Literal dimension overrides present')
    if any(e.dxftype() in ('ACAD_PROXY_ENTITY','ACAD_TABLE','IMAGE','OLE2FRAME') for e in m):notes.append('Check proprietary or linked objects natively')
    if any(b.block.is_xref for b in doc.blocks):notes.append('External references require the reference set')
    stats=Counter(e.dxftype() for e in m)
    layout=m.dxf_layout
    report=dict(units=doc.units,unit_name=unit_name(doc.units),model_types=dict(stats),geometry=drawing_signature(m),layouts=doc.layout_names(),
        version=doc.dxfversion,dimassoc_default=doc.header.get('$DIMASSOC'),dimensions=dims,texts=texts,
        layers={l.dxf.name:dict(weight=l.dxf.lineweight,linetype=l.dxf.linetype) for l in doc.layers},
        warnings=notes,paper=layout.dxf.get('paper_size'),window=[layout.dxf.get('plot_window_'+n) for n in ('x1','y1','x2','y2')])
    return report

def compare(d,control):
    """Compare observable invariants, not handles, which a translator can renumber."""
    diff=[]
    if d['units']!=control['units']:diff.append('units')
    if d['model_types']!=control['model_types']:diff.append('model entity counts')
    for k,g in control['geometry'].items():
        if d['geometry'].get(k)!=g:diff.append(k+' geometry or assigned layer')
    def keys(r):
        return Counter((a['type'],round(a['raw'],5) if a['raw'] is not None else None,round(a['factor'],8),
                        a['override'] if a['override'] not in ('','<>') else '') for a in r['dimensions'])
    if keys(d)!=keys(control):diff.append('dimension geometry, factors or overrides')
    if Counter(t['value'] for t in d['texts'])!=Counter(t['value'] for t in control['texts']):diff.append('text values or formatting')
    for name,props in control['layers'].items():
        if name not in ('0','Defpoints') and d['layers'].get(name)!=props:diff.append('layer '+name)
    return diff

def apply(doc,plan,source_sha256):
    if not source_sha256 or plan.get('sha256')!=source_sha256:raise ValueError('Stale edit plan')
    m=doc.modelspace()
    if not plan.get('edits'):raise ValueError('No edits')
    for op in plan['edits']:
        ent=doc.entitydb.get(op['handle'])
        if ent is None or ent.dxf.owner!=m.layout_key or ent.dxftype()!=op['kind']:raise ValueError('Missing target or wrong scope')
        layer=doc.layers.get(ent.dxf.layer)
        if layer.is_locked() or layer.is_frozen() or layer.is_off():raise ValueError('Locked or hidden layer')
        action=op['op']
        if action=='replace':
            if ent.dxftype() not in ('TEXT','MTEXT'):raise ValueError('Use a real dimension for a design value')
            old,new=op['from'],op['to']
            if not old or not new or any(x in new for x in ('\\','{','}','%','\n','\r','\x00')):raise ValueError('Plain text required')
            raw=text(ent)
            if raw.count(old)!=1 or '%<' in raw or old not in ent.plain_text():raise ValueError('Expected a unique visible substring, no fields')
            if ent.dxftype()=='TEXT':ent.dxf.text=raw.replace(old,new)
            else:ent.text=raw.replace(old,new)
        elif action=='layer':
            if op['from']!=ent.dxf.layer:raise ValueError('Unexpected layer')
            target=doc.layers.get(op['to'])
            if target.is_locked() or target.is_off() or target.is_frozen():raise ValueError('Invalid layer')
            ent.dxf.layer=op['to']
        elif action=='move_note':
            if ent.dxftype() not in ('TEXT','MTEXT'):raise ValueError('Only free notes')
            dx,dy=op['delta']
            if not all(math.isfinite(x) for x in (dx,dy)):raise ValueError('Invalid translation')
            ent.translate(dx,dy,0)
        else:raise ValueError('Unsupported edit')

def leader_crossings(entities):
    """Return pairs of item numbers whose straight leader lines cross."""
    from shapely.geometry import LineString
    paths=[]
    for e in entities:
        c=e.context
        if not c.mtext:continue
        for leader in c.leaders:
            for line in leader.lines:
                if line.vertices:
                    points=[*line.vertices,leader.last_leader_point]
                    paths.append((c.mtext.default_content,LineString([(p.x,p.y) for p in points])))
    return [(u,v) for i,(u,left) in enumerate(paths) for v,right in paths[:i] if left.intersects(right)]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('drawing',type=Path)
    p.add_argument('report',type=Path)
    p.add_argument('--against',type=Path,help='reference DXF')
    p.add_argument('--sheet',type=Path,help='sheet.py JSON')
    p.add_argument('--changes',type=Path);p.add_argument('--save',type=Path)
    a=p.parse_args()
    if a.report.exists() or a.drawing.suffix.lower()!='.dxf':p.error('New report and existing DXF required')
    if bool(a.changes)!=bool(a.save) or (a.save and (a.save.exists() or a.save.suffix.lower()!='.dxf' or a.report.resolve()==a.save.resolve())):
        p.error('Pass --changes and a fresh --save .dxf together')
    doc=ezdxf.readfile(a.drawing);info=signature(doc);errors=[]
    info['sha256']=sha(a.drawing)
    if a.against:errors.extend(compare(info,signature(ezdxf.readfile(a.against))))
    if a.sheet:
        facts=json.loads(a.sheet.read_text(encoding='utf-8-sig'))
        if a.against and sha(a.against)!=facts['sha256']:errors.append('unrelated source DXF')
        for ref in facts['sources']:
            f=Path(ref['path'])
            if not f.is_file() or sha(f)!=ref['sha256']:errors.append('source changed or unavailable: '+str(f))
        intended=Counter(round(t['mm'],4) for t in facts['dimensions'])
        got=Counter(round(t['mm'],4) for t in info['dimensions'] if t['mm'] is not None)
        if intended!=got or any(t['manual'] for t in info['dimensions']):errors.append('dimension check')
        if info['units']!=4:errors.append('unit check')
        w,h=facts['mm'];edges=doc.modelspace().query('*[layer=="FRAME"]')
        r=bbox.extents(edges)
        if not r.has_data or abs(r.extmin.x-25)>.01 or abs(r.extmax.x+r.extmin.y-w)>.01 or abs(r.extmax.y+r.extmin.y-h)>.01:errors.append('frame')
        if any(len(e.paths)>1 and e.dxf.hatch_style!=0 for e in doc.modelspace().query('HATCH[layer=="HATCH"]')):
            errors.append('review nested hatch islands')
        if facts.get('profile')=='review':
            used=set(e.dxf.layer for e in doc.modelspace())
            info['noneditable_layers']=[l.dxf.name for l in doc.layers if l.dxf.name in used and (l.is_locked() or l.is_off() or l.is_frozen())]
            if info['noneditable_layers']:errors.append('hidden or locked layers in review copy')
            if any(b.block.is_xref for b in doc.blocks) or any(t in info['model_types'] for t in ('IMAGE','PDFUNDERLAY','ACAD_PROXY_ENTITY','OLE2FRAME')):
                errors.append('review external or proxy entities')
            marks=Counter(a['name'] for a in facts.get('marks',[]))
            viewnames={v['name'] for v in facts['views'] if 'level' in v}
            if any(q!=1 or (k+'-'+k) not in viewnames for k,q in marks.items()):errors.append('missing or repeated section reference')
        if facts.get('items'):
            expected={v[0]:v[4] for v in facts['items']}
            if set(expected)!=set(v['item'] for v in facts.get('leaders',[])):errors.append('missing item leader')
            if facts.get('native_items'):
                native=doc.modelspace().query('MULTILEADER[layer=="ITEM"]')
                actual=Counter((e.context.mtext.default_content,tuple(round(x,4) for x in list(l.vertices[0])[:2]))
                    for e in native if e.context.mtext for k in e.context.leaders for l in k.lines if l.vertices)
                planned=Counter((str(l['item']),tuple(round(x,4) for x in l['anchor'])) for l in facts['leaders'])
                if actual!=planned or len(native)!=len(expected):errors.append('native item numbers or anchors')
                info['leader_crossings']=leader_crossings(native)
                if info['leader_crossings']:errors.append('intersecting item leaders')
                for entry in facts['leaders']:
                    if entry.get('path',entry['front']) not in expected.get(entry['item'],[]):errors.append('leader not assigned to this row')
                paths=[p for row in facts['items'] for p in row[4]]
                if len(set(paths))!=len(paths) or Counter(paths)!=Counter(facts['all_paths']) or any(row[2]!=len(row[4]) for row in facts['items']):
                    errors.append('instance coverage or count')
                def cell(v,x,y):return (str(v),round(x,3),round(y,3))
                target=Counter(cell(v,x,y) for v,x,y,w,h in facts['part_cells'])
                found=Counter(cell(e.dxf.text,*tuple(e.get_placement()[1])[:2]) for e in doc.modelspace().query('TEXT[layer=="PARTS"]'))
                if target!=found:errors.append('parts list content or position')
            elif {int(e.dxf.text) for e in doc.modelspace().query('TEXT[layer=="ITEM"]') if e.dxf.text.isdecimal()}!=set(expected):errors.append('displayed item numbers')
    if a.changes:
        plan=json.loads(a.changes.read_text(encoding='utf-8-sig'))
        apply(doc,plan,info['sha256'])
    audit=doc.audit()
    info.update(audit_errors=len(audit.errors),audit_fixes=len(audit.fixes))
    if audit.errors:errors.append('DXF audit errors')
    if audit.fixes:info['warnings'].append('Reader repaired objects in memory. Review before reuse.')
    if a.changes and not errors:
        if audit.fixes:raise ValueError('Refusing to persist automatic repairs')
        desired=signature(doc)
        doc.saveas(a.save)
        errors.extend(compare(signature(ezdxf.readfile(a.save)),desired))
        info['revision']=dict(path=str(a.save),sha256=sha(a.save),changes=plan['edits'])
    info.update(failures=errors)
    with a.report.open('x',encoding='utf-8') as f:json.dump(info,f,ensure_ascii=False,indent=2)
    print('model',info['model_types'],'warnings',info['warnings'],'failures',errors)
    if errors:sys.exit(2)
if __name__=='__main__':main()
