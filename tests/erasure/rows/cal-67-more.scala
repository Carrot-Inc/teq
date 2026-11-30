// observe jvm pcal_67_more.Main
package pcal_67_more
import scala.reflect.ClassTag
object O {
  opaque type Id[A] = A
  def tag = summon[ClassTag[Id[Int]]]
}
object Main { def main(args: Array[String]): Unit = println(O.tag.runtimeClass.getName) }
