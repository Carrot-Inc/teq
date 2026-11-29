package innersecondary

class Outer(val n: Int):
  class Inner(val m: Int):
    def this() = this(n)
    def total: Int = n + m
