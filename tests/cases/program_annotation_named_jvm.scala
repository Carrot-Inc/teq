// A program's own annotation classes named `jvm` and `jvmLink`, holding texts of the JVM back end's templates, on
// definitions of the program: ordinary annotations, as scalac's, so each definition's body runs (teq's templates are
// the std's own marks).
class jvm(template: String) extends scala.annotation.StaticAnnotation
class jvmLink(template: String) extends scala.annotation.StaticAnnotation

@jvm("$getClass($0)") def getClassOf(): String = "the body of getClassOf"
@jvm("$hashCode($0)") def hashOf(): Int = 7
@jvm("$equals($0, $1)") def equalTo(a: Any): Boolean = a == 2
@jvm("invokestatic java/lang/Math.abs(I)I") def plus100(x: Int): Int = x + 100
@jvmLink("invokestatic java/lang/Math.abs(I)I") def plus200(x: Int): Int = x + 200

object Main:
  def main(args: Array[String]): Unit =
    println(getClassOf())
    println(hashOf())
    println(equalTo(1))
    println(plus100(-5))
    println(plus200(-5))
