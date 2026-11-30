class C
@main def run(): Unit = println((new C {}).getClass == classOf[C])
