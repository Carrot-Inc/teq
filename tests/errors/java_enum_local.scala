object Main:
  def run(): Unit =
    enum Local extends java.lang.Enum[Local]:
      case A

// expect: 3:10: error: An enum extending java.lang.Enum must be declared in a static scope
// expect: 1 error found
