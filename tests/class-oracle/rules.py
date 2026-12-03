"""Each difference named by the mechanism that turns it: rules a FAMILY, each written once with the dotty lines it
stands on (scalac 3.8.4's sources, compiler/src/dotty/tools/...).

A rule names ONE kind of difference (what compare.py's row says differs) and ONE family (what the differing thing is,
decided from what the class file states: `family` below); a mechanism over several families is written as one rule
a family (`over`). A difference no rule matches is `not explained`. The table is checked when it is read: a kind or
a family outside the closed lists, a rule given twice, or a rule with no dotty lines is a fault of the generator.

THE FAMILY of a member, from the facts of the class file holding it (the side that holds it; scalac's where both do):
- `class initialiser` and `constructor`: the JVM's names `<clinit>` and `<init>` (JVMS 2.9);
- `bridge`: ACC_BRIDGE on either side;
- `closure body`: a method that a bootstrap method of its class names as its implementation (the handle among the
  bootstrap's static arguments);
- `lambda deserializer` and `module writeReplace`: TOLD BY THEIR NAMES, as no flag or attribute marks them (the
  back end's `$deserializeLambda$`; SyntheticMembers' `writeReplace()Ljava/lang/Object;`);
- of the rest, a method its class's pickle (scalac's, read by tests/lifted-members/Members.scala when the cell's
  record was made) does not declare, by the lifted members' recogniser (`lifted method`, `mixin forwarder`, `trait
  helper`, `mirror forwarder`, `setter`, `lazy initialiser`, `expanded member`, `outer accessor` ...: LIFTED_FAMILIES);
- `outer field`: a field `$outer` (TOLD BY ITS NAME, ExplicitOuter's nme.OUTER); `parameter field`: a field of the
  name of a member scalac's pickle of its class declares as a parameter accessor; `bottom field`: a field whose
  descriptor is the erasure of Null, Nothing or Unit; `enum case field`: a field with ACC_ENUM on either side;
- `method` and `field`: any other.
A class row's family: `local class` where the class holding it has an `EnclosingMethod` attribute, `class` otherwise.
A reference of code (a row `references: <family>`): by what it refers to (`reference_family`). An annotations
row where scalac's annotations hold a container of one repeated annotation type: `repeated annotation container`.
A catches row whose catch types differ only by `scala/runtime/NonLocalReturnControl`: `non-local return handler`;
only by `scala/util/CommandLineParser$ParseError`: `main proxy handler`.
An `ldc` reference: `class literal` or `constant handle`. An interfaces row where every interface one side alone has is one of `scala/deriving/Mirror*`: `mirror interface`.
A build row's family: scalac's rejection by its first error's first line (`scalac rejects: <line>`), this
compiler's refusal likewise (`refused here: <line>`), a refusal on stderr alone by its line (`refused with no record:
<line>`).
`static module field`: an access row of a field whose flags differ by ACC_STATIC alone, of a class scalac's record
holds as a static module class (its own static field `MODULE$` of its own type: the back end's
str.MODULE_INSTANCE_FIELD, TOLD BY ITS NAME and its ACC_STATIC); a
references row whose every reference one side alone has pairs with one the other side alone has as the same field of
that class read or written statically on scalac's side and through the instance here: `static module field access`.
A references row of `scala/runtime/Statics.releaseFence` alone: `release fence`."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lifted-members"))
import lifted_rows  # noqa: E402

NOT_EXPLAINED = "not explained"

KINDS = {"version", "catches", "access", "place", "order", "descriptor", "present", "class", "super", "interfaces", "attribute",
         "references", "run", "build", "rejection"}
# The lifted members' recogniser (tests/lifted-members/lifted_rows.py `family`, over the one reader's rows and
# scalac's pickles of the cell): a method its class's pickle does not declare, told apart by the facts it names.
LIFTED_FAMILIES = {"lifted": "lifted method", "mixin forwarder": "mixin forwarder", "trait helper": "trait helper",
                   "mirror forwarder": "mirror forwarder", "setter": "setter", "lazy initialiser": "lazy initialiser",
                   "expanded member": "expanded member", "spelled $$$outer": "outer accessor",
                   "spelled $extension": "extension method", "spelled protected$": "protected accessor",
                   "spelled $_setter_$": "trait setter", "unpickled class": "member of an unpickled class"}
FAMILIES = {*LIFTED_FAMILIES.values(), "class initialiser", "constructor", "bridge", "closure body", "lambda deserializer", "module writeReplace",
            "method", "field", "class", "local class", "boxing", "specialized apply", "closure site", "captured cell",
            "equality", "array or seq literal", "cast", "other reference", "refused here", "outer field",
            "member of an unpickled class", "parameter field", "bottom field", "enum case field",
            "repeated annotation container", "mirror interface", "non-local return handler", "class literal",
            "constant handle", "static initialiser placed", "lazy holder", "main proxy handler",
            "static module field", "static module field access", "release fence"}

D = "compiler/src/dotty/tools/"
LIFT_FLAGS = ("LambdaLift's flags of a lifted method", D + "dotc/transform/LambdaLift.scala 97-114 (liftLocals: Private | "
              "Lifted, Final in a class, JavaStatic where the method needs no this)")
LIFT_RECEIVER = ("LambdaLift's receiver of a lifted method (its logical owner)", D + "dotc/transform/LambdaLift.scala "
                 "97-114; dotc/transform/Dependencies.scala (logicalOwner)")
CLOSURE_SIG = ("Erasure's signature of a closure method (its primitive result and parameters kept, adaptClosure)",
               D + "dotc/transform/Erasure.scala 429-508")
LIFTED_PRESENT = ("LambdaLift's lifted closure method", D + "dotc/transform/LambdaLift.scala 97-132")
HANDLE = ("the closure's handle kind and bootstrap", D + "backend/jvm/BCodeBodyBuilder.scala 1751-1847 "
          "(genInvokeDynamicLambda: the handle from the target's static, private and interface facts; "
          "altMetafactory with FLAG_SERIALIZABLE and bridges)")
DESERIALIZE = ("the back end's serializable lambda: $deserializeLambda$", D + "backend/jvm/BackendUtils.scala 36-125")
WRITE_REPLACE = ("SyntheticMembers' writeReplace of a serializable module", D + "dotc/transform/SyntheticMembers.scala "
                 "442-452")
CLINIT = ("the back end's flags of a static initialiser (public static)", D + "backend/jvm/BCodeUtils.scala 484-518 "
          "(javaFlags: ACC_PUBLIC where the symbol is not Private)")
FIELD_FLAGS = ("Memoize's field and its flags through the back end (final unless a mutable var)",
               D + "backend/jvm/BCodeUtils.scala 484-518 (javaFlags); dotc/transform/Memoize.scala 90-188")
GENERIC = ("the back end's generic signature", D + "dotc/transform/GenericSignatures.scala 37-; "
           "backend/jvm/BCodeHelpers.scala 315-331 (getGenericSignature)")
PARAMS = ("the back end's MethodParameters", D + "backend/jvm/BCodeHelpers.scala 152-157 (emitParamNames)")
SOURCE = ("the back end's SourceFile", D + "backend/jvm/BCodeSkelBuilder.scala 351 (visitSource)")
INNER = ("the back end's InnerClasses and EnclosingMethod", D + "backend/jvm/BackendUtils.scala 146-; "
         "backend/jvm/BCodeHelpers.scala (the nested classes' entries)")
LOCAL_NAME = ("LambdaLift's and Flatten's name of a local class", D + "dotc/transform/LambdaLift.scala 66-80, 125 "
              "(newName); dotc/transform/Flatten.scala 33-59 (flatName)")
BOXING = ("Erasure's boxing through BoxesRunTime", D + "dotc/transform/Erasure.scala 249-290 (Boxing.boxMethod, box)")
SPECIALIZED = ("SpecializeFunctions' specialized apply", D + "dotc/transform/SpecializeFunctions.scala 85-")
CELL = ("CapturedVars' cell class", D + "dotc/transform/CapturedVars.scala 33-40, 55-127")
EQUALITY = ("the back end's universal equality through BoxesRunTime", D + "backend/jvm/BCodeBodyBuilder.scala "
            "1675-1710 (genEqEqPrimitive)")
ARRAY_APPLY = ("ArrayApply's array and List/Seq literals", D + "dotc/transform/ArrayApply.scala 22-107")
CLASH = ("ElimErasedValueType's check of inherited erased-signature clashes", D + "dotc/transform/"
         "ElimErasedValueType.scala 85-132")
ORDER = ("the back end's place of a static initialiser among the methods", D + "backend/jvm/BCodeSkelBuilder.scala "
         "214-270 (the template's static constructors taken apart from its body)")


LAZY = ("LazyVals' members of a lazy val", D + "dotc/transform/LazyVals.scala 163-216, 264-, 462-503")
MIXIN = ("Mixin's forwarders, trait helpers and trait setters", D + "dotc/transform/Mixin.scala 28-46, 142-361")
MIRROR = ("the back end's static forwarders of a mirror class", D + "backend/jvm/BCodeHelpers.scala 343-430 "
          "(addForwarder, addForwarders)")
EXPAND = ("ExpandPrivate's expansion of a private member reached from another class", D + "dotc/transform/"
          "ExpandPrivate.scala 61-120")
OUTER = ("ExplicitOuter's outer accessors, outer fields and outer parameters", D + "dotc/transform/ExplicitOuter.scala "
         "135-256")
SETTER = ("Memoize's setters", D + "dotc/transform/Memoize.scala 33-188")
EXTENSION = ("ExtensionMethods' extension methods", D + "dotc/transform/ExtensionMethods.scala 132, 178")
CTOR_FLAGS = ("the back end's flags of a constructor (private only where Private or a top-level module's primary "
              "constructor)", D + "backend/jvm/BCodeUtils.scala 484-518 (javaFlags)")
CAST = ("Erasure's casts", D + "dotc/transform/Erasure.scala 333-400 (cast, adaptToType)")


RETAINED = ("Constructors' retention of a parameter field (a parameter accessor no member but the constructor uses "
            "is no field)", D + "dotc/transform/Constructors.scala 39-45, 61-127, 152-356")
BOTTOM_FIELD = ("Memoize's erasable bottom field (no field of type Null, Nothing or Unit)", D + "dotc/transform/"
                "Memoize.scala 122-176 (isErasableBottomField)")
ENUM_FIELD = ("CompleteJavaEnums' static case fields of a Java-defined enum", D + "dotc/transform/"
              "CompleteJavaEnums.scala 89-168, 191-222")
REPEATABLE = ("RepeatableAnnotations' container of a repeated Java annotation", D + "dotc/transform/"
              "RepeatableAnnotations.scala 26-52 (aggregateAnnotations)")
TASTY_ATTR = ("the back end's TASTY attribute (on a top-level module's mirror class, else on the class itself)",
              D + "backend/jvm/CodeGen.scala 60-111 (genTastyAndSetAttributes)")
DEPRECATED = ("the back end's deprecation of a member", D + "backend/jvm/BCodeUtils.scala 516 (javaFlags: "
              "ACC_DEPRECATED where the symbol is deprecated)")
MIRROR_PARENT = ("SyntheticMembers' Mirror parent of a sum's or product's companion", D + "dotc/transform/"
                 "SyntheticMembers.scala 655-705 (addMirrorSupport)")
PUBLIC_IN_BINARY = ("the parser's annotations of a primary constructor (refused here; ExpandPrivate's "
                    "`@publicInBinary` constructor waits on their declaration: another part's to build)", D + "dotc/transform/"
                    "ExpandPrivate.scala 61-120; dotc/parsing/Parsers.scala 4363-4380 (classConstr, constrModsOpt)")
VERSION = ("each compiler's default class-file version (scalac 3.8.4: its -java-output-version default)",
           D + "backend/jvm/BackendUtils.scala 44-48, 475- (classfileVersion)")
NONLOCAL = ("NonLocalReturns' handler of a non-local return", D + "dotc/transform/NonLocalReturns.scala 22-103")
MAIN_PROXY = ("MainProxies' wrapper class of a @main method (its catch of CommandLineParser.ParseError)",
              D + "dotc/ast/MainProxies.scala 24-35, 47-95")
STATIC_MODULE = ("the back end's static module class: its fields static, its body in the static initialiser",
                 D + "backend/jvm/BCodeSkelBuilder.scala 176, 181-186, 208-212 (isCZStaticModule; every field of the "
                 "class but the lazy bitmaps made JavaStatic)")
FENCE = ("Memoize's release fence of a class that mixes in a trait's val", D + "dotc/transform/Memoize.scala 88-98, "
         "168-174 (classesThatNeedReleaseFence; Statics.releaseFence at the template's end)")
POLY = ("the typer's check that no user template extends PolyFunction", D + "dotc/typer/Checking.scala 994-1000 "
        "(checkPolyFunctionExtension: a parent that derives from PolyFunctionClass)")
METHODS = ("method", "constructor", "closure body", "class initialiser", "bridge", *sorted(set(LIFTED_FAMILIES.values())))


def over(kind, families, mech):
    return [(kind, f, mech) for f in families]


TABLE = [
    ("access", "class initialiser", CLINIT),
    ("access", "closure body", LIFT_FLAGS),
    ("access", "lifted method", LIFT_FLAGS),
    ("access", "constructor", CTOR_FLAGS),
    ("descriptor", "lifted method", CLOSURE_SIG),
    ("descriptor", "constructor", OUTER),
    ("present", "lifted method", LIFTED_PRESENT),
    ("present", "outer accessor", OUTER),
    ("present", "outer field", OUTER),
    ("present", "lazy initialiser", LAZY),
    ("present", "mixin forwarder", MIXIN),
    ("present", "trait helper", MIXIN),
    ("present", "trait setter", MIXIN),
    ("present", "mirror forwarder", MIRROR),
    ("present", "expanded member", EXPAND),
    ("present", "setter", SETTER),
    ("present", "extension method", EXTENSION),
    ("access", "lazy initialiser", LAZY),
    ("access", "outer accessor", OUTER),
    ("access", "outer field", OUTER),
    ("access", "mixin forwarder", MIXIN),
    ("access", "trait helper", MIXIN),
    ("access", "mirror forwarder", MIRROR),
    ("access", "expanded member", EXPAND),
    ("references", "cast", CAST),
    ("access", "field", FIELD_FLAGS),
    ("descriptor", "closure body", CLOSURE_SIG),
    ("present", "closure body", LIFTED_PRESENT),
    ("present", "lambda deserializer", DESERIALIZE),
    ("present", "module writeReplace", WRITE_REPLACE),
    ("attribute BootstrapMethods", "class", HANDLE),
    ("attribute BootstrapMethods", "local class", HANDLE),
    ("references", "closure site", HANDLE),
    ("references", "boxing", BOXING),
    ("references", "specialized apply", SPECIALIZED),
    ("references", "captured cell", CELL),
    ("references", "lazy holder", LAZY),
    ("references", "equality", EQUALITY),
    ("references", "array or seq literal", ARRAY_APPLY),
    ("attribute SourceFile", "class", SOURCE),
    ("attribute SourceFile", "local class", SOURCE),
    ("attribute InnerClasses", "class", INNER),
    ("attribute InnerClasses", "local class", INNER),
    ("attribute EnclosingMethod", "local class", INNER),
    ("class", "local class", LOCAL_NAME),
    ("build", "scalac rejects: Name clash between inherited members:", CLASH),
    ("build", "refused here: expected 'extends' or a template body, found '@'", PUBLIC_IN_BINARY),
    ("build", "scalac rejects: `PolyFunction` marker trait is reserved for compiler generated refinements", POLY),
    ("present", "parameter field", RETAINED),
    ("version", "class", VERSION),
    ("version", "local class", VERSION),
    ("catches", "non-local return handler", NONLOCAL),
    ("catches", "main proxy handler", MAIN_PROXY),
    ("attribute TASTY", "class", TASTY_ATTR),
    ("interfaces", "mirror interface", MIRROR_PARENT),
    *over("attribute Deprecated", ("class", "field", *METHODS), DEPRECATED),
    ("attribute RuntimeVisibleAnnotations", "repeated annotation container", REPEATABLE),
    ("present", "bottom field", BOTTOM_FIELD),
    ("present", "enum case field", ENUM_FIELD),
    ("access", "parameter field", FIELD_FLAGS),
    *over("attribute Signature", ("class", "local class", "field", "parameter field", *METHODS), GENERIC),
    *over("attribute MethodParameters", METHODS, PARAMS),
    *over("order", ("static initialiser placed", ), ORDER),
    ("access", "static module field", STATIC_MODULE),
    ("references", "static module field access", STATIC_MODULE),
    ("references", "release fence", FENCE),
]
DESCRIPTOR_RECEIVER = [("descriptor", "closure body: receiver", LIFT_RECEIVER),
                       ("descriptor", "lifted method: receiver", LIFT_RECEIVER),
                       ("descriptor", "closure body: cell", CELL),
                       ("descriptor", "lifted method: cell", CELL)]


def check_table(table):
    """The generator's faults: a kind or a family outside the closed lists, a rule twice, a rule with no lines."""
    faults, seen = [], set()
    for kind, fam, (mech, lines) in table:
        base = kind.split(" ", 1)[0]
        if base not in KINDS:
            faults.append(f"a rule of no kind: {kind}")
        if fam not in FAMILIES and not fam.startswith(("scalac rejects: ", "refused here: ")) and not fam.endswith((": receiver", ": cell")):
            faults.append(f"a rule matching more than a family: {kind} x {fam}")
        if (kind, fam) in seen:
            faults.append(f"a rule written twice: {kind} x {fam}")
        if not lines.startswith(D):
            faults.append(f"a rule with no dotty lines: {kind} x {fam}")
        seen.add((kind, fam))
    return faults


