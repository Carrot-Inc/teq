package fixtures.trait_nested_inline

object Counter { inline def read: Int = Outer.Stock.m.size }
object Shelf { println("shelf-init"); val size = 3 }
trait Contents { println("trait-init"); val m: Shelf.type = Shelf }
object Outer { object Stock extends Contents { println("stock-init") } }
