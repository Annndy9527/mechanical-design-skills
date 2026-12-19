"""Build a native two-hole plate and a freely rotating shouldered pin, in mm."""

from pathlib import Path
import sys

import NXOpen as nx
import NXOpen.Features as features
import NXOpen.GeometricUtilities as geometry
import NXOpen.Positioning as positioning
import NXOpen.UF


def save(part):
    status = part.Save(nx.BasePart.SaveComponents.TrueValue, nx.BasePart.CloseAfterSave.FalseValue)
    try:
        if status.NumberUnsavedParts or status.NumberUnsavedObjects:
            raise RuntimeError("NX could not save all objects in " + part.Name)
    finally:
        status.Dispose()


def build_plate(part):
    mm = part.UnitCollection.FindObject("MilliMeter")
    part.Expressions.CreateWithUnits("hole_pitch=30", mm)
    thickness = part.Expressions.CreateWithUnits("plate_thickness=4", mm)
    block = part.Features.CreateBlockFeatureBuilder(features.Feature.Null)
    try:
        block.SetOriginAndLengths(nx.Point3d(-25.0, -15.0, 0.0), "50", "30", "plate_thickness")
        base = block.CommitFeature()
        base.SetName("Plate")
        body, = base.GetBodies()
    finally:
        block.Destroy()

    update = nx.SmartObject.UpdateOption.WithinModeling
    length = nx.Scalar.DimensionalityType.Length
    y = part.Scalars.CreateScalar(0.0, length, update)
    z = part.Scalars.CreateScalarExpression(thickness, length, update)
    centers = []
    for formula in ("-hole_pitch/2", "hole_pitch/2"):
        expr = part.Expressions.CreateSystemExpressionWithUnits(formula, mm)
        x = part.Scalars.CreateScalarExpression(expr, length, update)
        centers.append(part.Points.CreatePoint(x, y, z, update))

    hole = part.Features.CreateHolePackageBuilder(features.HolePackage.Null)
    try:
        hole.Type = features.HolePackageBuilder.Types.GeneralHole
        hole.GeneralHoleForm = features.HolePackageBuilder.HoleForms.Simple
        hole.GeneralSimpleHoleDiameter.RightHandSide = "4"
        hole.HoleDepthLimitOption = features.HolePackageBuilder.HoleDepthLimitOptions.Value
        hole.GeneralSimpleHoleDepth.RightHandSide = "plate_thickness + 4"
        hole.GeneralTipAngle.RightHandSide = "118"
        hole.Tolerance = 0.01
        hole.BooleanOperation.Type = geometry.BooleanOperation.BooleanType.Subtract
        hole.BooleanOperation.SetTargetBodies([body])
        hole.ProjectionDirection.ProjectDirectionMethod = geometry.ProjectionOptions.DirectionType.Vector
        hole.ProjectionDirection.ProjectVector = part.Directions.CreateDirection(
            centers[0].Coordinates, nx.Vector3d(0.0, 0.0, -1.0), update)
        rule = part.ScRuleFactory.CreateRuleCurveDumbFromPoints(centers)
        hole.HolePosition.SetAllowedEntityTypes(nx.Section.AllowTypes.OnlyPoints)
        hole.HolePosition.AddToSection([rule], centers[0], None, None,
                                       centers[0].Coordinates, nx.Section.Mode.Create)
        hole.CommitFeature().SetName("Pivot bores")
    finally:
        hole.Destroy()
    save(part)


def build_pin(part):
    body = None
    for name, origin_z, diameter, height in (("Shank", -4.0, "3.8", "4"), ("Head", 0.0, "7", "2")):
        cylinder = part.Features.CreateCylinderBuilder(features.Feature.Null)
        try:
            cylinder.Origin = nx.Point3d(0.0, 0.0, origin_z)
            cylinder.Direction = nx.Vector3d(0.0, 0.0, 1.0)
            cylinder.Diameter.RightHandSide = diameter
            cylinder.Height.RightHandSide = height
            if body is not None:
                cylinder.BooleanOption.Type = geometry.BooleanOperation.BooleanType.Unite
                cylinder.BooleanOption.SetTargetBodies([body])
            result = cylinder.CommitFeature()
            result.SetName(name)
            body, = result.GetBodies()
        finally:
            cylinder.Destroy()
    save(part)


def mating_face(component, face_type, matches):
    modeling = NXOpen.UF.UFSession.GetUFSession().Modeling
    body, = [body for body in component.Prototype.Bodies if body.IsSolidBody]
    faces = [face for face in body.GetFaces() if face.SolidFaceType == face_type
             and matches(modeling.AskFaceData(face.Tag))]
    if len(faces) != 1:
        raise ValueError(f"Expected one mating face on {component.Name}, found {len(faces)}")
    return component.FindOccurrence(faces[0])


def assemble(part, plate_part, pin_part):
    assembly = part.ComponentAssembly
    identity = nx.Matrix3x3()
    identity.Xx = identity.Yy = identity.Zz = 1.0

    def insert(source, name, location):
        component, status = assembly.AddComponent(source.FullPath, "Entire Part", name, location, identity, -1)
        try:
            if status.NumberUnloadedParts:
                raise RuntimeError("Could not load " + source.FullPath)
        finally:
            status.Dispose()
        return component

    plate = insert(plate_part, "Plate", nx.Point3d(0.0, 0.0, 0.0))
    pin = insert(pin_part, "Pin", nx.Point3d(13.0, 1.0, 6.0))
    planar, cylindrical = nx.Face.FaceType.Planar, nx.Face.FaceType.Cylindrical
    seat = mating_face(plate, planar, lambda data: abs(data[2][2]) > 0.999 and abs(data[1][2] - 4.0) < 1e-6)
    bore = mating_face(plate, cylindrical, lambda data: data[1][0] > 0.0)
    shoulder = mating_face(pin, planar, lambda data: abs(data[2][2]) > 0.999 and abs(data[1][2]) < 1e-6)
    shank = mating_face(pin, cylindrical, lambda data: abs(data[4] - 1.9) < 1e-6)

    pos = assembly.Positioner
    pos.BeginAssemblyConstraints()
    try:
        network = pos.EstablishNetwork()
        fixed = pos.CreateConstraint(True)
        fixed.ConstraintType = positioning.Constraint.Type.Fix
        fixed.CreateConstraintReference(plate, plate, False, False)
        for plate_face, pin_face, use_axis in ((bore, shank, True), (seat, shoulder, False)):
            mate = pos.CreateConstraint(True)
            mate.ConstraintType = positioning.Constraint.Type.Touch
            mate.CreateConstraintReference(plate, plate_face, use_axis, False)
            mate.CreateConstraintReference(pin, pin_face, use_axis, False)
        network.Solve()
        network.ApplyToModel()
    finally:
        pos.ClearNetwork()
        pos.EndAssemblyConstraints()
    save(part)


def main(directory):
    directory.mkdir(parents=True, exist_ok=False)
    parts = nx.Session.GetSession().Parts
    units = nx.Part.Units.Millimeters
    plate = parts.NewDisplay(str(directory / "plate.prt"), units)
    build_plate(plate)
    pin = parts.NewDisplay(str(directory / "pin.prt"), units)
    build_pin(pin)
    joint = parts.NewDisplay(str(directory / "joint.prt"), units)
    assemble(joint, plate, pin)
    print("Built", joint.FullPath, flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
