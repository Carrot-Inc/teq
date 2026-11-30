object Shelf { val n = 1 }
object Producer { var path = Shelf }
object Consumer { import Producer.path.*; val result = n }
