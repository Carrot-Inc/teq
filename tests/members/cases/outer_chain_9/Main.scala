class Outer[A] {
class L0 {
class L1 {
class L2 {
class L3 {
class L4 {
class L5 {
class L6 {
class L7 {
class L8 {
def read(a: A): A = a
}
}
}
}
}
}
}
}
}
}
def test(o: Outer[String])(x: o.L0#L1#L2#L3#L4#L5#L6#L7#L8): String = x.read("ok")
