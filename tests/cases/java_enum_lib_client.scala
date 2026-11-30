// jars: java-enum-lib
import colors.Color

object Main:
  def main(args: Array[String]): Unit =
    for c <- Color.values do
      println(c.ordinal)
      println(c.name)
    println(Color.values.toList)
    println(Color.Red.compareTo(Color.Blue))
