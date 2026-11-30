// observe jvm plocaltag.Main
package plocaltag
import scala.reflect.ClassTag
object Main {
  inline def tag: String = {
    class Outer { class I }
    val o = new Outer
    val t: ClassTag[o.I] = summon[ClassTag[o.I]]
    t.runtimeClass.getSimpleName
  }
  def main(args: Array[String]): Unit = println(tag)
}
