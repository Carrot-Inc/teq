// observe check
package ps54_21_more
def take[A](f: [T] => List[A] => T): Unit = ()
def use = take([T] => (xs: Vector[String]) => throw new Exception)