def index(table):
    faults = check_table(table)
    if faults:
        raise ValueError("rules.py: " + "; ".join(faults))
    return {(k, f): m for k, f, (m, _) in table}


RULES = index(TABLE + DESCRIPTOR_RECEIVER)


def reference_family(ref):
    """What a reference of code refers to: its owner, name and descriptor (or the invokedynamic site)."""
    op, owner = ref[0], ref[1]
    name = ref[2] if len(ref) > 2 else ""
    if op == "invokedynamic":
        return "closure site"
    if op == "ldc":
        return {"class": "class literal", "handle": "constant handle"}.get(ref[1][0], "other reference")
    if owner == "scala/runtime/BoxesRunTime" and (name.startswith("boxTo") or name.startswith("unboxTo")):
        return "boxing"
    if owner.startswith("java/lang/") and owner[10:] in ("Integer", "Long", "Short", "Byte", "Character", "Boolean",
                                                          "Float", "Double") and (name == "valueOf" or name.endswith("Value")):
        return "boxing"
    if owner.startswith("scala/Function") and (name == "apply" or name.startswith("apply$mc")):
        return "specialized apply"
    if owner.startswith("scala/runtime/Lazy"):
        return "lazy holder"
    if owner.startswith("scala/runtime/") and owner.endswith("Ref"):
        return "captured cell"
    if owner == "scala/runtime/BoxesRunTime" and name.startswith("equals"):
        return "equality"
    if op == "checkcast":
        return "cast"
    if op in ("newarray", "anewarray") or owner in ("scala/Array$", "scala/collection/immutable/ArraySeq$ofRef",
                                                    "scala/collection/immutable/List$", "scala/collection/immutable/Nil$",
                                                    "scala/collection/immutable/$colon$colon"):
        return "array or seq literal"
    return "other reference"


