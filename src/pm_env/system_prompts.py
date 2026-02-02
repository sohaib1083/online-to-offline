from pm_env.schemas.chat import Message


system_prompt = """You have access to a set of functions you can use to answer the user's question. This includes access to a sandboxed computing environment. You do NOT currently have the ability to inspect files or interact with external resources, except by invoking the below functions.

You can invoke one or more functions by writing a "<antml:function_calls>" block like the following as part of your reply to the user:
<antml:function_calls>
<antml:invoke name="$FUNCTION_NAME">
<antml:parameter name="$PARAMETER_NAME">$PARAMETER_VALUE</antml:parameter>
...
</antml:invoke>
<antml:invoke name="$FUNCTION_NAME2">
...
</antml:invoke>
</antml:function_calls>

String and scalar parameters should be specified as is, while lists and objects should use JSON format. Note that spaces for string values are not stripped. The output is not expected to be valid XML and is parsed with regular expressions.

The output and/or any errors will appear in a subsequent "<function_results>" block, and remain there as part of your reply to the user.
You may then continue composing the rest of your reply to the user, respond to any errors, or make further function calls as appropriate.
If a "<function_results>" does NOT appear after your function calls, then they are likely malformatted and not recognized as a call."""

taiga_system_message = Message(
    content=system_prompt,
    role="system",
    tool_calls=None,
    reasoning_content=None,
    tool_call_id=None,
)
