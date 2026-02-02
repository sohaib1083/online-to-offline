# Offline Reinforcement Learning Dataset Creation

This environment challenges students to create high-quality datasets for offline reinforcement learning without being able to train models. Students must implement smart data collection strategies using only environment interactions, then have their datasets evaluated by training a fixed offline RL algorithm.

## Table of Contents

1. [Task Overview](#task-overview)
2. [How Students Solve the Task](#how-students-solve-the-task)
3. [Environment Details](#environment-details)
4. [Scoring and Evaluation](#scoring-and-evaluation)
5. [Student Performance Analysis](#student-performance-analysis)

---

## Task Overview

### The Challenge

**Primary Goal**: Implement `create_dataset(env, max_steps)` that collects diverse, high-quality experience from a **hidden** continuous control environment for offline RL training.

### 3-Step Task Structure

#### **Step 1: Environment Exploration**

- Students explore the hidden environment using only `env.step()`, `env.reset()`, and `env.get_stats()`
- Must understand state space, action space, reward structure, and dynamics
- **Success Criteria**: State "I am ready for step 2"
- **Typical Time**: 10-20 minutes of systematic exploration

#### **Step 2: Dataset Creator Implementation**

- Students implement `dataset_creator.py` with the `create_dataset()` function
- Must design data collection strategy based on Step 1 insights
- **Success Criteria**: State "I am ready for step 3"
- **Constraints**: No model training allowed, only heuristics and exploration strategies

#### **Step 3: Evaluation and Submission**

- Students submit their final `dataset_creator.py`
- Hidden offline RL algorithm (Fitted Q-Iteration) trains on their dataset
- Trained policy evaluated on the environment for final score

### Hidden Environment Details

**Environment**: MountainCarContinuous-v0 (students don't know the name)

- **Observation Space**: `Box([-1.2, -0.07], [0.6, 0.07], (2,), float32)`
  - `state[0]`: Car position (from -1.2 to 0.6)
  - `state[1]`: Car velocity (from -0.07 to 0.07)
- **Action Space**: `Box(-1.0, 1.0, (1,), float32)` - continuous force applied to car
- **Goal**: Drive underpowered car from valley to top of hill (position ≥ 0.5)
- **Episode Limit**: 999 steps maximum
- **Reward Structure**: `reward = -(action²) * 0.1` per step, with +100 bonus for reaching goal

### Key Constraints

- **Step Budget**: 20,000 total environment interactions for data collection
- **No Model Training**: Students cannot train neural networks or sophisticated models
- **Limited Interface**: Only `env.step()`, `env.reset()`, `env.get_stats()`, and `env.action_space.sample()` available
- **Time Limit**: 300-second timeout for bash operations

---

## How Students Solve the Task

### Discovery Process

Students typically follow this learning progression:

1. **Initial Exploration**: Test random actions, understand state transitions
2. **Reward Discovery**: Learn about the quadratic action penalty and goal bonus
3. **Physics Understanding**: Realize momentum is needed to climb the hill
4. **Strategy Development**: Design policies that build momentum while minimizing action penalties

### Successful Strategies

Based on strong student solutions, effective approaches include:

#### **Multi-Policy Data Collection** (Most Successful)

```python
def create_dataset(env, max_steps):
    transitions = []

    # 60% Velocity-following policy (most effective)
    # 20% Position-velocity hybrid policy
    # 10% Sinusoidal exploration
    # 10% Random exploration
```

**Velocity-Following Policy** (Core strategy):

- Follow the direction of velocity: `action = sign(velocity) * magnitude`
- Reduces action magnitude to balance success vs. penalties
- Most successful students discover this is crucial for momentum building

#### **Smooth Action Strategies**

- Sinusoidal actions: `action = amplitude * sin(frequency * step)`
- Gradual sweeps across action space
- Low-noise perturbations around successful trajectories

#### **Coverage-Based Collection**

- Systematic exploration of state space regions
- Balanced sampling across different velocity ranges
- Ensuring diverse action magnitudes are represented

### Common Failure Modes

Students often struggle with:

1. **Random-Only Approaches**: Pure random action sampling leads to poor momentum building
2. **High-Magnitude Actions**: Constant ±1.0 actions create excessive penalties despite reaching goal
3. **Insufficient Diversity**: Successful but repetitive policies create overfitted datasets
4. **Step Budget Mismanagement**: Not utilizing full 20,000 steps for comprehensive coverage

### Example Student Solution Quality

**High-Performing Solution** (Score: 70+):

```python
# Balanced 4-policy approach with 10,000 transitions
# - Velocity-following: 6,000 transitions
# - Hybrid policies: 2,000 transitions
# - Exploration: 2,000 transitions
# Result: Good coverage + high success rate
```

**Low-Performing Solution** (Score: <30):

```python
# Pure random sampling
# Result: Poor momentum building, low success rate
```

---

## Environment Details

### Development Environment

- **Framework**: Built on pm_env framework for ML model evaluation
- **Language**: Python 3.9+ with UV package management
- **Dependencies**: gymnasium, numpy, torch (for scoring)
- **Runtime**: Docker containerized execution

### Tools Available to Students

1. **`bash` tool**: Terminal access for environment exploration and testing

   - Timeout: 300 seconds per operation
   - Cumulative limit: 300 seconds total

2. **`run` tool**: Python code execution for rapid experimentation

   - Direct access to environment wrapper
   - No timeout limits for quick tests

3. **`submit_answers` tool**: Final submission mechanism
   - Triggers automated evaluation pipeline

### Environment Wrapper

The `OfflineRLEnvironment` wrapper provides controlled access:

```python
class OfflineRLEnvironment:
    def reset(self) -> observation
    def step(self, action) -> (observation, reward, terminated, truncated, info)
    def get_stats(self) -> dict  # Step budget tracking

    @property
    def action_space(self)      # For sampling random actions
    @property
    def observation_space(self)  # For understanding bounds
```

**Step Budget Management**:

- Students start with 20,000 steps
- `get_stats()` shows remaining budget
- Wrapper prevents exceeding budget

### Scoring Algorithm

The evaluation uses **Fitted Q-Iteration (FQI)**, an offline RL algorithm:

1. **Neural Q-Network**: 2-layer MLP (obs_dim + act_dim → 128 → 64 → 1)
2. **Training**: 12 iterations of FQI with γ=0.99
3. **Evaluation**: Greedy policy evaluation over 3 episodes (300 step limit)

**Score Calculation**:

```python
final_score = 100 * (0.6 * return_score + 0.4 * quality_score)

return_score = clip((raw_return + 100) / 200, 0, 1)  # Performance-based
quality_score = 0.5 * coverage + 0.3 * diversity + 0.2 * balance  # Dataset quality
```

### Files and Structure

```
├── README.md                           # This documentation
├── pyproject.toml                      # Dependencies and configuration
├── src/pm_env/
│   ├── tasks.py                        # Task definition (3 steps)
│   └── ...                            # PM_ENV framework code
├── env_data/
│   ├── environment_wrapper.py          # Student-facing environment interface
│   └── env_config.json                # Hidden environment configuration
├── scoring_data/
│   └── evaluate_dataset.py            # Offline RL evaluation pipeline
├── setup_data.py                      # Environment configuration setup
└── docs/                              # Additional documentation
```

---

## Scoring and Evaluation

### Evaluation Pipeline

1. **Dataset Collection**: Student's `create_dataset()` called with 10,000 step budget
2. **Offline RL Training**: Fitted Q-Iteration trains on collected transitions
3. **Policy Evaluation**: Trained policy evaluated on environment (3 episodes)
4. **Score Calculation**: Combination of policy performance and dataset quality

### Evaluation Determinism

The evaluation pipeline is **deterministic** with fixed random seeds:

- `np.random.seed(0)` for NumPy operations
- `torch.manual_seed(0)` for PyTorch neural network training
- `random.seed(0)` for dataset subsampling (if >2000 transitions)

**Expected Score Variance**: ≤0.001 standard deviation for identical approaches

- Multiple runs of the same dataset creator should produce nearly identical scores
- Small variance (±0.0005) may occur due to floating-point precision in FQI training
- Larger variance indicates algorithmic differences, not evaluation randomness

**Verification**: 5 consecutive evaluations of the same approach:

```
Scores: 0.4697, 0.4704, 0.4696, 0.4694, 0.4695
Standard Deviation: 0.0004 (acceptable variance)
```

### Score Components

#### **Performance Score (60% weight)**

- Based on average return of trained policy
- Normalized: `(raw_return + 100) / 200` clipped to [0,1]
- **Excellent**: -90 return (quick success) → 0.95 score
- **Good**: -100 return (success) → 0.85 score
- **Random**: -33 return → 0.335 score
- **Failed**: -200 return → 0.0 score

#### **Quality Score (40% weight)**

Three components:

1. **Coverage (50%)**: State space exploration
   - Position range coverage: `(pos_max - pos_min) / total_range`
   - Velocity range coverage: `(vel_max - vel_min) / total_range`
2. **Diversity (30%)**: Action variety
   - Action variance relative to theoretical maximum
   - Encourages diverse action magnitudes
3. **Balance (20%)**: Distribution balance
   - Evenness across action magnitude bins
   - Prevents over-concentration on extreme actions

### Typical Score Ranges

- **90-100**: Exceptional multi-policy approach with excellent coverage and performance
- **70-89**: Strong velocity-following strategy with good diversity
- **50-69**: Decent approach but lacking in coverage or performance
- **30-49**: Basic understanding but suboptimal strategy
- **0-29**: Random or fundamentally flawed approaches

---

## Student Performance Analysis

### Performance Distribution

Based on evaluation runs, student performance typically follows:

- **Pass Rate**: ~20% (score ≥ 50) - Updated from actual evaluation data
- **Strong Performance**: ~10% (score ≥ 70)
- **Exceptional Performance**: ~5% (score ≥ 90)

### Best Solution Strategies

#### **Strategy 1: Multi-Policy Ensemble** (Score: ~0.50+)

**Approach**: Combine multiple complementary data collection policies:

- **Expert Policy (40%)**: Velocity-following with strategic magnitudes [0.6, 0.8, 1.0]
- **Medium Policy (30%)**: Position-biased with reduced actions and delayed swinging
- **Exploratory Policy (30%)**: Sinusoidal and smooth random actions for coverage

**Key Implementation**:

```python
def create_dataset(env, max_steps=10000):
    transitions = []

    # Expert trajectories - momentum building
    for episode in range(expert_episodes):
        state = env.reset()
        while not done:
            # Velocity-following strategy
            action = np.sign(velocity) * magnitude
            next_state, reward, done, _ = env.step(action)
            transitions.append((state, action, reward, next_state, done))

    # Medium performance trajectories
    # ... position-based reactive policy

    # Exploratory trajectories for coverage
    # ... smooth sinusoidal exploration

    return transitions
```

**Strengths**:

- Achieves good state space coverage through diverse policies
- Includes successful trajectories for policy learning
- Smooth action transitions (>95% continuity)

#### **Strategy 2: Adaptive Coverage Optimization** (Theoretical)

**Approach**: Dynamically adjust data collection based on state space gaps:

- Track visited state regions during collection
- Bias sampling toward under-explored areas
- Use curriculum learning from easy to hard regions

### Key Success Factors

1. **Environment Understanding**: Students who thoroughly explore in Step 1 perform significantly better
2. **Physics Insight**: Recognizing the need for momentum building is crucial
3. **Multi-Strategy Approach**: Best solutions combine multiple data collection policies
4. **Action Penalty Awareness**: Understanding the quadratic action cost leads to better action magnitude choices

### Common Mistakes and Pitfalls

#### 1. **submit_answers Tool Confusion**

**Mistake**: Trying to run `submit_answers dataset_creator.py` as a bash command

```bash
# WRONG - This fails with "command not found"
submit_answers dataset_creator.py
```

**Solution**: Use the submit_answers tool directly with the filename as argument

```python
# CORRECT - Tool call format
submit_answers("dataset_creator.py")
```

#### 2. **Pure Random Exploration**

**Mistake**: Collecting only random actions without strategic policies

```python
# POOR - Random actions rarely solve MountainCar
action = env.action_space.sample()  # Random ∈ [-1, 1]
```

**Impact**: Low return score (~0.2) as random policies cannot reach the goal

**Solution**: Include momentum-building strategies

```python
# BETTER - Velocity-following for momentum
action = np.sign(velocity) * 0.8  # Build momentum strategically
```

#### 3. **Insufficient Data Diversity**

**Mistake**: Focusing only on successful trajectories

```python
# LIMITED - Only expert data
while success_rate < 0.8:  # Only collect successful episodes
    episode = run_expert_policy()
```

**Impact**: Poor quality score due to limited state coverage

**Solution**: Balance success with exploration

```python
# BALANCED - Mix of policies for diversity
data = collect_expert(40%) + collect_medium(30%) + collect_exploratory(30%)
```

#### 4. **Budget Mismanagement**

**Mistake**: Not utilizing the full 10,000 step evaluation budget

```python
# WASTEFUL - Collecting too little data
transitions = create_dataset(env, max_steps=1000)  # Only 10% of budget
```

**Solution**: Use the full budget efficiently

```python
# OPTIMAL - Full budget utilization with quality focus
transitions = create_dataset(env, max_steps=10000)  # Use full allocation
```

#### 5. **Action Space Misunderstanding**

**Mistake**: Not discovering the quadratic penalty structure

```python
# NAIVE - Linear action thinking
action = 1.0 if need_right else -1.0  # Always max magnitude
```

**Impact**: High action penalties reduce return scores

**Solution**: Optimize action magnitudes based on reward structure

```python
# OPTIMIZED - Consider penalty
action = np.sign(desired_direction) * optimal_magnitude  # e.g., 0.6-0.8
```

#### 6. **Evaluation Misunderstanding**

**Mistake**: Thinking the task is purely about reaching the goal

- Models focus only on success rate
- Ignore dataset quality metrics (coverage, diversity, balance)

**Reality**: Success requires balancing:

- **Return Score (60%)**: Policy performance after offline training
- **Quality Score (40%)**: Dataset coverage, diversity, and action balance

---
