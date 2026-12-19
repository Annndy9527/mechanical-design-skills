"""OCCT geometry in mm. Named occurrences keep their accumulated locations."""
from pathlib import Path
from math import atan2, degrees, dist, pi
import hashlib, io, json, sys
from OCP.STEPControl import STEPControl_Reader
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE,TopAbs_SOLID,TopAbs_EDGE,TopAbs_WIRE,TopAbs_REVERSED
from OCP.TopoDS import TopoDS,TopoDS_Compound
from OCP.BRep import BRep_Builder
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepAdaptor import BRepAdaptor_Surface,BRepAdaptor_Curve
from OCP.BRepTools import BRepTools,BRepTools_WireExplorer
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepLib import BRepLib
from OCP.Bnd import Bnd_Box
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.GeomAbs import GeomAbs_Cylinder,GeomAbs_Plane,GeomAbs_Line,GeomAbs_Circle
from OCP.gp import gp_Pnt,gp_Dir,gp_Ax2
from OCP.GCPnts import GCPnts_QuasiUniformDeflection
from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
from OCP.HLRAlgo import HLRAlgo_Projector

def walk(s,t):
    it=TopExp_Explorer(s,t)
    while it.More():
        yield it.Current()
        it.Next()

def box(s):
    b=Bnd_Box()
    BRepBndLib.AddOptimal_s(s,b,False,False)
    if b.IsVoid(): raise ValueError('Empty shape')
    return tuple(round(x,6) for x in b.CornerMin().Coord()+b.CornerMax().Coord())

def compound(items):
    c=TopoDS_Compound();b=BRep_Builder();b.MakeCompound(c)
    for s in items:b.Add(c,s)
    return c

def read(path):
    data=Path(path).read_bytes()
    rd=STEPControl_Reader()
    prefix,sep,rest=data.partition(b'\nDATA;')
    if sep and b'/* authorisation */ $);' in prefix:
        data=prefix.replace(b'/* authorisation */ $);',b"/* authorisation */ '');")+sep+rest
        status=rd.ReadStream('exchange.stp',io.BytesIO(data))
    else:status=rd.ReadFile(str(path))
    if int(status)!=1 or not rd.TransferRoots():raise ValueError('STEP import failed')
    s=rd.OneShape()
    if not list(walk(s,TopAbs_SOLID)) or not BRepCheck_Analyzer(s).IsValid():
        raise ValueError('No valid solid model')
    return s

def leaves(path):
    import build123d as bd
    obj=bd.import_step(str(path))
    def visit(item,parent,names):
        world=parent*item.location
        route=names+(item.label,)
        if not item.children:
            yield route,item.located(world).wrapped
        for child in item.children:
            yield from visit(child,world,route)
    yield from visit(obj,bd.Location(),())

def facts(path):
    s=read(path);cyl=[];planes=[]
    for f in walk(s,TopAbs_FACE):
        a=BRepAdaptor_Surface(TopoDS.Face(f))
        if a.GetType()==GeomAbs_Cylinder:
            c=a.Cylinder()
            cyl.append(dict(radius=c.Radius(),point=c.Location().Coord(),axis=c.Axis().Direction().Coord(),bounds=box(f)))
        elif a.GetType()==GeomAbs_Plane:
            planes.append(dict(normal=a.Plane().Axis().Direction().Coord(),bounds=box(f)))
    return dict(file=str(path),sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                solids=len(list(walk(s,TopAbs_SOLID))),units='mm',box=box(s),cylinders=cyl,planes=planes)

def samples(curve,tol):
    if curve.GetType()==GeomAbs_Line:
        return [curve.Value(u).Coord() for u in (curve.FirstParameter(),curve.LastParameter())]
    pts=GCPnts_QuasiUniformDeflection(curve,tol)
    if not pts.IsDone() or pts.NbPoints()<2:raise ValueError('Curve approximation failed')
    return [pts.Value(i+1).Coord() for i in range(pts.NbPoints())]

def linework(shape,normal,right,hidden=False,tol=.005):
    """Yield visible/hidden geometry in projected mm. Smooth tangent edges are skipped."""
    a=HLRBRep_Algo();a.Add(shape)
    a.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(0,0,0),gp_Dir(*normal),gp_Dir(*right))))
    a.Update();a.Hide();h=HLRBRep_HLRToShape(a)
    seen=set()
    for is_hidden,part in [(False,h.VCompound),(False,h.OutLineVCompound),(True,h.HCompound),(True,h.OutLineHCompound)]:
        if is_hidden and not hidden:break
        c=part()
        if c.IsNull():continue
        BRepLib.BuildCurves3d_s(c)
        for edge in walk(c,TopAbs_EDGE):
            t=BRepAdaptor_Curve(TopoDS.Edge(edge))
            start,end=t.FirstParameter(),t.LastParameter()
            if end-start<1e-9:continue
            p,q=[t.Value(u).Coord()[:2] for u in (start,end)]
            if t.GetType()==GeomAbs_Circle:
                circle=t.Circle();r=circle.Radius();xy=circle.Location().Coord()[:2]
                if (end-start)*r<tol:continue
                if end-start>2*pi-1e-6:item=('circle',*xy,r)
                else:
                    if circle.Axis().Direction().Z()<0:p,q=q,p
                    angles=[degrees(atan2(y-xy[1],x-xy[0]))%360 for x,y in (p,q)]
                    item=('arc',*xy,r,*angles)
            elif t.GetType()==GeomAbs_Line:
                if dist(p,q)<tol:continue
                p,q=sorted((p,q));item=('line',*p,*q)
            else:
                pts=[pt[:2] for pt in samples(t,tol)]
                if max(dist(pts[0],v) for v in pts)<tol:continue
                item=('poly',*(v for pt in min(pts,pts[::-1]) for v in pt))
            key=(item[0],*(round(v,6) for v in item[1:]))
            if key not in seen:
                seen.add(key);yield is_hidden,item

