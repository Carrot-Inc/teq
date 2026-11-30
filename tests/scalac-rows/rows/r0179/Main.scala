import scala.annotation.nowarn; object Main { def main(args: Array[String]): Unit = { val filter: "msg=unused" = "msg=unused"; @nowarn(filter) def f: Int = 1; println("ok") } }
