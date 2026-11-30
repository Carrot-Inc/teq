// observe jvm plower.Main
package plower
import scala.reflect.ClassTag
trait Fallback { def pick[A](a: A, b: A): String = "without tag" }
object Main extends Fallback {
  def pick[A: ClassTag](a: A, b: A): String = summon[ClassTag[A]].runtimeClass.getName
  def main(args: Array[String]): Unit = println(pick(1, "x"))
}