def implementations(cls):
    out = set()
    for b in (cls or {}).get("attributes", {}).get("BootstrapMethods", []):
        for arg in b["arguments"]:
            if arg[0] == "handle" and arg[2] == cls["name"]:
                out.add(arg[3] + arg[4])
    return out


def member_family(member, cls_a, cls_b, side_key_a, side_key_b, pickled):
    kind, _, key = member.partition(" ")
    if kind == "field":
        fname = key.split(":", 1)[0]
        if fname == "$outer":
            return "outer field"
        holder = (cls_a or cls_b)["name"]
        desc = key.split(":", 1)[1]
        if desc in ("Lscala/runtime/Null$;", "Lscala/runtime/Nothing$;", "Lscala/runtime/BoxedUnit;"):
            return "bottom field"
        fields = [(c or {}).get("fields", {}).get(key) for c in (cls_a, cls_b)]
        if any(f and int(f["access"], 16) & 0x4000 for f in fields):
            return "enum case field"
        if pickled is not None and "param accessor" in pickled[0].get(holder, {}).get(fname, ()):
            return "parameter field"
        return "field"
    name = key.split("(")[0]
    if name == "<clinit>":
        return "class initialiser"
    if name == "<init>":
        return "constructor"
    ms = [(c, (c or {}).get("methods", {}).get(k)) for c, k in ((cls_a, side_key_a), (cls_b, side_key_b))]
    if any(m and int(m["access"], 16) & 0x40 for _, m in ms):
        return "bridge"
    if (side_key_a and side_key_a in implementations(cls_a)) or (side_key_b and side_key_b in implementations(cls_b)):
        return "closure body"
    if name == "$deserializeLambda$":
        return "lambda deserializer"
    if key == "writeReplace()Ljava/lang/Object;":
        return "module writeReplace"
    if pickled is not None:
        c, m = next((c, m) for c, m in ms if m)
        fam = lifted_rows.family(c, name, int(m["access"], 16), m["refs"], *pickled)
        if fam in LIFTED_FAMILIES:
            return LIFTED_FAMILIES[fam]
    return "method"


