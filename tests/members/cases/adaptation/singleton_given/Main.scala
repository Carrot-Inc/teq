object Shelf
object Producer { given path: Shelf.type = Shelf }
object Consumer { def result: Producer.path.type = Shelf }
