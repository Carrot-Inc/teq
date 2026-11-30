object Main:
 def list(x: Tuple) = x.toList
 def value = list((1, "x"))
 def main(args: Array[String]): Unit =
  println(value)
  println(A.value)
  println(B.value)
  println(C.value)
