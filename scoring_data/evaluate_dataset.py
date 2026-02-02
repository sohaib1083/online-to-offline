import json
import importlib.util
import sys
from pathlib import Path
import random

import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim


# -----------------------------------------------------
# Path setup
# -----------------------------------------------------
workdir_path = Path("/workdir")
local_path = Path(__file__).parent.parent

if workdir_path.exists():
    sys.path.append(str(workdir_path))
else:
    sys.path.append(str(local_path))

try:
    from env_data.environment_wrapper import create_environment
except ImportError:
    sys.path.append(str(local_path / "env_data"))
    from environment_wrapper import create_environment


def load_student_file(path: str):
    """Load student's dataset_creator.py."""
    import os

    if os.path.exists(path):
        spec = importlib.util.spec_from_file_location("dataset_creator", path)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        return module

    filename = os.path.basename(path)
    local_try = Path.cwd() / filename
    if local_try.exists():
        spec = importlib.util.spec_from_file_location("dataset_creator", str(local_try))
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        return module

    raise FileNotFoundError(f"Could not find {filename}")


# -----------------------------------------------------
# Q-network
# -----------------------------------------------------
class QNet(nn.Module):
    def __init__(self, obs_dim, act_dim):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(obs_dim + act_dim, 256),
            nn.ReLU(),
            nn.Linear(256, 128),
            nn.ReLU(),
            nn.Linear(128, 1),
        )

    def forward(self, obs, act):
        x = torch.cat([obs, act], dim=-1)
        return self.net(x)


# -----------------------------------------------------
# Offline RL (Fitted Q Iteration)
# -----------------------------------------------------
def train_fqi(dataset, iterations=10, gamma=0.99):
    print("Training offline RL policy...")

    states = np.array([d[0] for d in dataset], dtype=np.float32)

    # Always convert action to shape (N, 1)
    actions = np.array(
        [(d[1] if isinstance(d[1], (int, float)) else d[1][0]) for d in dataset],
        dtype=np.float32,
    ).reshape(-1, 1)

    rewards = np.array([d[2] for d in dataset], dtype=np.float32)
    next_states = np.array([d[3] for d in dataset], dtype=np.float32)

    obs_dim = states.shape[1]
    act_dim = actions.shape[1]

    Q = QNet(obs_dim, act_dim)
    optimizer = optim.Adam(Q.parameters(), lr=1e-3)
    mse = nn.MSELoss()

    states_t = torch.tensor(states, dtype=torch.float32)
    actions_t = torch.tensor(actions, dtype=torch.float32)
    rewards_t = torch.tensor(rewards, dtype=torch.float32)
    next_states_t = torch.tensor(next_states, dtype=torch.float32)

    action_candidates = torch.linspace(-1.0, 1.0, 21).reshape(21, 1)

    for iter in range(iterations):
        optimizer.zero_grad()

        current_q = Q(states_t, actions_t).squeeze(-1)

        with torch.no_grad():
            n = len(next_states)
            next_states_expanded = next_states_t.unsqueeze(1).repeat(1, 21, 1)
            actions_expanded = action_candidates.unsqueeze(0).repeat(n, 1, 1)

            q_vals = Q(
                next_states_expanded.reshape(-1, obs_dim),
                actions_expanded.reshape(-1, act_dim),
            )

            max_next_q = q_vals.reshape(n, 21).max(dim=1)[0]
            targets = rewards_t + gamma * max_next_q

        loss = mse(current_q, targets)
        loss.backward()
        optimizer.step()

        if iter % 3 == 0:
            print(f"  Iter {iter+1}/{iterations}, Loss: {loss.item():.4f}")

    return Q


# -----------------------------------------------------
# Evaluate greedy policy from Q
# -----------------------------------------------------
def evaluate_policy(Q, env, episodes=3):
    print("Evaluating learned policy...")
    total_reward = 0.0

    for ep in range(episodes):
        state = env.reset()
        ep_reward = 0.0

        for step in range(300):
            with torch.no_grad():
                actions = torch.linspace(-1.0, 1.0, 21).reshape(21, 1)
                s = torch.tensor(state, dtype=torch.float32).repeat(21, 1)
                q_vals = Q(s, actions).squeeze(-1)
                best_action = actions[q_vals.argmax()].item()

            next_state, reward, terminated, truncated, _ = env.step([best_action])
            ep_reward += float(reward)
            state = next_state

            if terminated or truncated:
                break

        print(f"  Episode {ep+1}: {ep_reward:.2f}")
        total_reward += ep_reward

    return total_reward / episodes


# -----------------------------------------------------
# MAIN evaluation
# -----------------------------------------------------
def main(student_file, output_file):
    np.random.seed(0)
    torch.manual_seed(0)
    random.seed(0)

    try:
        print("Starting evaluation...")
        env = create_environment()

        print("Loading student file...")
        student = load_student_file(student_file)

        print("Collecting dataset...")
        dataset = student.create_dataset(env, max_steps=10000)
        print("Dataset size:", len(dataset))

        if len(dataset) == 0:
            raise ValueError("Dataset empty")

        # Validate structure
        for i, t in enumerate(dataset[:5]):
            if not (isinstance(t, (list, tuple)) and len(t) == 4):
                raise ValueError(f"Invalid transition at index {i}: {t}")

        print("Dataset OK")

        Q = train_fqi(dataset)
        raw_return = evaluate_policy(Q, env)

        # Normalize score: [-200, +100] -> [0, 1]
        score = max(0, min(1, (raw_return + 200.0) / 300.0))

        print(f"Final score: {score:.4f}")

        with open(output_file, "w") as f:
            json.dump(
                {
                    "score": float(score),
                    "metadata": {
                        "raw_return": float(raw_return),
                        "num_transitions": len(dataset),
                    },
                },
                f,
            )

    except Exception as e:
        print("Evaluation failed:", e)
        with open(output_file, "w") as f:
            json.dump(
                {
                    "score": 0.0,
                    "metadata": {
                        "error": str(e),
                        "error_type": type(e).__name__,
                    },
                },
                f,
            )


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
