// A program that says it is running, then waits for a byte of input before it ends
// (tests/support/inherited_signals.py).
@main def ready(): Unit =
  println("ready")
  System.in.read()
  println("survived")
