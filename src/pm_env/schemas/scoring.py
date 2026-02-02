from dataclasses import dataclass

# Add more if necessary
MetadataType = str

type Score = float
type Metadata = dict[str, MetadataType]
type ContinueTask = bool


@dataclass(frozen=True)
class Scoring:
    score: Score
    metadata: Metadata
    continue_task: ContinueTask
