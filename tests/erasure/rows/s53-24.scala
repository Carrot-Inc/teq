// observe jvm ps53_24.Main
package ps53_24
import scala.reflect.ClassTag
object Main {
  inline def tag: String = {
    class Outer { class I }
    val o = new Outer
    summon[ClassTag[o.I]].runtimeClass.getSimpleName
  }
  def main(args: Array[String]): Unit = println(tag)
}
