package fixtures.trait_top_default

object Counter { def read(x: Stock.m.type = Stock.m): Int = x.size }
object Shelf { println("shelf-init"); val size = 3 }
trait Contents { println("trait-init"); val m: Shelf.type = Shelf }
object Stock extends Contents { println("stock-init") }
