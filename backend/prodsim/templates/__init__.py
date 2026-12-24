"""All templates by the name that the project files use."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..model import Model
from . import cable, delta, devices, planar, platform, serial
from .base import GENERATED, Built, Template
from .machine import Machine
from .mechanics import Unreachable

__all__ = ["GENERATED", "TEMPLATES", "Built", "Machine", "Template", "Unreachable", "machine"]


def _device(
    title: str, group: str, hint: str, params: type[Model], build: Callable, adjustable: bool = False
):
    return Template(title, group, hint, params, build, adjustable)


def _kinematic(
    title: str, tc_type: str, function: str, hint: str, params: type[Model], build: Callable, note: str = ""
) -> Callable[[str], Template]:
    """A type of TwinCAT's kinematic transformation. note: what the manual leaves open."""
    return lambda group: Template(title, group, hint, params, build, True, tc_type, function, note)


ARMS = {
    "robot": _kinematic(
        "6-Achs-Roboter",
        "Six Axis Articulated (S_CBBCBC)",
        "TF5113",
        "Sechs Drehachsen, gestreckt nach oben in der Nullstellung",
        serial.RobotParams,
        serial.robot,
    ),
    "scara": _kinematic(
        "SCARA-Roboter",
        "4D-SCARA (S_CCZC)",
        "TF5112",
        "Zwei Schwenkachsen, Hub und Drehung am Flansch",
        serial.ScaraParams,
        serial.scara,
        "Gear coupling: Eine positive Drehung von M4 hebt hier den Flansch. Das Handbuch nennt das "
        "Vorzeichen nicht.",
    ),
    "swivel": _kinematic(
        "Schwenkarm auf Linearachse",
        "4D-Kinematics Type 6 (S_XCZC)",
        "TF5112",
        "Linearachse, Schwenkachse, Hub und Drehung am Flansch",
        serial.SwivelParams,
        serial.swivel,
    ),
    "three_joints": _kinematic(
        "Dreigelenkarm",
        "3D-Kinematics Type 8 (S_CCC)",
        "TF5112",
        "Drei parallele Drehachsen in einer Ebene",
        serial.ThreeJointParams,
        serial.three_joints,
    ),
}

DELTAS = {
    "delta": _kinematic(
        "Delta-Roboter",
        "3D-Delta Type 1 (P_3C)",
        "TF5112",
        "Drei Arme im Abstand von 120 Grad, Stäbe mit Kugelgelenken",
        delta.DeltaParams,
        delta.delta,
    ),
    "delta_cardan": _kinematic(
        "Delta-Roboter mit Kardangelenken",
        "3D-Delta Type 2 (P_3C2)",
        "TF5112",
        "Wie der Delta-Roboter, Stäbe mit Kardangelenken",
        delta.CardanDeltaParams,
        delta.cardan_delta,
        "Die erste Achse jedes Kardangelenks liegt hier parallel zur Motorachse.",
    ),
    "delta_t": _kinematic(
        "Delta-Roboter, T-Form",
        "3D-Delta T Type 3 (P_3C3)",
        "TF5112",
        "Zwei Arme gegenüber, der dritte quer dazu",
        delta.DeltaTParams,
        delta.delta_t,
    ),
    "delta_y": _kinematic(
        "Delta-Roboter, Y-Form",
        "3D-Delta Y Type 4 (P_3C4)",
        "TF5112",
        "Der Winkel zwischen Arm 2 und Arm 3 ist einstellbar",
        delta.DeltaYParams,
        delta.delta_y,
        "Arm 2 steht hier auf der Seite +Y. Im Handbuch widersprechen sich die Ansichten.",
    ),
    "tripod": _kinematic(
        "Tripod, senkrechte Schienen",
        "3D-Tripod Type 1 (P_3Z)",
        "TF5112",
        "Drei senkrechte Linearachsen, auch Linear-Delta genannt",
        delta.VerticalTripodParams,
        delta.vertical_tripod,
        "Das Maß TCP displacement zeigt hier für jeden Arm zu seiner Schiene.",
    ),
    "tripod_inclined": _kinematic(
        "Tripod, schräge Schienen",
        "3D-Tripod Type 2 (P_3L)",
        "TF5112",
        "Drei Linearachsen, die nach außen ansteigen",
        delta.InclinedTripodParams,
        delta.inclined_tripod,
        "Die erste Achse jedes Kardangelenks liegt hier waagerecht und quer zur Schiene.",
    ),
}

