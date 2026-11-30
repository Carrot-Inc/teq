package fd
class GBox[A](val v: A):
  inline def map[B](f: A => B): GBox[B] = gmake(v, f)
  def flatMap[B](f: A => GBox[B]): GBox[B] = f(v)

inline def gmake[A, B](value: A, f: A => B): GBox[B] =
  println("map ran")
  GBox(f(value))

def gbox(): GBox[Unit] =
  println("box")
  GBox(())

@main def run(): Unit =
  val s = GBox(())
  val r = for _ <- s yield ()
  r.v match { case () => println("unit") }
