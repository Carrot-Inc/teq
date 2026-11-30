// observe check
package ps54_21
def take[A](f: [T] => List[A] => T): A = throw new Exception
def use: String = take([T] => (xs: List[String]) => throw new Exception)
