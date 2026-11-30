trait A { type T; def f(x: T): T }
@main def run(): Unit = { val a: A { type T = Int } = x => x + 1; println(a.f(2)) }
