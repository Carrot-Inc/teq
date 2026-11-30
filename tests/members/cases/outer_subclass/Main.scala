class Outer[A] { class Inner { def get(a: A): A = a } }
class Child extends Outer[String] { class I extends Inner }
def test(c: Child)(i: c.I): String = i.get("ok")
