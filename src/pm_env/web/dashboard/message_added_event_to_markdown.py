from pm_env.schemas.transcript import MessageAddedEvent


def convert_message_added_event_to_markdown(event: MessageAddedEvent):
    markdown = ""

    match event.message.role:
        case "user":
            markdown += "#### 📋 Instructions\n\n"
        case "assistant":
            if event.message.content:
                markdown += "#### 🗣️\n\n"
        case "tool":
            return ""
        case _:
            markdown += f"#### {event.message.role.capitalize()}"

    if event.message.content:
        if type(event.message.content) is str:
            for line in event.message.content.split("\n"):
                markdown += f"{line}\n"
        else:
            markdown += "TODO need to process markdown for tool calls differently now that they can include images."

    return markdown
