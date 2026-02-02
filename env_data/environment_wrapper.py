# env_data/environment_wrapper.py
import gymnasium as gym
import json
from pathlib import Path

def create_environment():
    """
    Create hidden environment based on configuration.
    Student must NOT know the environment name.
    """
    # Load environment config
    config_path = Path(__file__).parent / "env_config.json"
    try:
        with open(config_path) as f:
            config = json.load(f)
        env_name = config["env_name"]
    except (FileNotFoundError, KeyError):
        # Fallback to default
        env_name = "MountainCarContinuous-v0"
    
    env = gym.make(env_name)
    return OfflineRLEnvironment(env)


class OfflineRLEnvironment:
    """
    Wrapper that provides limited access to the hidden environment.
    Students can only use: reset(), step(), get_stats(), action_space
    """
    def __init__(self, env):
        self.env = env
        self.steps_remaining = 20000
        self._reset_count = 0

    @property
    def action_space(self):
        """Provide access to action space for sampling."""
        return self.env.action_space
    
    @property
    def observation_space(self):
        """Provide access to observation space for reference."""
        return self.env.observation_space

    def reset(self):
        """Reset environment and return initial observation."""
        self._reset_count += 1
        obs, _ = self.env.reset()
        return obs

    def step(self, action):
        """Take a step in the environment."""
        if self.steps_remaining <= 0:
            raise RuntimeError("Out of steps - step budget exhausted")
        self.steps_remaining -= 1
        return self.env.step(action)

    def get_stats(self):
        """Get environment statistics for monitoring."""
        return {
            "steps_remaining": self.steps_remaining,
            "total_resets": self._reset_count,
            "steps_used": 20000 - self.steps_remaining
        }
    
    def close(self):
        """Close the underlying environment."""
        if hasattr(self.env, 'close'):
            self.env.close()