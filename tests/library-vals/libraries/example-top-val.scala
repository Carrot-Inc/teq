package fixtures.example_top_val

object Counter { def take(x: Stock.alias.type): Int = x.size; val held: Stock.alias.type = Stock.alias }
object Shelf { println("shelf-init"); val size = 3 }
object Stock { println("stock-init"); val alias = Shelf }
