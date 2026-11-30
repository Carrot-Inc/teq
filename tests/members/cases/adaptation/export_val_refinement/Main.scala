object Shelf { val n: Int = 1 }
object Stock { export Shelf.n }
def result: AnyRef { val n: Int } = Stock
