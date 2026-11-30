package fixtures.trait_top_argument

object Counter { def take(x: Stock.m.type): Int = x.size; def read: Int = take(Stock.m) }
object Shelf { println("shelf-init"); val size = 3 }
trait Contents { println("trait-init"); val m: Shelf.type = Shelf }
object Stock extends Contents { println("stock-init") }
