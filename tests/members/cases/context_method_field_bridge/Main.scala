trait Base { def f(using Int): String = "method" }
trait Field { val f: String = "field" }
class C extends Base with Field
@main def run(): Unit = { val x: Base = new C; println(x.f(using 1)) }
