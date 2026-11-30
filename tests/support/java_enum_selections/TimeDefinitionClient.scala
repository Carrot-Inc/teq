import java.time.zone.ZoneOffsetTransitionRule.TimeDefinition

object TimeDefinitionClient:
  def at(i: Int): TimeDefinition = TimeDefinition.values.apply(i)
  def named(s: String): TimeDefinition = TimeDefinition.valueOf(s)
  def utc: TimeDefinition = TimeDefinition.UTC
