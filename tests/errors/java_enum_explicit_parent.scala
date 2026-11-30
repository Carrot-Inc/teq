enum P extends java.lang.Enum[P]("x", 0):
  case A

// expect: 1:16: error: the constructor of java.lang.Enum cannot be called explicitly
// expect: 1 error found
