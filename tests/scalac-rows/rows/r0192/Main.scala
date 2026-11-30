object Main { def f = { val ignored: Object = new Object { def hidden: Int = 1 }; new Object { def visible: Int = 1 } }; def main(args: Array[String]): Unit = println("ok") }
