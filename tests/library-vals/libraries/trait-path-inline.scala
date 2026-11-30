package fixtures.trait_path_inline

object Counter { inline def read: Int = Holder.inner.m.size }
object Shelf { println("shelf-init"); val size = 3 }
trait Contents { println("trait-init"); val m: Shelf.type = Shelf }
class Inner extends Contents { println("stock-init") }
object Holder { println("holder-init"); val inner = new Inner }
