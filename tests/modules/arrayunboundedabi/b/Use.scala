package arrayunboundedabi

object Use:
  def main(args: Array[String]): Unit =
    println(Api.keep(Array(12))(0))
