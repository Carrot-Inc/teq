class C(x: Int) { class Unused; def value: Int = x }
@main def probe(): Unit = { val c = new C(1); println(c.value); println(c.getClass.getDeclaredMethods.map(_.getName).sorted.mkString(",")) }
