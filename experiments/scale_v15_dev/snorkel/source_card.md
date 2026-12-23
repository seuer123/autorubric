---
dataset_info:
  features:
  - name: index
    dtype: int64
  - name: task_id
    dtype: string
  - name: model
    dtype: string
  - name: version
    dtype: string
  - name: user_scenario
    struct:
    - name: instructions
      struct:
      - name: domain
        dtype: string
      - name: known_info
        dtype: string
      - name: reason_for_call
        dtype: string
      - name: task_instructions
        dtype: string
      - name: unknown_info
        dtype: string
    - name: persona
      dtype: 'null'
  - name: db_update_required
    dtype: bool
  - name: trace
    list:
    - name: content
      dtype: string
    - name: role
      dtype: string
    - name: timestamp
      dtype: string
    - name: tool_calls
      dtype: string
    - name: turn_idx
      dtype: int64
  - name: reward
    dtype: float64
  - name: reward_breakdown
    struct:
    - name: COMMUNICATE
      dtype: float64
    - name: DB
      dtype: float64
  - name: db_diff
    dtype: string
  - name: db_diff_by_table
    struct:
    - name: flights
      dtype: string
    - name: reservations
      dtype: string
    - name: users
      dtype: string
  - name: db_diff_verbose
    dtype: string
  splits:
  - name: train
    num_bytes: 24078873
    num_examples: 996
  download_size: 6511475
  dataset_size: 24078873
configs:
- config_name: default
  data_files:
  - split: train
    path: data/train-*
license: apache-2.0
language:
- en
tags:
- agent
- code
---

# Dataset Card for a Code Agent Version of Tau Bench 2 Airline

## Dataset Summary

This dataset includes sample traces and associated metadata from multi-turn interactions between an code agent and AI assistant, along with the original verion of the tasks with more bespoke tools. 
The dataset is based on a verified version of the Airline environment from Sierra.ai's [Tau^2 Bench](https://github.com/sierra-research/tau2-bench) with the verified version from Amazon AGI group [here](https://github.com/amazon-agi/tau2-bench-verified). 

