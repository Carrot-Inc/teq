// observe jvm psharedtag.Main
package psharedtag
import scala.reflect.ClassTag
trait Base
class X extends Base
class Y extends Base
object Main {
  def choose[A: ClassTag](xs: A*): String = summon[ClassTag[A]].runtimeClass.getName
  def main(args: Array[String]): Unit = println(choose(new X, new Y))
}
