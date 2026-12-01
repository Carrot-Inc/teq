package pc

trait H:
  val m: String
class C(val n: Int) extends K
trait R:
  def m: Int
trait Q extends R:
  def m: Int = 1
class P extends Q
class D(val n: Int) extends P with KD
