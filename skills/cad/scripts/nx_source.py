"""NX 2412 run_journal entry. Copy staged by native.py. Read only, no part saves."""
import os, sys, json, traceback
from pathlib import Path
import NXOpen as nx
import NXOpen.UF as uf
import NXOpen.Assemblies as asm
import NXOpen.Drawings as dr

def check(status):
    try:
        if status.NumberUnloadedParts: raise ValueError('Unloaded parts: '+str(status.NumberUnloadedParts))
    finally:status.Dispose()

def node(c,folder):
    p=c.Prototype
    origin,m=c.GetPosition()
    path=Path(p.FullPath).resolve()
    if path.parent!=folder:raise ValueError('Reference outside the staged folder: '+str(path))
    return dict(occurrence=c.Name,name=c.DisplayName,part=path.name,
                suppressed=bool(c.IsSuppressed),units='mm' if p.PartUnits==nx.BasePart.Units.Millimeters else 'inch' if p.PartUnits==nx.BasePart.Units.Inches else str(p.PartUnits),refset=c.ReferenceSet,
                origin=[origin.X,origin.Y,origin.Z],matrix=[m.Xx,m.Xy,m.Xz,m.Yx,m.Yy,m.Yz,m.Zx,m.Zy,m.Zz],
                children=[node(k,folder) for k in c.GetChildren()])

def three_views(p,api,out,facts):
    if facts['instances'] or facts['units']!='mm' or len(facts['bodies'])!=1 or list(p.DrawingSheets):
        raise ValueError('New views require a single mm solid and no existing sheet')
    b=facts['bodies'][0]['box']
    dx,dy,dz=[b[i+3]-b[i] for i in range(3)]
    k=next((v for v in (10.,5.,2.,1.,.5,.2,.1,.05) if v*(dx+dy)<=470 and v*(dz+dy)<=290),None)
    if not k:raise ValueError('Select a larger paper')
    a,b=max(k,1.),max(1/k,1.)
    d=dr.DrawingSheet
    p.Drafting.EnterDraftingApplication()
    name='VIEW_A2'
    sheet=p.DraftingDrawingSheets.InsertSheet(name,d.StandardSheetSize.A2,a,b,d.ProjectionAngleType.FirstAngle)
    sheet.Open()
    right=307-k*dx/2-32;front=307+k*dy/2+32
    top=210-k*dz/2-29;upper=210+k*dy/2+29
    plan=[('Front',front,upper),('Right',right,upper),('Top',front,top)]
    for label,x,y in plan:
        builder=p.DraftingViews.CreateBaseViewBuilder(None)
        try:
            builder.SelectModelView.SelectedView=p.ModelingViews.FindObject(label)
            builder.Scale.ScaleType=dr.ViewScaleBuilder.Type.Ratio
            builder.Scale.Numerator=a;builder.Scale.Denominator=b
            builder.Placement.Placement.SetValue(None,None,nx.Point3d(x,y,0.))
            builder.Commit()
        finally:builder.Destroy()
    p.DraftingViews.UpdateViews(dr.DraftingViewCollection.ViewUpdateOption.All,sheet)
    views=sheet.GetDraftingViews()
    if len(views)!=3:raise ValueError('Incomplete view set')
    borders=[list(api.Draw.AskViewBorders(v.Tag)) for v in views]
    facts['projection']=dict(plan=plan,borders=borders,scale=k)
    for i,(x,y,u,v) in enumerate(borders):
        if not (25<x<u<589 and 5<y<v<415):raise ValueError('Views outside A2 '+str(borders))
        for l,t,r,w in borders[:i]:
            if max(x,l)<min(u,r) and max(y,t)<min(v,w):raise ValueError('Views overlap '+str(borders))
    status=p.SaveAs(str(out/'projection.prt'))
    try:
        if status.NumberUnsavedParts:raise ValueError('Could not save projection')
    finally:status.Dispose()
    return name

