trait Base { def f: String = "method"; def f(x: String): String = x }
trait Field { val f: String = "field" }
class C extends Base, Field
def call(x: Base): String = x.f
@main def run(): Unit = println(call(new C))
