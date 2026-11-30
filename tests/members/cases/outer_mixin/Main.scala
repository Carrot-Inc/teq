class Outer[A] { trait Inner { def get: A } }
def test(o: Outer[String])(i: o.Inner): String = i.get
class Other(val o: Outer[String]) { class I extends o.Inner { def get: String = "ok" }; def result: String = new I().get }
