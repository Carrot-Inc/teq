final class Monitor

def indefinite(lock: Monitor): Unit = lock.wait()
def millis(lock: Monitor): Unit = lock.wait(1L)
def nanos(lock: Monitor): Unit = lock.wait(1L, 1)

@main def probe(): Unit =
  val lock = new Monitor
  lock.synchronized {
    millis(lock)
    nanos(lock)
    lock.notify()
    lock.notifyAll()
  }
  println("notified")