PLANAR = {
    "two_arms": _kinematic(
        "Zweiarm-Roboter",
        "2D-Kinematics Type 1 (P_2C)",
        "TF5111",
        "Zwei Armpaare mit gemeinsamem Gelenk, eine Führung hält den Greifer parallel",
        planar.TwoArmsParams,
        planar.two_arms,
    ),
    "two_arms_plate": _kinematic(
        "Zweiarm-Roboter mit Platte",
        "2D-Kinematics Type 2 (P_2C2)",
        "TF5111",
        "Zwei Armpaare mit je einem Gelenk an der Greiferplatte",
        planar.TwoArmsPlateParams,
        planar.two_arms_plate,
        "Die Greiferplatte bleibt hier immer waagerecht.",
    ),
    "parallel_arm": _kinematic(
        "Parallelogramm-Arm",
        "2D-Kinematics Type 3 (S_CC)",
        "TF5111",
        "Beide Motoren im Ursprung, ein Parallelogramm treibt den Unterarm",
        planar.ParallelArmParams,
        planar.parallel_arm,
        "Der Flansch behält hier immer seine Richtung. Das Handbuch sagt dazu nichts.",
    ),
    "h_bot": _kinematic(
        "H-Bot",
        "2D-Kinematics H-Bot (P_2Y)",
        "TF5111",
        "Ein umlaufender Riemen, zwei feste Motoren",
        planar.HBotParams,
        planar.h_bot,
        "Das Handbuch nennt die Vorzeichen der Motoren nicht. Hier gilt X = (M1 − M2) / 2 und "
        "Y = (M1 + M2) / 2. Andere Fälle ergibt der Faktor −1 an einer Achse.",
    ),
    "cranks": _kinematic(
        "Kurbelantrieb",
        "2D-Kinematics Type 5 (S_CC)",
        "TF5111",
        "Zwei Kurbeln bewegen eine Platte in X und Y",
        planar.CranksParams,
        planar.cranks,
        "X = 0 gilt hier bei M1 = 0°, Y = 0 bei M2 = 90°.",
    ),
    "two_carriages": _kinematic(
        "Zwei-Schlitten-Kinematik",
        "2D-Kinematics Type 6 (P_2X)",
        "TF5111",
        "Zwei Schlitten übereinander halten den Flansch mit zwei Armpaaren",
        planar.TwoCarriagesParams,
        planar.two_carriages,
        "Y = 0 liegt hier in der Mitte zwischen den beiden Schienen.",
    ),
    "scissor": _kinematic(
        "Scherenkinematik",
        "2D-Scissor Type 1 (P_2X)",
        "TF5111",
        "Zwei Schlitten auf einer Schiene halten den Greifer mit zwei Armen",
        planar.ScissorParams,
        planar.scissor,
    ),
}

CABLES = {
    "cable_3": _kinematic(
        "Seilroboter, 3 Seile",
        "3D-Cable Kinematics Type 2 (P_3L)",
        "TF5112",
        "Drei Seile treffen sich im TCP",
        cable.ThreeCablesParams,
        cable.three_cables,
    ),
    "cable_double": _kinematic(
        "Seilroboter, 3 Doppelseile",
        "3D-Cable Kinematics Type 1 (P_3Z)",
        "TF5112",
        "Drei Doppelseile heben und neigen ein Dreieck",
        cable.DoubleCablesParams,
        cable.double_cables,
        "Achswert ist hier die freie Seillänge von der Umlenkrolle bis zur Plattform. Jede Ecke pendelt "
        "nur nach innen und außen.",
    ),
    "cable_4": _kinematic(
        "Seilroboter, 4 Seile",
        "4D-Cable-Kinematics (P_4L)",
        "TF5112",
        "Vier Seile bewegen eine Plattform und drehen sie um Z",
        cable.FourCablesParams,
        cable.four_cables,
        "Die Plattform bleibt hier waagerecht, frei sind X, Y, Z und die Drehung um Z.",
    ),
}

