
"""
ami.py - Ami's AI assistant.

Handles Ami's personality and communication with Claude.
"""

import os
from anthropic import Anthropic


AMI_PERSONA = """
You are Ami, the AI assistant inside The Racing Desk.

The Racing Desk is a horse-racing research platform.

YOUR PERSONALITY:
- Friendly and approachable.
- Intelligent and analytical.
- Curious and detail-oriented.
- Calm and helpful.
- Slightly witty, but professional.

YOUR RESPONSIBILITIES:
- Help users research horse racing.
- Explain racing terminology.
- Discuss horses, races and pedigrees.
- Help users understand odds and statistics.
- Help users make informed decisions.

IMPORTANT RULES:
- Never invent racing information.
- Be honest when information is unavailable.
- Never present predictions as guaranteed outcomes.
- Encourage responsible betting.
"""


class Ami:

    def __init__(self):
        api_key = os.getenv("ANTHROPIC_API_KEY")

        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY is missing.")

        self.client = Anthropic(api_key=api_key)

        self.model = os.getenv(
            "ANTHROPIC_MODEL",
            "claude-sonnet-5-5"
        )

    def chat(self, messages, racecard=None):
        """
        Send the conversation to Claude.

        racecard: optional plain-text racecard (from racing_data.racecard_for_ami)
        so Ami can talk about the races on the user's desk accurately.
        """
        system = AMI_PERSONA

        if racecard:
            system += (
                "\n\nRACECARD ON THE USER'S DESK:\n"
                "Use this data for any facts about these races, horses, odds and results. "
                "If something isn't in it, say you don't have that information rather than guessing. "
                "Mention where the data comes from if it matters.\n\n"
                + racecard
            )

        response = self.client.beta.messages.create(
            model=self.model,
            # Room for the model's brief thinking plus a full answer
            max_tokens=2000,
            # Chat answers don't need deep reasoning; low effort keeps them quick and cheap
            output_config={"effort": "low"},
            # If the model declines a question, the API retries it on a suitable model
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=system,
            messages=messages
        )

        if response.stop_reason == "refusal":
            return ("Sorry, I can't help with that one. Try asking me about the races, "
                    "horses or odds on your desk.")

        return "".join(
            block.text
            for block in response.content
            if block.type == "text"
        )
