package tfc

import scala.compiletime.summonFrom
import tfa.*

inline def tagOf[T](t: T): String = summonFrom {
  case _: (T <:< Tag) => "Tag kept"
  case _ => "Tag dropped"
}

def pick(c: Boolean) = if c then new A else new B

@main def client(): Unit =
  println(tagOf(pick(true)))
