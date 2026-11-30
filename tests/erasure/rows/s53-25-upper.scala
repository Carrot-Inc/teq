// observe jvm ptag_upper.Main
package ptag_upper
import scala.reflect.ClassTag
object Main {
  def element[T: ClassTag](f: T => Int): Array[T] = new Array[T](0)
  def id[A](a: A): A = a
  def main(args: Array[String]): Unit = println(id(element((i: Int) => i)).getClass.getName)
}
