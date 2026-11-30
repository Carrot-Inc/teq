trait Serializable; class A extends Serializable { private def readObject(): Int = 1 }; object Main { def main(args: Array[String]): Unit = println("ok") }
