"""Can the generated layer of a dataclass or an Enum be folded into the old class?"""

from __future__ import annotations

import dataclasses
import enum
import sys

GENERATED = ("__init__", "__repr__", "__eq__", "__hash__", "__dataclass_fields__", "__dataclass_params__",
             "__match_args__", "__setattr__", "__delattr__", "__lt__", "__le__", "__gt__", "__ge__")


def fold_dataclass(old: type, new: type) -> None:
    for key in GENERATED:
        if key in new.__dict__:
            setattr(old, key, new.__dict__[key])
        elif key in old.__dict__:
            delattr(old, key)
    for f in dataclasses.fields(new):
        if f.default is not dataclasses.MISSING:
            setattr(old, f.name, f.default)


def check(label: str, fn) -> None:
    try:
        print(f"  {label}: {fn()}")
    except Exception as exc:  # noqa: BLE001
        print(f"  {label}: {type(exc).__name__}: {exc}")


print(sys.version.split()[0])

# dataclass: change a default
@dataclasses.dataclass
class A:
    name: str
    count: int = 0
old_a = A("a")
@dataclasses.dataclass
class A2:
    name: str
    count: int = 1
A2.__qualname__ = "A"
fold_dataclass(A, A2)
print("dc default 0 -> 1")
check("new instance count", lambda: A("b").count)
check("old instance count", lambda: old_a.count)
check("repr", lambda: repr(A("b")))

# dataclass: add a field with a plain default
@dataclasses.dataclass
class B:
    name: str
old_b = B("a")
@dataclasses.dataclass
class B2:
    name: str
    price: int = 0
fold_dataclass(B, B2)
print("dc add field price: int = 0")
check("B('b', price=5).price", lambda: B("b", price=5).price)
check("old.price", lambda: old_b.price)
check("old == B('a')", lambda: old_b == B("a"))
check("repr(old)", lambda: repr(old_b))
check("asdict(old)", lambda: dataclasses.asdict(old_b))
check("replace(old, price=3)", lambda: dataclasses.replace(old_b, price=3))

# dataclass: add a field with default_factory
@dataclasses.dataclass
class C:
    name: str
old_c = C("a")
@dataclasses.dataclass
class C2:
    name: str
    tags: list = dataclasses.field(default_factory=list)
fold_dataclass(C, C2)
print("dc add field with default_factory")
check("old.tags", lambda: old_c.tags)
check("old == C('a')", lambda: old_c == C("a"))

# frozen dataclass: add a field
@dataclasses.dataclass(frozen=True)
class F:
    name: str
old_f = F("a")
@dataclasses.dataclass(frozen=True)
class F2:
    name: str
    price: int = 0
fold_dataclass(F, F2)
print("frozen dc add field")
check("hash(old)", lambda: hash(old_f))
check("old in {F('a')}", lambda: old_f in {F("a")})

# Enum: add a member through the documented-enough surface
class Axis(enum.Enum):
    X = "x"
x = Axis.X
print("enum add member")
def add_member():
    member = object.__new__(Axis)
    member._name_ = "Y"
    member._value_ = "y"
    if hasattr(member, "_sort_order_"):
        member._sort_order_ = len(Axis._member_names_)
    Axis._member_map_["Y"] = member
    Axis._member_names_.append("Y")
    Axis._value2member_map_["y"] = member
    type.__setattr__(Axis, "Y", member)
    return [m.name for m in Axis]
check("members", add_member)
check("Axis('y')", lambda: Axis("y"))
check("Axis['Y']", lambda: Axis["Y"])
check("X kept identity", lambda: Axis.X is x)
check("len(Axis)", lambda: len(Axis))
check("Axis.Y in Axis", lambda: Axis.Y in Axis)
