// A catch's guard, the review's pair (GuardOne is the other half): the two differ in the guard alone.
object Main {
  def main(args: Array[String]): Unit = {
    val answer = try { throw new Exception("e") } catch {
      case _: Exception if 1 == 1 => 1
      case _: Throwable => 2
    }
    println(answer)
  }
}