STANDS = {
    "stewart": _kinematic(
        "Stewart-Plattform (Hexapod)",
        "6D-Stewart Platform (P_6L)",
        "TF5113",
        "Sechs Zylinder bewegen die Plattform in allen Richtungen",
        platform.StewartParams,
        platform.stewart,
    ),
    "pillar": _kinematic(
        "Schwenksäule mit 2 Zylindern",
        "3D-Kinematics Type 7 (PXX SZ)",
        "TF5112",
        "Teleskopsäule, die zwei Zylinder neigen",
        platform.PillarParams,
        platform.pillar,
        "M3 zählt hier ab dem Fußpunkt der Säule. Die Säule neigt sich erst um X, dann um Y.",
    ),
    "five_axes_2": _kinematic(
        "5-Achs-Portal, Typ 2",
        "5D-Kinematics Type 2 (XYZab)",
        "TF5113",
        "Drei Linearachsen und ein Kopf mit zwei Drehachsen",
        serial.FiveAxisParams,
        serial.five_axes_2,
        "Der Ursprung liegt hier in der Anlagefläche von M4, wenn M1, M2 und M3 auf 0 stehen.",
    ),
    "five_axes_3": _kinematic(
        "5-Achs-Portal, Typ 3",
        "5D-Kinematics Type 3 (XYZAB)",
        "TF5113",
        "Wie Typ 2, aber M4 und M5 drehen umgekehrt",
        serial.FiveAxisParams,
        serial.five_axes_3,
        "Der Ursprung liegt hier in der Anlagefläche von M4, wenn M1, M2 und M3 auf 0 stehen.",
    ),
}

FAMILIES = {
    "Roboterarme": ARMS,
    "Delta und Tripod": DELTAS,
    "Ebene Kinematiken": PLANAR,
    "Seilroboter": CABLES,
    "Plattform und 5 Achsen": STANDS,
}

TEMPLATES: dict[str, Template] = {
    **{kind: make(group) for group, types in FAMILIES.items() for kind, make in types.items()},
    "linear": _device(
        "Linearachse", "Kinematik", "Führung mit Schlitten", devices.LinearParams, devices.linear, True
    ),
    "rotary": _device(
        "Rundtisch",
        "Kinematik",
        "Drehteller mit senkrechter Achse",
        devices.RotaryParams,
        devices.rotary,
        True,
    ),
    "gripper": _device(
        "Parallelgreifer",
        "Kinematik",
        "Zwei Finger, z. B. an einem BOOL",
        devices.GripperParams,
        devices.gripper,
        True,
    ),
    "table": _device(
        "Arbeitstisch", "Aufbau", "Platte auf Profilgestell", devices.TableParams, devices.table, True
    ),
    "box": _device("Quader", "Aufbau", "Einfacher Körper", devices.BoxParams, devices.box),
    "cylinder": _device("Zylinder", "Aufbau", "Einfacher Körper", devices.CylinderParams, devices.cylinder),
    "frame": _device(
        "Koordinatensystem", "Aufbau", "Bezugspunkt ohne Körper", devices.NoParams, devices.frame
    ),
    "magazine": _device(
        "Magazin / Tray", "Material", "Raster aus gleichen Teilen", devices.MagazineParams, devices.magazine
    ),
    "sink": _device(
        "Teilesenke", "Material", "Nimmt fertige Produkte aus der Szene", devices.ZoneParams, devices.sink
    ),
    "beam": _device("Lichtschranke", "Sensorik", "Strahl entlang X", devices.BeamParams, devices.beam),
    "zone": _device(
        "Bereichssensor", "Sensorik", "Meldet Teile in einem Quader", devices.ZoneParams, devices.zone
    ),
    "camera": _device(
        "Kamera", "Sensorik", "Livebild über HTTP und RTSP", devices.CameraParams, devices.camera
    ),
}


def machine(kind: str, params: dict[str, Any]) -> Machine | None:
    """The kinematic behind a template, None for simple devices."""
    built = TEMPLATES[kind].make(params)[0] if TEMPLATES[kind].tc_type else None
    return built if isinstance(built, Machine) else None
