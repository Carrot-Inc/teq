class Outer:
  enum Nested extends java.lang.Enum[Nested]:
    case A

// expect: 2:8: error: An enum extending java.lang.Enum must be declared in a static scope
// expect: 1 error found
