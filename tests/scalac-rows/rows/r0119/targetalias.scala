import scala.annotation.{targetName as TN}
class A:
  @TN("base") def f(x: Int): Int = 1
class B extends A:
  @TN("other") override def f(x: Int): Int = 2
@main def probe(): Unit = println((new B).f(1))
