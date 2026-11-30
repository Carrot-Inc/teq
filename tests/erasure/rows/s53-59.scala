// observe jvm ps53_59.Main
package ps53_59
import scala.reflect.ClassTag
class X extends scala.caps.Pure
class Y extends scala.caps.Pure
object Main { def main(args: Array[String]): Unit = println(summon[ClassTag[X | Y]].runtimeClass.getName) }
