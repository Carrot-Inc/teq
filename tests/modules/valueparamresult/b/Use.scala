package valueparamresult

object Use:
  def main(args: Array[String]): Unit =
    println(Api.add(new Meter(4)).n)