def slice_part(shape,axis,sign,level):
    """Remove the near side. Return remaining solid and planar cut faces in world coordinates."""
    bounds=box(shape);lo=[v-1 for v in bounds[:3]];hi=[v+1 for v in bounds[3:]]
    if not bounds[axis]+1e-6<level<bounds[axis+3]-1e-6:
        return (shape if (bounds[axis+3]<=level+1e-6 if sign>0 else bounds[axis]>=level-1e-6) else None),[]
    (hi if sign>0 else lo)[axis]=level
    op=BRepAlgoAPI_Common(shape,BRepPrimAPI_MakeBox(gp_Pnt(*lo),gp_Pnt(*hi)).Shape())
    if not op.IsDone():raise ValueError('Section cut failed')
    solid=op.Shape();faces=[]
    if not list(walk(solid,TopAbs_SOLID)):return None,[]
    if not BRepCheck_Analyzer(solid).IsValid():raise ValueError('Invalid cut result')
    for raw in walk(solid,TopAbs_FACE):
        f=TopoDS.Face(raw);sf=BRepAdaptor_Surface(f)
        if sf.GetType()!=GeomAbs_Plane:continue
        plane=sf.Plane()
        if abs(plane.Axis().Direction().Coord()[axis])<.999999 or abs(plane.Location().Coord()[axis]-level)>1e-6:continue
        outer=BRepTools.OuterWire_s(f);rings=[]
        for raww in walk(f,TopAbs_WIRE):
            wire=TopoDS.Wire(raww);w=BRepTools_WireExplorer(wire,f);pts=[]
            while w.More():
                edge=w.Current();a=samples(BRepAdaptor_Curve(edge),.002)
                if edge.Orientation()==TopAbs_REVERSED:a.reverse()
                if pts and dist(pts[-1],a[0])>.002:raise ValueError('Gap in hatch boundary')
                pts.extend(a if not pts else a[1:]);w.Next()
            if len(pts)<4 or dist(pts[0],pts[-1])>.002:raise ValueError('Open hatch')
            if wire.IsSame(outer):rings.insert(0,pts[:-1])
            else:rings.append(pts[:-1])
        faces.append(rings)
    return solid,faces

def front_hits(shapes,through,normal,tolerance=1e-6):
    """Positive normal points toward viewer. Return first hit(s), including ties."""
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    from OCP.gp import gp_Lin
    ray=gp_Lin(gp_Pnt(*through),gp_Dir(*normal))
    depths={}
    for key,shape in shapes.items():
        test=IntCurvesFace_ShapeIntersector();test.Load(shape,tolerance)
        test.Perform(ray,-1e8,1e8)
        if not test.IsDone(): raise ValueError('Ray failed for '+key)
        if test.NbPnt():depths[key]=max(test.WParameter(i+1) for i in range(test.NbPnt()))
    if not depths:return []
    front=max(depths.values())
    return [name for name,depth in depths.items() if front-depth<=tolerance]

def perimeter(shape,project,deflection,max_triangles=45000):
    """Independent projected silhouette for small curved solids. For checking/linework only."""
    from OCP.BRep import BRep_Tool
    from OCP.TopLoc import TopLoc_Location
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from shapely import Polygon, union_all
    mesh=BRepMesh_IncrementalMesh(shape,deflection,False,.11,False)
    if not mesh.IsDone():raise ValueError('No silhouette mesh')
    polys=[];count=0
    for f in walk(shape,TopAbs_FACE):
        loc=TopLoc_Location()
        m=BRep_Tool.Triangulation_s(TopoDS.Face(f),loc)
        if m is None:raise ValueError('Triangulation missing')
        count+=m.NbTriangles()
        if count>max_triangles:raise ValueError('Too many triangles for silhouette check')
        pts=[None]+[project(m.Node(i).Transformed(loc.Transformation()).Coord()) for i in range(1,m.NbNodes()+1)]
        for i in range(1,m.NbTriangles()+1):
            p=Polygon([pts[k] for k in m.Triangle(i).Get()])
            if p.area>1e-9:polys.append(p)
    outline=union_all(polys,grid_size=.0005)
    for geom in getattr(outline,'geoms',[outline]):
        if geom.area>1e-4:yield geom.exterior

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('step',type=Path);ap.add_argument('out',type=Path)
    ap.add_argument('--assembly',action='store_true')
    opts=ap.parse_args()
    if opts.assembly:
        data={'sha256':hashlib.sha256(opts.step.read_bytes()).hexdigest(),'units':'mm',
              'instances':[dict(path=k,box=box(s),solids=len(list(walk(s,TopAbs_SOLID)))) for k,s in leaves(opts.step)]}
    else:data=facts(opts.step)
    with opts.out.open('x',encoding='utf-8') as f:json.dump(data,f,ensure_ascii=False,indent=2)
    print('read',opts.out)
