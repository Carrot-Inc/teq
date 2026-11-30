from dataclasses import dataclass
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
TESTS = HERE.parent
sys.path.insert(0, str(TESTS / "qualified-super"))
from accessor_grid import Case, cases, write_pair

GRID = {
    "2.13.18": """constant refinement refined_method refined_implicit_method polymorphic_refinement
        recursive_refinement higher_kinded bound_singleton array_bound_singleton array_bound_universal
        array_bound_intersection array_intersection array_applied array_value_class java_raw bound_prefix""".split(),
    "3.8.4": """union recursive_refinement polymorphic_refinement refinement refined_method
        refined_implicit_method array_bound_intersection array_value_class array_intersection java_generic_array""".split(),
}
TARGET_NAMES = {("accessors.targetname.T", "different"): "f"}
KINDS = {c.name: c for c in cases()}
KINDS.update((c.name, c) for c in (
    Case("recursive_refinement", "A { type X; def value: X }", "B { type X; def value: X }", "free, free"),
    Case("polymorphic_refinement", "L { def id[X](x: X): X }", "R { def id[X](x: X): X }", "free, free",
         declarations="trait L { def id[X](x: X): Any }; trait R { def id[X](x: X): Any }"),
))


@dataclass(frozen=True)
class Cell:
    version: str
    kind: str
    legs: tuple
    grid: bool = False

    @property
    def mixers(self):
        if self.grid:
            return ("Mixed",)
        if self.kind in ("forwarded", "forwarded_lts"):
            return ("S",)
        return {"lin": ("X", "Y"), "qual": ("Z",), "two": ("D",), "twice": ("Both",)}.get(self.kind, ("C",))

    @property
    def jar_modules(self):
        if self.kind in ("forwarded", "forwarded_lts"):
            return (("A.scala", "a", self.version), ("B.scala", "b", "3.8.4"))
        library = ("Library.scala", "library", self.version)
        if self.kind == "twojars":
            return (("Parent.scala", "parent", self.version), library)
        return (library,)

    def sources(self, work):
        if self.grid:
            write_pair(work.parent, KINDS[self.kind])
            return
        work.mkdir(parents=True)
        programs = HERE / "programs"
        client = self.kind.removesuffix("_scala2").removesuffix("_lts")
        library = "generic" if client in ("bridge", "fence") else client
        for path in (programs / library).glob("*"):
            if path.name != "Client.scala":
                shutil.copyfile(path, work / path.name)
        shutil.copyfile(programs / client / "Client.scala", work / "Client.scala")


def inventory():
    cells = {f"{version}/{kind}": Cell(version, kind, ("jvm",), grid=True)
             for version, kinds in GRID.items() for kind in kinds}
    for kind in ("any", "any_scala2", "bridge", "bridge_scala2", "deep", "fence", "generic", "getter", "getter_abstract",
                 "javadefault", "missing", "overload", "qualified", "scala2", "stack", "targetname", "this_type",
                 "twojars", "valueclass", "lin", "qual", "two", "twice", "twins", "illegal_super", "super_value",
                 "mix_owner", "mix_same_name"):
        version = "2.13.18" if kind.endswith("scala2") else "3.8.4"
        if kind in ("lin", "qual", "two"):
            legs = ("interp-source",)
        elif kind == "twice":
            legs = ("interp-product", "interp-source", "whole")
        elif version == "2.13.18" or kind in ("javadefault", "twojars", "fence"):
            legs = ("jvm", "interp-jar")
        else:
            legs = ("jvm", "interp-jar", "interp-source", "whole")
        if "whole" in legs:
            legs += ("product-1", "product-8", "interp-product-8")
            if "interp-product" not in legs:
                legs += ("interp-product",)
        cells[f"{version}/{kind}"] = Cell(version, kind, legs)
    for version, kind in (("3.8.4", "forwarded"), ("3.3.7", "forwarded_lts")):
        cells[f"{version}/{kind}"] = Cell(version, kind, ("jvm", "interp-jar"))
    return cells
