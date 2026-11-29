package s3
trait L { def f(x: Int): String = "L" }
trait R extends L { override def f(x: Int): String = "R" }
trait Diamond extends L with R { def go: String = super.f(1) }
