package fixtures.literal_control

trait Reader { def value: Int }
object Stock extends Reader {
  val unused: Int = 1234567
  val value: Int = 17
  lazy val later: Int = { println("lazy"); 99 }
}
