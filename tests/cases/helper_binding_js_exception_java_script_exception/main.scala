object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.js.JavaScriptException
    catch case _: lookalike.js.JavaScriptException => println(7)