def container(annotations):
    """Whether scalac's annotations hold a container: an annotation whose one element `value` is an array of
    annotations of one type (what RepeatableAnnotations makes of a repeated Java annotation)."""
    for a in annotations if isinstance(annotations, list) else ():
        els = a[1]
        if len(els) == 1 and els[0][0] == "value" and els[0][1][0] == "[":
            inner = els[0][1][1]
            if len(inner) > 1 and all(e[0] == "@" for e in inner) and len({e[1][0] for e in inner}) == 1:
                return True
    return False


def static_module(cls):
    """Whether scalac's class is a static module class: its own static field `MODULE$` of its own type."""
    f = (cls or {}).get("fields", {}).get(f"MODULE$:L{(cls or {}).get('name')};")
    return bool(f and int(f["access"], 16) & 0x0008)


STATIC_OPS = {"getstatic": "getfield", "putstatic": "putfield"}


def static_module_accesses(cls, a, b, record):
    """Whether a references row's two sides pair up exactly as accesses of fields of a static module class, static
    on scalac's side (`a`) and through the instance here (`b`), each field in scalac's record of that class."""
    if not a or len(a) != len(b) or not all(r[0] in STATIC_OPS for r in a):
        return False
    owners = {r[1] for r in a}
    if not all(static_module(record.get("classes", {}).get(o)) for o in owners):
        return False
    turned = sorted(json.dumps([STATIC_OPS[r[0]], *r[1:]]) for r in a)
    return turned == sorted(json.dumps(list(r)) for r in b)


