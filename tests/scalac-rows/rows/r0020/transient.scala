class C extends java.io.Serializable:
  @transient val x: Int = 7
@main def run(): Unit =
  val f = classOf[C].getDeclaredField("x")
  println(java.lang.reflect.Modifier.isTransient(f.getModifiers))
