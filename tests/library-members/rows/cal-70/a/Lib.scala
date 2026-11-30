package fieldaccess

object Container:
  enum Colour:
    case Blue

class Fields
object Fields:
  @scala.annotation.static val fixed: Fields = new Fields
  @scala.annotation.static def factory: Fields = fixed
