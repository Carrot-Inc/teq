object X { val v = 1 }
object Y { export X.v }
val r: AnyRef { val v: Int } = Y
@main def run(): Unit = println(1)
