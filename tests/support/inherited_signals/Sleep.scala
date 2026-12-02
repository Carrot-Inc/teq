// A program that waits, ended by a signal (tests/support/inherited_signals.py).
@main def sleeper(): Unit =
  println("ready")
  Thread.sleep(60000)
  println("survived")
