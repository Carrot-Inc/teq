package fd
class GBox[A](val v: A):
  inline def map[B](f: A => B): GBox[B] =
    println("map ran")
    this.asInstanceOf[GBox[B]]
  def flatMap[B](f: A => GBox[B]): GBox[B] = f(v)

def gbox(): GBox[Unit] =
  println("box")
  GBox(())

@main def run(): Unit =
  val r = for _ <- GBox(()) yield ()
  r.v match { case () => println("unit") }
