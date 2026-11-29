package valuearrayabi

object Use:
  def main(args: Array[String]): Unit =
    println(Api.keep(Array(new Meter(11)))(0).n)
