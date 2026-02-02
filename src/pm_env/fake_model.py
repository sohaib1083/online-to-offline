import json
from collections.abc import AsyncGenerator

from pm_env.evaluation_runner import EvaluationRunner
from pm_env.schemas.chat import ChatCompletionMessageToolCall, Function, Message
from pm_env.schemas.transcript import Event, MessageAddedEvent

# Add any messages you want the model to produce.
# The evaluation runner assumes that the model keeps working on a task step
# until a message does not contain a tool call, so make sure to always add a
# message without tool calls to the end of each step.
messages: list[Message] = [
    # Offline RL Dataset Creation Task
    Message(
        role="assistant",
        content="I'll implement a dataset creation function that uses exploration strategies to collect diverse experience from the hidden environment.",
        tool_calls=[
            ChatCompletionMessageToolCall(
                id="tool_call_1",
                type="function",
                function=Function(
                    name="bash",
                    arguments=json.dumps(
                        {
                            "command": 'cat > dataset_creator.py << \'EOF\'\nimport numpy as np\n\ndef create_dataset(env, max_steps):\n    """\n    Create dataset using epsilon-greedy exploration with action noise.\n    """\n    transitions = []\n    obs = env.reset()\n    \n    # Simple exploration strategy: random + noise\n    for step in range(min(max_steps, 1500)):\n        # Add some exploration noise\n        if np.random.random() < 0.3:  # 30% random\n            action = env.action_space.sample()\n        else:\n            # Bias towards exploring different force directions\n            if step % 3 == 0:\n                action = np.array([1.0])  # Max positive force\n            elif step % 3 == 1:\n                action = np.array([-1.0])  # Max negative force\n            else:\n                action = env.action_space.sample()\n        \n        next_obs, reward, terminated, truncated, info = env.step(action)\n        transitions.append((obs.copy(), action.copy(), reward, next_obs.copy()))\n        \n        if terminated or truncated:\n            obs = env.reset()\n        else:\n            obs = next_obs\n            \n        # Check budget\n        if env.get_stats()[\'steps_remaining\'] <= 0:\n            break\n    \n    return transitions\nEOF'
                        }
                    ),
                ),
            )
        ],
    ),
    Message(
        role="assistant",
        content="I've created a dataset creator that uses epsilon-greedy exploration with systematic force directions. This should provide good state coverage for the Mountain Car environment.",
        tool_calls=[
            ChatCompletionMessageToolCall(
                id="tool_call_2",
                type="function",
                function=Function(
                    name="submit_answers",
                    arguments=json.dumps({"dataset_creator": "dataset_creator.py"}),
                ),
            )
        ],
    ),
    Message(
        role="assistant", content="Dataset creation strategy implemented successfully!"
    ),
]


def setup_fake_model(evaluation_runner: EvaluationRunner):
    evaluation_runner._collect_model_response = send_messages()  # pyright: ignore[reportPrivateUsage]


def send_messages():
    i_message = 0

    async def send_message() -> AsyncGenerator[Event]:
        nonlocal i_message
        if i_message >= len(messages):
            raise RuntimeError("Not enough messages defined for fake model.")

        yield MessageAddedEvent(message=messages[i_message])
        i_message += 1

    return send_message
