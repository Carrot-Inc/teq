package fd
class IBox(val v: Int):
  inline def map(f: Int => Int): IBox = make(this.v, f)
  def flatMap(f: Int => IBox): IBox = f(v)

inline def make(value: Int, f: Int => Int): IBox =
  println("map ran")
  IBox(f(value))

inline def makeOf(b: IBox, f: Int => Int): IBox =
  println("map ran")
  IBox(f(b.v))

def box(i: Int): IBox =
  println("box")
  IBox(i)

@main def run(): Unit =
  val r = for a <- IBox(1); b <- IBox(2) yield b
  println(r.v)
