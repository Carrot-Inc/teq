package fixtures.trait_path_def

object Counter { def held: Holder.inner.m.type = Holder.inner.m }
object Shelf { println("shelf-init"); val size = 3 }
trait Contents { println("trait-init"); val m: Shelf.type = Shelf }
class Inner extends Contents { println("stock-init") }
object Holder { println("holder-init"); val inner = new Inner }