def class_family(cls_a, cls_b):
    c = cls_a or cls_b
    return "local class" if "EnclosingMethod" in c["attributes"] else "class"


def family(row, record, obs):
    cls, member, what, a, b = row
    pickled = lifted_rows.pickled(record["pickled"]) if "pickled" in record else None
    if what == "build":
        if isinstance(b, str) and b.startswith("refused with no record: "):
            return b
        if a == "built":
            return "refused here: " + b.split(": ", 2)[-1] if isinstance(b, str) else "refused here"
        return "scalac rejects: " + a.split(": ", 2)[-1] if isinstance(a, str) else "scalac rejects"
    if what in ("run", "rejection"):
        return "-"
    ca = record.get("classes", {}).get(cls)
    cb = obs.get("classes", {}).get(cls)
    if what.startswith("references: "):
        fam = what.split(": ", 1)[1]
        if fam == "other reference" and static_module_accesses(cls, a, b, record):
            return "static module field access"
        if fam == "other reference" and isinstance(a, list) and isinstance(b, list) and \
                [list(r) for r in a + b] == [["invokestatic", "scala/runtime/Statics", "releaseFence", "()V", False]]:
            return "release fence"
        return fam
    if what == "order":
        rest_a, rest_b = [k for k in a if k != "<clinit>()V"], [k for k in b if k != "<clinit>()V"]
        return "static initialiser placed" if rest_a == rest_b and "<clinit>()V" in a else class_family(ca, cb)
    if what == "catches":
        changed = set(a or []) ^ set(b or [])
        if changed and changed <= {"scala/runtime/NonLocalReturnControl"}:
            return "non-local return handler"
        if changed and changed <= {"scala/util/CommandLineParser$ParseError"}:
            return "main proxy handler"
        return "method"
    if what == "interfaces" and isinstance(a, list) and isinstance(b, list):
        changed = set(a) ^ set(b)
        if changed and all(i.startswith("scala/deriving/Mirror") for i in changed):
            return "mirror interface"
    if what.startswith("attribute Runtime") and what.endswith("Annotations") and container(a):
        return "repeated annotation container"
    if member == "-":
        return class_family(ca, cb)
    if what == "descriptor":
        name = member.split(" ", 1)[1]
        return member_family(member, ca, cb, name + a, name + b, pickled)
    key = member.split(" ", 1)[1]
    return member_family(member, ca, cb, key, key, pickled)


