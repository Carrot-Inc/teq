package p
object Types { type T = String }
trait Parent { export Types.{T as Label} }
object Extra { type U = Int }
class Exports extends Parent { export Extra.U }
