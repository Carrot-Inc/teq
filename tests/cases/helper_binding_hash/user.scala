package scala.runtime

def anyHash(value: Any): Int =
  println("user anyHash")
  0

def mix(hash: Int, data: Int): Int =
  println("user mix")
  0

def finalizeHash(hash: Int, length: Int): Int =
  println("user finalizeHash")
  0
