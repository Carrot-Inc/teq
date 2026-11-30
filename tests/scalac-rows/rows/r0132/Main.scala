import scala.language.strictEquality
class Box[A]
object Box { given derived$CanEqual: CanEqual[Box[Int], Box[Int]] = CanEqual.derived }
object Main { def main(args: Array[String]): Unit = println(new Box[String] == new Box[String]) }
