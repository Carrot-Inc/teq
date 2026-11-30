trait Base { def f(using Int): String = "method"; def f(x: String): String = x }
trait Field { val f: String = "field" }
class C extends Base, Field
def call(x: Base): String = x.f(using 1)
@main def run(): Unit = println(call(new C))
