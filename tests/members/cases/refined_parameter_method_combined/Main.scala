type P = AnyRef { def f(x: Int): Product }
def check[T <: P](x: T { def f(x: Int): Serializable }): AnyRef { def f(x: Int): Product & Serializable } = x
@main def run(): Unit = println(1)
