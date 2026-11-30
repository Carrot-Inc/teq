// observe jvm pcal_67.Main
package pcal_67
import scala.reflect.ClassTag
object O { opaque type Id[A] = A }
object Main { def main(args: Array[String]): Unit = println(summon[ClassTag[O.Id[Int]]].runtimeClass.getName) }
