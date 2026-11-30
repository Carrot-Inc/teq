type R = AnyRef { type T; val v: T }
class C { def f(x: Any): Nothing = ??? }
val r: AnyRef { def f(x: String): R } = new C
@main def run(): Unit = println(1)
