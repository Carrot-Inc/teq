// Cross-kind lookup compares a boxed Int key with Long, Double and Char keys.
// On JavaScript Char is a string and lean Map stores Long keys as bigints.
object universal_equality_map_keys:
  def main(args: Array[String]): Unit =
    val m = Map[Any, Int](65 -> 1)
    println("Long/lookup " + m.get(65L))
    println("Double/lookup " + m.get(65.0))
    println("Char/lookup " + m.get('A'))
