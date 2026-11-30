type R = AnyRef { def f(x: String): Product }
type S = R { def f(x: String): Serializable }
def up(s: S): R = s
@main def run(): Unit = println(1)
