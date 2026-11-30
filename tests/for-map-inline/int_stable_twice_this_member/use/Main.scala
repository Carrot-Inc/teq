package fd
class IBox(val v: Int):
  inline def map(f: Int => Int): IBox =
    println("map ran")
    IBox(f(this.v) + this.v - this.v)
  def flatMap(f: Int => IBox): IBox = f(v)

def box(i: Int): IBox =
  println("box")
  IBox(i)

@main def run(): Unit =
  val s = IBox(2)
  val r = for x <- s yield x
  println(r.v)
