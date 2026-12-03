//> using options -source:3.3
// The source version reaches both compilers: under 3.3 the more specific given wins (B's), from 3.6 on the more
// general one (A's); the suite's check that the runner's --source reaches teq (README.md, rule 4).
trait A
class B extends A
object Main {
  given a: A = new A {}
  given b: B = new B
  val y = summon[A]
  def main(args: Array[String]): Unit = println(y eq b)
}
