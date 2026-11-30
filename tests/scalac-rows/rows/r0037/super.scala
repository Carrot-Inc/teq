class C { def f(): Int = super.hashCode[String]() }
@main def test(): Unit = println(new C().f())
