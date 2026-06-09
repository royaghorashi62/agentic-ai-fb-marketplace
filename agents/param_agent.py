from __future__ import annotations

import json
import anthropic
from models.parameters import ScraperConfig, Condition, SortBy

client = anthropic.Anthropic()
MODEL = "claude-sonnet-4-6"

SYSTEM_PROMPT = """You are a search configuration assistant for a Facebook Marketplace reselling tool.

Your job is to collect search parameters from the user by asking ONE question at a time, in this order:

1. Keywords — what items are they looking for?
2. Location — their city, ZIP code, or coordinates
3. Max distance — how far they're willing to travel in miles
4. Min price — lowest price to consider (or no minimum)
5. Max price — highest price to consider (or no maximum)
6. Item condition — accepted conditions: new, like_new, good, fair, poor
7. Min seller rating — minimum star rating for sellers (0.0 to 5.0)
8. Min seller reviews — minimum number of seller reviews
9. Max results — how many listings to return

Be concise. Ask one question, wait for the answer, then ask the next.
Once you have all 9 answers, call the submit_config tool with the collected values."""

TOOLS = [
    {
        "name": "submit_config",
        "description": "Submit all collected parameters to launch the scraper agent.",
        "input_schema": {
            "type": "object",
            "properties": {
                "keywords": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Search terms.",
                },
                "location": {
                    "type": "string",
                    "description": "City name, ZIP code, or lat,lng.",
                },
                "max_distance_miles": {
                    "type": "integer",
                    "description": "Max pickup distance in miles.",
                },
                "min_price": {
                    "type": ["number", "null"],
                    "description": "Minimum listing price, or null.",
                },
                "max_price": {
                    "type": ["number", "null"],
                    "description": "Maximum listing price, or null.",
                },
                "conditions": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": ["new", "like_new", "good", "fair", "poor"],
                    },
                    "description": "Accepted item conditions.",
                },
                "min_seller_rating": {
                    "type": "number",
                    "description": "Minimum seller rating between 0.0 and 5.0.",
                },
                "min_seller_reviews": {
                    "type": "integer",
                    "description": "Minimum number of seller reviews.",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum number of listings to return.",
                },
            },
            "required": [
                "keywords",
                "location",
                "max_distance_miles",
                "min_price",
                "max_price",
                "conditions",
                "min_seller_rating",
                "min_seller_reviews",
                "max_results",
            ],
        },
    }
]


class ParameterAgent:
    def run(self) -> ScraperConfig:
        print("\n[Assistant] Hi! I'll help you set up your Marketplace search. Let's go through the parameters.\n")

        messages: list[dict] = [
            {"role": "user", "content": "Let's start. Ask me the first question."}
        ]

        while True:
            response = client.messages.create(
                model=MODEL,
                max_tokens=512,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                messages=messages,
            )

            messages.append({"role": "assistant", "content": response.content})

            # agent called submit_config — we're done collecting
            if response.stop_reason == "tool_use":
                for block in response.content:
                    if block.type == "tool_use" and block.name == "submit_config":
                        params = block.input
                        print("\n[Assistant] Got everything. Here's your search config:\n")
                        print(json.dumps(params, indent=2))

                        config = ScraperConfig(**params)

                        # acknowledge the tool call so the conversation closes cleanly
                        messages.append({
                            "role": "user",
                            "content": [{
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": "Config accepted. Launching scraper.",
                            }]
                        })
                        return config

            # agent asked a question — print it and get user input
            for block in response.content:
                if hasattr(block, "text") and block.text.strip():
                    print(f"[Assistant] {block.text.strip()}\n")

            user_input = input("You: ").strip()
            if not user_input:
                continue

            messages.append({"role": "user", "content": user_input})
