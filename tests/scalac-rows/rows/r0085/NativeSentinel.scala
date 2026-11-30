import scala.scalajs.js
import scala.scalajs.js.annotation.*
object Fake { def native: Int = 42 }
@js.native trait Facade extends js.Object { def value: Int = Fake.native }
object Main { def main(args: Array[String]): Unit = println(7) }
