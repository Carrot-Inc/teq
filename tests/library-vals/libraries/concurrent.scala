package fixtures.concurrent

object Stock { val ready = scala.concurrent.Future.unit; def touch(): Unit = () }
