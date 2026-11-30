package fixtures.trait_path_default

object Counter { def read(x: Holder.inner.m.type = Holder.inner.m): Int = x.size }
object Shelf { println("shelf-init"); val size = 3 }
trait Contents { println("trait-init"); val m: Shelf.type = Shelf }
class Inner extends Contents { println("stock-init") }
object Holder { println("holder-init"); val inner = new Inner }
