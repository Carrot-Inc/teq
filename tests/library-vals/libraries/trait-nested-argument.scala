package fixtures.trait_nested_argument

object Counter { def take(x: Outer.Stock.m.type): Int = x.size; def read: Int = take(Outer.Stock.m) }
object Shelf { println("shelf-init"); val size = 3 }
trait Contents { println("trait-init"); val m: Shelf.type = Shelf }
object Outer { object Stock extends Contents { println("stock-init") } }
