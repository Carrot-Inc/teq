trait O { opaque type T = Int; def make: T = 1 }
val a = new O {}
val b = new O {}
val wrong: b.T = a.make
@main def run(): Unit = println(wrong)
