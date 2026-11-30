// observe jvm ps53_28.Main
package ps53_28
import scala.reflect.ClassTag
import scala.reflect.Selectable.reflectiveSelectable
class Outer { class I; inline def tag = summon[ClassTag[this.I]] }
object Main {
  val outer = new Outer
  type R = { def call(x: outer.I): Int }
  class C { def call(x: outer.I): Int = 7 }
  def use(r: R): Int = r.call(new outer.I)
  def main(args: Array[String]): Unit = {
    println(outer.tag.runtimeClass == summon[ClassTag[outer.I]].runtimeClass)
    try println(use(new C))
    catch { case _: NoSuchMethodException => println("method not found") }
  }
}
