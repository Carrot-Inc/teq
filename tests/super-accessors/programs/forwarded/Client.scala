import accessors.forwarded._

class S extends Suite with Checks

object Main {
  def main(args: Array[String]): Unit = println(new S().transforms.mkString(">"))
}
