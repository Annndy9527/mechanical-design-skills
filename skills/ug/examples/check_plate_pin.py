"""Reopen the example, edit its pitch in memory, and measure the resulting CAD."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

import NXOpen as nx
import NXOpen.Assemblies as assemblies
import NXOpen.Positioning as positioning
import NXOpen.UF as uf


def require_close(label, actual, expected, tolerance=0.01):
    if abs(actual - expected) > tolerance:
        raise AssertionError(f"{label}: expected {expected}, measured {actual}")


def inspect_plate(part, pitch):
    if part.PartUnits != nx.BasePart.Units.Millimeters:
        raise AssertionError("Expected a millimeter part")
    body, = [body for body in part.Bodies if body.IsSolidBody]
    api = uf.UFSession.GetUFSession()
    bounds = api.ModlGeneral.AskBoundingBox(body.Tag)
    for axis, low, high in zip(range(3), (-25.0, -15.0, 0.0), (25.0, 15.0, 4.0)):
        require_close("plate lower bound", bounds[axis], low)
        require_close("plate upper bound", bounds[axis + 3], high)

    cylinders = []
    for face in body.GetFaces():
        if face.SolidFaceType == nx.Face.FaceType.Cylindrical:
            _, point, axis, box, radius, _, _ = api.Modeling.AskFaceData(face.Tag)
            cylinders.append({"center": list(point), "axis": list(axis),
                              "diameter": radius * 2, "z_bounds": [box[2], box[5]]})
    if len(cylinders) != 2:
        raise AssertionError(f"Expected two cylindrical hole walls, measured {cylinders}")
    for wall, expected_x in zip(sorted(cylinders, key=lambda item: item["center"][0]),
                                (-pitch / 2, pitch / 2)):
        require_close("hole X", wall["center"][0], expected_x)
        require_close("hole Y", wall["center"][1], 0.0)
        require_close("hole diameter", wall["diameter"], 4.0)
        require_close("hole axis Z", abs(wall["axis"][2]), 1.0)
        require_close("hole bottom", wall["z_bounds"][0], 0.0)
        require_close("hole top", wall["z_bounds"][1], 4.0)
        for z in (0.1, 2.0, 3.9):
            cavity = api.Modeling.AskPointContainment([expected_x, 0.0, z], body.Tag)
            material = api.Modeling.AskPointContainment([expected_x + 2.2, 0.0, z], body.Tag)
            if (cavity, material) != (2, 1):
                raise AssertionError(f"Unexpected hole/material probes at {expected_x}, {z}")

    history = []
    for feature in part.Features:
        errors = list(feature.GetFeatureErrorMessages() or [])
        if errors:
            raise AssertionError(f"Feature {feature.Name}: {errors}")
        history.append({"name": feature.Name, "type": feature.FeatureType})
    expected = {"plate", "pivot bores"}
    if not expected.issubset({feature["name"].casefold() for feature in history}):
        raise AssertionError(f"Missing named native features: {history}")
    if any(feature["type"] == "BREP" for feature in history):
        raise AssertionError("The example should have native feature history")
    return {"solid_count": 1, "bounds": list(bounds), "hole_walls": cylinders, "features": history}


def inspect_joint(part, components, pitch):
    constraints = list(part.ComponentAssembly.Positioner.Constraints)
    states = [{"type": str(item.ConstraintType), "status": str(item.GetConstraintStatus())}
              for item in constraints]
    if len(constraints) != 3 or any(
            item.GetConstraintStatus() != positioning.Constraint.SolverStatus.Solved
            for item in constraints):
        raise AssertionError(f"Expected three solved persistent constraints: {states}")
    degrees = {}
    for name, expected_rotation in (("Plate", 0), ("Pin", 1)):
        component = components[name]
        result = component.GetDegreesOfFreedom()
        if result.Result != assemblies.DegreesOfFreedomResult.Success:
            raise AssertionError(f"Could not evaluate degrees of freedom for {name}")
        if result.NumTranslational != 0 or result.NumRotational != expected_rotation:
            raise AssertionError(f"{name}: translations={result.NumTranslational}, "
                                 f"rotations={result.NumRotational}")
        degrees[name] = {"translations": result.NumTranslational, "rotations": result.NumRotational}
    location, _ = components["Pin"].GetPosition()
    for label, value, expected in zip(("X", "Y", "Z"), (location.X, location.Y, location.Z),
                                     (pitch / 2, 0.0, 4.0)):
        require_close("pin " + label, value, expected)
    rotation = components["Pin"].GetDegreesOfFreedom().RotationDirection1
    require_close("pin rotation axis", abs(rotation.Z), 1.0)
    return {"constraints": states, "degrees_of_freedom": degrees,
            "pin_origin": [location.X, location.Y, location.Z]}


def main(directory):
    inputs = [directory / name for name in ("plate.prt", "pin.prt", "joint.prt")]
    initial_hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs}
    report = {"status": "running", "checked_at": datetime.now(timezone.utc).isoformat(),
              "input_sha256": initial_hashes, "edit_mode": "in_memory"}
    try:
        session = nx.Session.GetSession()
        session.Parts.LoadOptions.UsePartialLoading = False
        joint, load_status = session.Parts.OpenDisplay(str(directory / "joint.prt"))
        try:
            if load_status.NumberUnloadedParts:
                raise AssertionError("Some assembly parts were not loaded")
        finally:
            load_status.Dispose()
        children = joint.ComponentAssembly.RootComponent.GetChildren()
        components = {Path(child.Prototype.FullPath).resolve(): child for child in children}
        if len(children) != 2 or set(components) != set(inputs[:2]):
            raise AssertionError(f"Unexpected assembly prototypes: {list(components)}")
        components = {"Plate": components[inputs[0]], "Pin": components[inputs[1]]}
        plate = components["Plate"].Prototype
        report["base"] = {"plate": inspect_plate(plate, 30.0),
                          "joint": inspect_joint(joint, components, 30.0)}
        mark = session.SetUndoMark(nx.Session.MarkVisibility.Invisible, "Verify hole_pitch")
        try:
            session.Parts.SetWork(plate)
            expr = plate.Expressions.FindObject("hole_pitch")
            plate.Expressions.EditWithUnits(expr, plate.UnitCollection.FindObject("MilliMeter"), "34")
            if session.UpdateManager.DoUpdate(mark):
                raise AssertionError("NX reported model update errors")
            session.Parts.SetWork(joint)
            session.UpdateManager.DoAssemblyConstraintsUpdate(mark)
            report["edited"] = {"plate": inspect_plate(plate, 34.0),
                                "joint": inspect_joint(joint, components, 34.0)}
        finally:
            session.UndoToMark(mark, None)
            session.DeleteUndoMark(mark, None)
        if initial_hashes != {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs}:
            raise AssertionError("Verification changed a saved model")
        report["status"] = "passed"
        print("CHECK_PASSED", flush=True)
    except Exception as error:
        report["status"] = "failed"
        report["error"] = str(error)
        raise
    finally:
        (directory / "check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
