package fixtures.trait_top_def

object Counter { def held: Stock.m.type = Stock.m }
object Shelf { println("shelf-init"); val size = 3 }
trait Contents { println("trait-init"); val m: Shelf.type = Shelf }
object Stock extends Contents { println("stock-init") }