You can find an earlier version of the dataset with unverified tasks [here](https://huggingface.co/datasets/snorkelai/Tau2-Bench-Airline-With-Code-Agent). The main differences in this dataset are: (1) tasks come from the verified repo, (2) the policy.md file has been updated to make the tasks more solvable for code agents, with information that implicit in the tools from the original version.

- **Curated by:** Snorkel AI
- **License:** Apache-2.0 License

## Quickstart

To load the dataset, use the following code:

```python
from datasets import load_dataset
ds = load_dataset("snorkelai/Tau2-Bench-Verified-Airline-With-Code-Agents")
```
## Dataset Sampling
In order to maximize informativeness of the dataset, we include examples of trajectories of both passes and failures for each model and task where they are available. This biases dataset statistics, but we report pass@k below from a larger unbiased sample.

## Dataset Results
There is a lot of rich information in this dataset. The top-line result to highlight here is the differential effect of enabling code-generation on task reward depending on whether a database update is required.
When challenged only to make inferences for the simulated customer (no DB updates required), models do as well if not better simply as code-agents vs tool-oriented agents. However, when DB updates are required they do significantly worse. There are interesting anecdotal findings here, such as most agents read in metadata about Pydantic models by printing out the class attributes in pure Python vs leveraging methods offered in the env.

<img src="main_results_passk.png" style="width:65%;">

Breakdown of basic database difference types by version within the dataset (similar to relative frequencies as what we see in the larger dataset).

| db_diff                                                |   code-agent (%)|   original (%)|
|:-------------------------------------------------------|-------------:|-----------:|
| Database incorrectly updated.                          |         26.7 |       20.4 |
| Database not updated at all but updates were required. |         10.8 |        8.3 |
| Database updated when none was required for the task.  |         16.5 |       12.5 |
| Perfect match with no required updates.                |         34.8 |       33.1 |
| Perfect match with required updates.                   |         11.2 |       25.7 |

Preliminary analysis suggests that code agents are capable of making the required updates but struggle to do so more than if they had tools to guide them with bespoke logic. 
We also see the same inefficiencies we see in other benchmarks related to proper use of metadata. For example, rather than using Pydantic methods to discover how to interact with the database, even frontier agents tend to make assumptions, fail then use more standard Pythonic methods that are less efficient and require more trial-and-error.

In the below example, it takes Gemini 3 Pro several steps to even discover the right information to begin the customer transaction:
<img src="example_gemini_3_pro.png" style="width:40%;">

## Dataset Rationale
The purpose of this dataset is to allow further investigation into the differences, advantages and disadvantages of using code agents versus agents with action spaces more contrained by bespoke tools. You can find another example [here](https://huggingface.co/datasets/snorkelai/Multi-Turn-Insurance-Underwriting-Code-Gen).


## Dataset Structure

The dataset contains one rollout for each of the 50 tasks in the original environment, for each version (original and code-agent versions). Rollouts were produced for the following models: 
- GPT-5.2 (medium)
- GPT-5.1 Codex
- Claude Opus 4.5
- Claude Sonnet 4.5
- Gemini 3 Pro
- Kimi K2 Instruct
- Qwen3-Coder 480B A35B Instruct

All dataset fields are munged information from the original repo, with a few additional highlighted:
- `task_id (string)`: Unique identifier of task from original Tau Bench 2 repo.
- `model (string)`: The AI assistant model used to generate responses.
- `version (string)`: Either `original` or `code-generation` for the code-agent version.
- `user_scenario (dict)`: Task-level information from original repo.
- `db_update_required (bool)`: Whether or not the task requires an update to the database (determined by differencing expected hashes).
- `trace (list of dictionaries in json format)`: Contains the full trace including an initial question, many steps of reasoning interleaved with questions/answers between the assistant and underwriter, and a final answer to the question.
  - Each step in the trace contains (all values serialized):
    - `turn_idx`: Turn number for that trace
    - `role`: The role for that step - user or assistant
    - `content`: The text content of that step
    - 'time_stamp': Timestamp
    - 'tool_calls': Optional data about tool use
- `reward (float)`: Overall reward computed with default evaluators (see below for how we did this for the code agents).
- `reward_breakdown (dict)`: Breakdown of reward.
- `db_diff (string)`: Brief summary of differences between expected and actual database after interaction.
- `db_diff_by_table (dict)`: Summary of differences between expected and actual database for each table.
- `db_diff_verbose (string)`: More verbose summary of the differences in the expected and actual databases when updates were required but incorrect.

## Code Agent Adaptation

We made the code-agent version by removing all tools from the environment except one mocking an action represented by pure text. We replaced the rest with a code interpreter, which we confirmed could be used to successfully update the database as required.

### Code interpreter tool

```
from langchain_experimental.tools import PythonAstREPLTool
...

def code_evaluation(self, expression: str) -> str:
    """
    Execute a Python expression, assuming access to variables:
    'db': the Pydantic model representing the database. the database is a Pydantic model with information about passengers, flights, reservations etc. 
    'data_models': a dictionary containing relevant Pydantic models useful for updating the database,
    'airport_codes': a variable representing airport codes.  Each entry in 'airport_codes' is a dictionary mapping IATA codes to AirportInfo objects.

    HINT: To see the output of an expression you need to print it.

    \n\n
    Output is required to be fewer than 100,000 tokens,
    otherwise an error will be returned.

    \n\n
    DO NOT use any of these patterns in your code - they cause execution to hang:\n
    raise SystemExit
    sys.exit()
    exit()
    quit()
    os._exit()

    Args:
        expression (str): Python expression with 'db' and 'airport_codes' variables

    Returns:
        str: result of the expression
    """

    custom_locals = {'db': self.db, 
                     'data_models': self.data_models,
                     'airport_codes': self.airport_codes}

    repl_tool = PythonAstREPLTool(locals=custom_locals)

    try:
        result = repl_tool.run(expression)
        token_count = token_counter(text=result)
  
        if token_count > 100_000:
            result = f"TOOL ERROR: {token_count} tokens in output of code execution, output needs to be < 100,000 tokens. Please execute code that produces results under that limit."
        else:
            pass
    except Exception as e:
        result = f"TOOL ERROR: {str(e)[:1000]}..."

    return result
```

## Code Agent Evaluation
The original Tau^2 Bench repo computes reward online. For database checks (is the database updated appropriately if at all), this means executing expected tool use patterns to derive the expected updated database. 

We therefore refactored evaluation to occur offline with expected database hashes generated from the original version with tool use. We confirmed in a handful of examples that with a code interpreter, models are capable of making the same updates.

We also evaluated the differences in generated and expected database updates using GPT-5.2 when updates were made at all, provided in the `db_diff_verbose (string)` field.

#### Personal and Sensitive Information

The dataset was developed based on synthetic information so there is no sensitive data risk.

## Citation

If you find this dataset helpful, please cite us:

```
@misc{snorkelai2025tau2benchverifiedcodeagents,
  author       = {Snorkel AI},
  title        = {Tau^2 Bench Verified: Airline With Code Agents},
  year         = {2025},
  howpublished = {\url{https://huggingface.co/datasets/snorkelai/Tau2-Bench-Verified-Airline-With-Code-Agents}},
}
```