package fixtures.trait_top_inline

object Counter { inline def read: Int = Stock.m.size }
object Shelf { println("shelf-init"); val size = 3 }
trait Contents { println("trait-init"); val m: Shelf.type = Shelf }
object Stock extends Contents { println("stock-init") }
