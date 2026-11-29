package valuegenericabi

object Use:
  def main(args: Array[String]): Unit =
    println(Api.add(new Box(6)).value)
    println(Api.keep(new Box("generic")).value)
