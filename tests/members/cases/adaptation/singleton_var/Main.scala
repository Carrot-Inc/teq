object Shelf
object Producer { var path: Shelf.type = Shelf }
object Consumer { def result: Producer.path.type = Shelf }
