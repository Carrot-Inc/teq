class Outer[A] { class Mid { class Inner { def get(a: A): A = a } } }
def test(o: Outer[String])(i: o.Mid#Inner): String = i.get("ok")
