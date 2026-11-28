case class Record(number: Int, value: Any)

object Main:
  def main(args: Array[String]): Unit =
    println(Record(3, "three").hashCode)
