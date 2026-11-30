class O { trait T; class C { self: T => }; def bad(): Unit = { new C {}; println("accepted") } }
@main def run(): Unit = new O().bad()
