// observe js ps39_1.Main
package ps39_1
import scala.reflect.ClassTag
trait A { type T; given tag: ClassTag[T]; def make = new Array[T](1) }
class B extends A { type T = Int; given tag: ClassTag[Int] = ClassTag.Int }
object Main { def main(args: Array[String]): Unit = println(new B().make(0)) }
