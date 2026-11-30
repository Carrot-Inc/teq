import accessors.twice._

class Mid extends Base { override def f: String = "Mid>" + super.f }
class Both extends Mid with Twice

object Main {
  def main(args: Array[String]): Unit = {
    println(new Both().f)
  }
}
