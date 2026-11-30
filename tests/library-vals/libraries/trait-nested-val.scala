package fixtures.trait_nested_val

object Counter { val held: Outer.Stock.m.type = Outer.Stock.m }
object Shelf { println("shelf-init"); val size = 3 }
trait Contents { println("trait-init"); val m: Shelf.type = Shelf }
object Outer { object Stock extends Contents { println("stock-init") } }
