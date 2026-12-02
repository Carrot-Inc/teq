// A program that waits, ended by a signal (tests/support/inherited_signals.py).
@main def accept(): Unit =
  val s = new java.net.ServerSocket(0)
  println("ready")
  s.accept()
  println("survived")
