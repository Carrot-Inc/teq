object Shelf
object Producer { def path(): Shelf.type = Shelf }
object Consumer { def result: Producer.path.type = Shelf }
