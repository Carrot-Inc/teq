package fieldaccess

object Use:
  def scalaCase: AnyRef = Container.Colour.Blue
  def javaCase: AnyRef = java.lang.Thread.State.NEW
  def field: Fields = Fields.fixed
  def method: Fields = Fields.factory
