// observe jvm ps53_25.Main
package ps53_25
import scala.reflect.ClassTag
object Main {
  def pick[A: ClassTag](x: A, y: A) = summon[ClassTag[A]].runtimeClass
  def main(args: Array[String]): Unit = println(pick(1, "x").getName)
}
