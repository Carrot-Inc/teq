package fixtures.trait_top_val

object Counter { val held: Stock.m.type = Stock.m }
object Shelf { println("shelf-init"); val size = 3 }
trait Contents { println("trait-init"); val m: Shelf.type = Shelf }
object Stock extends Contents { println("stock-init") }
