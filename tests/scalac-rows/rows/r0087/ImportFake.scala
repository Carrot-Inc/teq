import scala.scalajs.js
import scala.scalajs.js.annotation.*
object Fake { val Namespace: String = "member" }
@js.native @JSImport("module", Fake.Namespace) object Facade extends js.Object
object Main { def main(args: Array[String]): Unit = println(7) }