def main(src,out,mode,wanted):
    session=nx.Session.GetSession()
    api=uf.UFSession.GetUFSession()
    p,status=session.Parts.OpenDisplay(str(src))
    check(status)
    root=p.ComponentAssembly.RootComponent
    parts=[]
    if root:
        status,_=p.ComponentAssembly.OpenComponents(asm.ComponentAssembly.OpenOption.WholeAssembly,[root])
        check(status)
        parts=[node(c,src.parent) for c in root.GetChildren()]
    facts=dict(part=p.FullPath,units='mm' if p.PartUnits==nx.BasePart.Units.Millimeters else 'inch' if p.PartUnits==nx.BasePart.Units.Inches else str(p.PartUnits),instances=parts,bodies=[],sheets=[],expressions={})
    for e in p.Expressions:
        if e.Name and not (e.Name.startswith('p') and e.Name[1:].isdigit()):
            facts['expressions'][e.Name]=e.RightHandSide
    for b in p.Bodies:
        if not b.IsSolidBody:continue
        holes=[]
        for f in b.GetFaces():
            if f.SolidFaceType==nx.Face.FaceType.Cylindrical:
                r=api.Modeling.AskFaceData(f.Tag)
                holes.append(dict(axis=list(r[2]),point=list(r[1]),radius=r[4],bounds=list(r[3])))
        facts['bodies'].append(dict(name=b.Name,box=list(api.ModlGeneral.AskBoundingBox(b.Tag)),cylinders=holes))
    if mode=='views':wanted=three_views(p,api,out,facts)
    selected=None
    for sh in p.DrawingSheets:
        views=sh.GetDraftingViews()
        facts['sheets'].append(dict(name=sh.Name,width=sh.Length,height=sh.Height,units=str(sh.Units),
            projection=str(sh.ProjectionAngle),scale=list(sh.GetScale()),stale=bool(sh.IsOutOfDate),
            views=[dict(name=v.Name,stale=bool(v.IsOutOfDate)) for v in views]))
        if wanted==sh.Name:selected=sh
    (out/'source.json').write_text(json.dumps(facts,ensure_ascii=False,indent=2),encoding='utf-8')
    base=Path(os.environ['UGII_BASE_DIR'])
    if mode=='step':
        x=session.DexManager.CreateStepCreator()
        try:
            x.ExportAs=nx.StepCreator.ExportAsOption.Ap242
            x.SettingsFile=str(base/'TRANSLATORS/step242/ugstep242.def')
            x.ExportFrom=nx.StepCreator.ExportFromOption.DisplayPart
            x.ExportSelectionBlock.SelectionScope=nx.ObjectSelector.Scope.EntireAssembly
            x.LayerMask='1-256';x.InputFile=p.FullPath;x.OutputFile=str(out/'exchange.stp')
            x.ObjectTypes.Solids=True;x.ObjectTypes.Surfaces=False;x.ObjectTypes.Curves=False
            x.ProcessHoldFlag=True;x.Commit()
        finally:x.Destroy()
    if wanted!='-':
        if not selected:raise ValueError('Unknown drawing sheet')
        selected.Open()
        if selected.IsOutOfDate or any(v.IsOutOfDate for v in selected.GetDraftingViews()):
            raise ValueError('Update the drawing and verify references in NX before export')
        x=session.DexManager.CreateDxfdwgCreator()
        try:
            x.SettingsFile=str(base/'DXFDWG/dxfdwg.def')
            x.ExportAs=nx.DxfdwgCreator.ExportAsOption.TwoD
            x.ExportFrom=nx.DxfdwgCreator.ExportFromOption.DisplayPart
            x.ExportData=nx.DxfdwgCreator.ExportDataOption.Drawing
            x.OutputFileType=nx.DxfdwgCreator.OutputFileTypeOption.Dwg
            x.AutoCADRevision=nx.DxfdwgCreator.AutoCADRevisionOptions.R2018
            x.DrawingList=wanted;x.InputFile=p.FullPath;x.OutputFile=str(out/'sheet.dwg')
            x.ProcessHoldFlag=True;x.Commit()
        finally:x.Destroy()

if __name__=='__main__':
    src,out,mode,wanted=sys.argv[1:]
    try:main(Path(src).resolve(),Path(out),mode,wanted)
    except Exception:
        (Path(out)/'error.txt').write_text(traceback.format_exc(),encoding='utf-8')
        raise
