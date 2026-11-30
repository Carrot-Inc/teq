import scala.language.strictEquality
class A
class B
given CanEqual[(A,A), (B,B)] = CanEqual.derived
object Main { def main(args: Array[String]): Unit = println((new A,new A) == (new B,new B)) }
