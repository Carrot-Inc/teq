// Tuple and extractor definitions bind values in method bodies and a for-comprehension alias.
object Main:
  def pair(): (Int, Int) = (1, 2)
  def product(): (Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int) = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23)
  def tuple(): Int =
    val (a, b) = pair()
    a + b
  def general(): Long =
    val Some(n) = Some({ val i = pair()._1; i.toLong })
    n + 1L
  def xxl(): Int =
    val (a, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, z) = product()
    a + z
  def simple(): Int =
    val (a, b): (Int, Int) = (pair()._1, 2)
    a + b
  def ascribed(): Int =
    val (a, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, z): (Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int) = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23)
    a + z
  def aliases(): Unit =
    for k <- List(1); Some(v) = Some(k.toLong) do println(v)
  def main(args: Array[String]): Unit =
    println(tuple())
    println(general())
    println(xxl())
    println(simple())
    println(ascribed())
    aliases()
