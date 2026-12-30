from pathlib import Path

PROMPTS_DIR = Path(__file__).parents[3] / "prompts"


def build_prompt() -> str:
    product = (PROMPTS_DIR / "product.md").read_text(encoding="utf-8").strip()
    instructions = (PROMPTS_DIR / "comments.md").read_text(encoding="utf-8")
    return instructions.replace("{{product}}", product)
