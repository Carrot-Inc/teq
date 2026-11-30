package fixtures.trait_nested_default

object Counter { def read(x: Outer.Stock.m.type = Outer.Stock.m): Int = x.size }
object Shelf { println("shelf-init"); val size = 3 }
trait Contents { println("trait-init"); val m: Shelf.type = Shelf }
object Outer { object Stock extends Contents { println("stock-init") } }
