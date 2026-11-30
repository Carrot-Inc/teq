package fixtures.virtual_read

class Parent { val early: Int = read(); def read(): Int = 0 }
class Child extends Parent { val n: Int = 7; override def read(): Int = n }
