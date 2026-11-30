trait Text extends Any:
  def text: String = toString
class Label(val number: Int) extends AnyVal with Text:
  override def toString(): String = "Label.toString"

@main def probe(): Unit = println(new Label(5).text)
