// A program's own annotation classes named as teq's marks (`jvm`, `js`, `jvmLink`, `jvmEvidence`) on an upstream
// module's definitions: ordinary annotations, as scalac reads them, so each definition's body runs downstream, read
// from the upstream's products as from the whole build.
package u

class jvm(text: String) extends scala.annotation.StaticAnnotation
class js(text: String) extends scala.annotation.StaticAnnotation
class jvmLink(text: String) extends scala.annotation.StaticAnnotation
class jvmEvidence extends scala.annotation.StaticAnnotation

object Defs:
  @jvm("invokestatic java/lang/Math.abs(I)I") def f(x: Int): Int = x + 100
  @js("Math.abs($0)") def g(x: Int): Int = x + 200
  @jvmLink("invokestatic java/lang/Math.abs(I)I") def h(x: Int): Int = x + 300
  @jvmEvidence def tagged[T](x: T)(using tag: scala.reflect.ClassTag[T]): Boolean = tag != null
