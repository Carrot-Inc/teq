package valuenestedgeneric

object Use:
  def main(args: Array[String]): Unit =
    println(Api.keep(new Box(new Inner(8))).value.n)
