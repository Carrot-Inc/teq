trait Base { def f(using Int): String }
class C extends Base { val f = "ok" }
@main def run(): Unit = println(1)
