// teq: --source 3.8 --threads 2
// With two workers typing, a comprehension's trailing inline `map` is dropped as dotty's DropForMap drops it.
// Listed failing (tests/pending: cases, interp, jvm, stdlib) until the mark crosses the merge.
class IBox(val v: Int):
  inline def map(f: Int => Int): IBox = { println("inline map"); IBox(f(this.v)) }
  def flatMap(f: Int => IBox): IBox = f(v)

def box(i: Int): IBox = IBox(i)

@main def run(): Unit =
  val r = for a <- IBox(1); b <- box(2) yield b
  println(r.v)
