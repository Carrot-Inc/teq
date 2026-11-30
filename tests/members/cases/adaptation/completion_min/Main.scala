object Shelf
object Consumer { given Int = 1; def result: Producer.path.type = Shelf }
object Producer { def path(using Int): Shelf.type = Shelf }
