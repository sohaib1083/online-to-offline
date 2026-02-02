from pm_env.schemas.transcript import ScoringEvent
from pm_env.web.dashboard.markdown_utils import add_code_block_to_markdown


def convert_scoring_event_to_markdown(event: ScoringEvent):
    scoring = event.scoring
    icon = "✔️" if scoring.continue_task else "❌"
    markdown = f"#### {icon} Scoring"

    markdown += f"\nScore: {scoring.score}\n\n"

    for key in scoring.metadata:
        metadata = scoring.metadata[key]
        markdown += add_code_block_to_markdown(f"{key}: {metadata}")
        markdown += "\n\n"

    return markdown
