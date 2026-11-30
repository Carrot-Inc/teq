trait PolyFunction
val p: [A] => A => A = [A] => (a: A) => a
val bad: PolyFunction = p
@main def run(): Unit = println("accepted")
