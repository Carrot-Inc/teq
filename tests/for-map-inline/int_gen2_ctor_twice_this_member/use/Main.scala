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
  val r = for a <- IBox(1); b <- IBox(2) yield b
  println(r.v)
