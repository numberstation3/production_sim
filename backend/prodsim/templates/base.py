"""What a template is: objects with a kinematic and a simple body, made from a few dimensions."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import Field, ValidationError

from ..cad import Asset
from ..model import Geometry, Model, Obj

GENERATED = "*"  # stands for the asset of the template until it is stored
LAST = ("height", "stand", "body")  # these parameters of a kinematic stand at the end of the form


@dataclass
class Built:
    """Objects with the numbers 1, 2, ...; parent 0 is the place where the user inserts them.

    Geometry of the type mesh refers to the nodes of the asset.
    """

    objects: list[Obj]
    asset: Callable[[], Asset] | None = None  # takes a while, so it is only made when it is needed


@dataclass
class Template:
    title: str
    group: str
    hint: str
    params: type[Model]
    build: Callable[[Any], Built]
    adjustable: bool = False  # the dimensions can be changed later
    # only for the kinematics of TwinCAT
    tc_type: str = ""  # name of the transformation, e.g. "3D-Delta Type 1 (P_3C)"
    tc_function: str = ""  # its product, e.g. "TF5112"
    note: str = ""  # what its manual leaves open and how it is solved here

    def make(self, params: dict[str, Any]) -> tuple[Built, dict[str, Any]]:
        """The objects and all parameters, also those that were not given."""
        try:
            full = self.params(**params)
        except ValidationError as e:
            raise ValueError("; ".join(self._problem(x) for x in e.errors())) from None
        return self.build(full), full.model_dump()

    def _problem(self, error: Any) -> str:
        limits = {"gt": "größer als", "ge": "mindestens", "lt": "kleiner als", "le": "höchstens"}
        limits["multiple_of"] = "ein Vielfaches von"
        name = str(error["loc"][0])
        field = self.params.model_fields.get(name)
        title = f"„{field.title}“" if field else name
        for key, text in limits.items():
            if key in error.get("ctx", {}):
                return f"{title} muss {text} {error['ctx'][key]:g} sein"
        return f"{title}: {error['msg']}"

    def form(self) -> list[dict[str, Any]]:
        """The parameters for the browser, those of the transformation first."""
        result = []
        for name, f in self.params.model_json_schema()["properties"].items():
            result.append(
                {"name": name, "type": f["type"], "title": f["title"], "default": f["default"]}
                | {"hint": f.get("description", ""), "unit": f.get("unit", ""), "symbol": f.get("symbol", "")}
                | {"extra": f.get("extra", False) or f["type"] == "boolean"}
                | {"min": f.get("minimum", f.get("exclusiveMinimum"))}
                | {"max": f.get("maximum", f.get("exclusiveMaximum")), "step": f.get("multipleOf")}
            )
        order = {name: k for k, name in enumerate(LAST)} if self.tc_type else {}
        return sorted(result, key=lambda f: (f["extra"], order.get(f["name"], -1)))


def number(title: str, default: float, hint: str = "", unit: str = "mm", symbol: str = "", **limits) -> Any:
    """A dimension. symbol: its short name in the sketch."""
    schema = {"unit": unit, "symbol": symbol}
    return Field(default, title=title, description=hint, json_schema_extra=schema, **limits)


def extra(title: str, default: float, hint: str = "", unit: str = "mm", symbol: str = "", **limits) -> Any:
    """A dimension that only the simulator needs, the transformation does not know it."""
    schema = {"unit": unit, "symbol": symbol, "extra": True}
    return Field(default, title=title, description=hint, json_schema_extra=schema, **limits)


def node(k: int) -> Geometry:
    return Geometry(type="mesh", asset=GENERATED, node=k)
