// The std's java.lang.NoSuchMethodError, as Scala.js's javalib declares it: both constructors, under
// IncompatibleClassChangeError and LinkageError.
@main def run(): Unit =
  val e: Throwable = new NoSuchMethodError("m")
  println(e.getMessage)
  println(new NoSuchMethodError().getMessage)
  println(e.isInstanceOf[IncompatibleClassChangeError])
  println(e.isInstanceOf[LinkageError])
  try throw new NoSuchMethodError("thrown") catch case x: LinkageError => println(x.getMessage)
