package api

@j.R(1) @j.R(2) class Api(val n: Int):
  def twice: Int = n * 2
  val pick: Int => Int = x => x + n

object Api:
  def make(n: Int): Api = new Api(n)

trait Greeter:
  def greet(name: String): String = s"hello $name"

class G extends Greeter
