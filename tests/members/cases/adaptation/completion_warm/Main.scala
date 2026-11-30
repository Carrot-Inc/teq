object Shelf
object Consumer { given Int = 1; val warm = Producer.path; def result: Producer.path.type = Shelf }
object Producer { def path(using Int): Shelf.type = Shelf }
