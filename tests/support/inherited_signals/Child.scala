// A program that waits, ended by a signal (tests/support/inherited_signals.py).
@main def child(): Unit =
  val p = new ProcessBuilder("sleep", "60").start()
  println("ready " + p.pid())
  p.waitFor()
  println("survived")
