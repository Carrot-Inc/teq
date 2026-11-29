"""Generate clients selecting a library trait's super accessor, and their own-member twins."""
from io import BytesIO

from accessor_grid_tags import nat, pickle_table


def pickle_spelling(path):
    table = pickle_table(path)
    names = []
    for tag, data in table:
        if tag == 8:  # VALsym with SUPERACCESSOR
            refs = BytesIO(data)
            name = nat(refs)
            nat(refs)
            if nat(refs) & (1 << 28):
                names.append(table[name][1].decode())
    (spelling,) = names
    return spelling


def clients(name, own):
    n = f"`{name}`"
    c = "class C extends s3.Diamond"
    if own:
        c += f' {{ def {n}(x: Int): String = "own" }}'
    forms = {
        "select": ("", f'val selected = t.{n}\n    println("selected")'),
        "apply": ("", f"println(t.{n}(1))"),
        "eta": ("", f"val f: Int => String = t.{n}\n    println(f(1))"),
        "import": ("", f"import t.{n}\n    println({n}(1))"),
        "import-wildcard": ("", f"import t.*\n    println({n}(1))"),
        "export": (f"class Ex(val t: C) {{ export t.{n} }}", f"println(new Ex(t).{n}(1))"),
        "export-wildcard": ("class Ex(val t: C) { export t.* }", f"println(new Ex(t).{n}(1))"),
        "structural": ("import scala.reflect.Selectable.reflectiveSelectable",
                       f"val r: AnyRef {{ def {n}(x: Int): String }} = t\n    println(r.{n}(1))"),
        "named": ("", f"println(t.{n}(x = 1))"),
        "override": (f'class Child extends C {{ override def {n}(x: Int): String = "child" }}',
                     f"println(new Child().{n}(1))"),
        "declarations": ("", "println(Inspect.names[s3.Diamond])"),
    }
    for form, (extra, body) in forms.items():
        if form not in ("override", "declarations"):
            body = "val t = new C\n    " + body
        yield form, f"""{c}
{extra}
object Main {{
  def main(args: Array[String]): Unit = {{
    {body}
  }}
}}
"""