def receiver_changed(row, record, obs):
    cls, member, _, a, b = row
    name = member.split(" ", 1)[1]
    ma = record["classes"][cls]["methods"].get(name + a)
    mb = obs["classes"][cls]["methods"].get(name + b)
    return bool(ma and mb and (int(ma["access"], 16) ^ int(mb["access"], 16)) & 0x0008)


def parameters(desc):
    out, i = [], 1
    while desc[i] != ")":
        j = i
        while desc[j] == "[":
            j += 1
        j = desc.index(";", j) + 1 if desc[j] == "L" else j + 1
        out.append(desc[i:j])
        i = j
    return out, desc[i + 1:]


def descriptor_family(fam, row, record, obs):
    """A lifted method's or a closure body's descriptor, by what differs in it (the lifted members' table's
    by_parameters): the receiver (the static bit flips and one parameter more or less), a parameter or the result
    erased to Object on one side (the closure's signature), a cell's class on both sides (CapturedVars)."""
    if receiver_changed(row, record, obs):
        return fam + ": receiver"
    (pa, ra), (pb, rb) = parameters(row[3]), parameters(row[4])
    if len(pa) != len(pb):
        return None
    diffs = [(x, y) for x, y in zip(pa + [ra], pb + [rb]) if x != y]
    if diffs and all(x.startswith("Lscala/runtime/") and x.endswith("Ref;") and y.startswith("Lscala/runtime/")
                     and y.endswith("Ref;") for x, y in diffs):
        return fam + ": cell"
    if diffs and all("Ljava/lang/Object;" in (x, y) for x, y in diffs):
        return fam
    return None


def mechanism(row, record, obs):
    cls, member, what, a, b = row
    kind = what.split(": ", 1)[0] if what.startswith("references: ") else what
    fam = family(row, record, obs)
    if kind == "descriptor" and fam in ("closure body", "lifted method"):
        fam = descriptor_family(fam, row, record, obs)
    if kind == "access" and fam == "field" and int(a, 16) ^ int(b, 16) == 0x0008 and \
            static_module(record.get("classes", {}).get(cls)):
        fam = "static module field"
    if kind == "access" and fam in ("field", "parameter field") and int(a, 16) ^ int(b, 16) != 0x0010:
        return NOT_EXPLAINED
    return RULES.get((kind, fam), NOT_EXPLAINED)
