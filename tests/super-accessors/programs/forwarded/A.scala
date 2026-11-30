package accessors.forwarded

trait Transforms { def transforms: List[String] = List("Transforms") }
abstract class Suite extends Transforms
