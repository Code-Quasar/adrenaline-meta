import json
from pathlib import Path

PROMPTS_DIR = Path(__file__).parents[3] / "prompts"


def build_prompt() -> str:
    """Return the shared sales instructions and example conversations."""
    product = (PROMPTS_DIR / "product.md").read_text(encoding="utf-8").strip()
    instructions = (PROMPTS_DIR / "messages.md").read_text(encoding="utf-8")
    instructions = instructions.replace("{{product}}", product)
    dataset = json.loads(
        (PROMPTS_DIR / "tunisian_derja_sales_conversations.json").read_text(
            encoding="utf-8"
        )
    )
    examples = "\n\n".join(
        "\n".join(f"{speaker}: {text}" for speaker, text in example["conversation"])
        for example in dataset["examples"]
    )
    return (
        f"{instructions}\n## Example conversations\n\n"
        "They only show the tone and the way of selling. Their products, prices "
        "and policies are fictional: never use them.\n\n"
        f"{examples}\n"
    )
