import split.*
class C extends A with T
class D extends A with U with Plain
@main def run(): Unit = { val c = new C; val d = new D; println((new c.I).f); println((new d.I).f) }
