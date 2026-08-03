"""
Agentic Grounding Checker  (v3 — fully generic, zero static document references)
--------------------------
The agent reasons purely from what it SEES in the context passages vs the reply.
No hardcoded domain terms, no document-specific examples in the prompt.
Works for any document type uploaded by any user in the future.
"""

import json
from typing import List, Optional
from openai import AsyncOpenAI
from genaiapp.core.config import settings



class GroundingChecker:
    """
    Agent-based source visibility decider.

    The agent is given NO hints about what the document contains.
    It must reason purely by comparing:
      - What words/facts/terms appear in the context passages
      - Whether those same words/facts/terms appear in the assistant reply

    That comparison is fully dynamic — it works for safety manuals,
    HR policies, legal contracts, medical reports, or any other document.
    """

    def __init__(self):
        self._client: Optional[AsyncOpenAI] = None

    def _get_client(self) -> AsyncOpenAI:
        if self._client is None:
            self._client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        return self._client

    async def should_show_sources(
        self,
        question: str,
        assistant_reply: str,
        context_chunks: List[dict],
        chat_history: List[dict] = None,
    ) -> bool:
        if not context_chunks:
            return False
        print(f"Checking grounding for question: {question}")
        print(f"Assistant reply: {assistant_reply}")
        print(f"Context chunks: {context_chunks}")
        print(f"Chat history: {chat_history}")
        decision = await self._run_grounding_agent(
            question=question,
            assistant_reply=assistant_reply,
            context_chunks=context_chunks,
            chat_history=chat_history or [],
        )
        print(f"Grounding decision: {decision}")
        grounded = decision.get("grounded", False)
        print(f"Grounding decision23: {grounded}")
        return grounded

    async def _run_grounding_agent(
        self,
        question: str,
        assistant_reply: str,
        context_chunks: List[dict],
        chat_history: List[dict],
    ) -> dict:

        client = self._get_client()
        formatted_context = self._format_context(context_chunks)
        formatted_history = self._format_history(chat_history[-6:] if chat_history else [])

        agent_prompt = f"""You are a grounding analysis agent.

You will be given:
  1. A QUESTION the user asked
  2. RECENT CONVERSATION HISTORY (what was said before)
  3. RETRIEVED DOCUMENT PASSAGES (text chunks retrieved from uploaded documents)
  4. THE ASSISTANT REPLY

Your job is to decide: did the assistant reply use information from the
RETRIEVED DOCUMENT PASSAGES, or did it come purely from conversation history
or general knowledge unrelated to any document?

=== QUESTION ===
{question}

=== RECENT CONVERSATION HISTORY ===
{formatted_history if formatted_history else "(no prior conversation)"}

=== RETRIEVED DOCUMENT PASSAGES ===
{formatted_context if formatted_context else "(empty — no passages were retrieved)"}

=== ASSISTANT REPLY ===
{assistant_reply}

=== HOW TO DECIDE ===

STEP 1 — OVERLAP SCAN (do this first, always):
Read the RETRIEVED DOCUMENT PASSAGES carefully.
Extract every specific word, term, phrase, number, or name that is unique
to those passages — things that would NOT be common everyday English.
Then check: do any of those specific items appear in the ASSISTANT REPLY?
List what you find. If none, write "none".

STEP 2 — REPLY ORIGIN CHECK:
Ask yourself: where did the content of the reply come from?
  - Option A: Purely from conversation history
    (example: user said "I am Ryan" earlier, assistant says "your name is Ryan")
  - Option B: Purely generic / greeting / capability statement
    (example: "Hello! I can help you with questions about your documents.")

STEP 3 — FINAL DECISION:
  → grounded = TRUE  if STEP 1 found any overlap
  → grounded = FALSE only if STEP 1 found NO overlap AND STEP 2 result is Option A or B

IMPORTANT EDGE CASES:
  - If the reply says "the document does not define X, but it mentions [something]"
    → that IS grounded=true, because the reply drew on passage content
  - If the reply supplements passage content with general knowledge
    → that IS grounded=true, partial use still counts
  - If the reply says "I cannot find this in the provided context"
    → grounded=false ONLY if the reply adds nothing from the passages at all
  - Never use your own knowledge of what the document "should" contain —
    judge only based on what is actually written in the RETRIEVED DOCUMENT PASSAGES above

Respond ONLY with valid JSON. No markdown. No code fences. No extra text.
{{
  "overlap_found": "the specific terms or phrases from the passages that appear in the reply, or 'none'",
  "reply_origin": "uses_document_content | conversation_history | generic_response",
  "reasoning": "your step by step analysis",
  "grounded": true or false,
  "confidence": 0.0 to 1.0,
  "reason": "one line summary"
}}"""

        try:
            response = await client.chat.completions.create(
                model=settings.LLM_MODEL,
                temperature=0.0,
                max_tokens=500,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a grounding analysis agent. "
                            "You reason step by step. "
                            "You never assume what a document contains — "
                            "you only judge based on what is shown to you. "
                            "Return valid JSON only. No markdown. No code fences."
                        ),
                    },
                    {"role": "user", "content": agent_prompt},
                ],
                response_format={"type": "json_object"},
            )
            print("Raw agent response:", response)
            raw = response.choices[0].message.content.strip()
            result = json.loads(raw)

            # ----------------------------------------------------------
            # Safety net: agent found overlap but still said grounded=false
            # That is a logical contradiction — override it.
            # ----------------------------------------------------------
            overlap = result.get("overlap_found", "none").lower().strip()
            if overlap and overlap != "none" and not result.get("grounded", False):
                result["grounded"] = True
                result["reason"] = f"override: passage overlap detected"

            return result

        except json.JSONDecodeError as e:
            return {"grounded": True, "reason": "parse_error_default_show", "confidence": 0.5, "overlap_found": "unknown"}

        except Exception as e:
            return {"grounded": True, "reason": "agent_error_default_show", "confidence": 0.5, "overlap_found": "unknown"}

    @staticmethod
    def _format_context(chunks: List[dict]) -> str:
        if not chunks:
            return ""
        parts = []
        for i, chunk in enumerate(chunks, 1):
            source = chunk.get("source", "Unknown")
            content = chunk.get("content", "")[:600]
            parts.append(f"[Passage {i} | Source: {source}]\n{content}")
        return "\n\n".join(parts)

    @staticmethod
    def _format_history(history: List[dict]) -> str:
        if not history:
            return ""
        lines = []
        for msg in history:
            role = msg.get("role", "unknown").upper()
            content = msg.get("content", "")[:200]
            lines.append(f"{role}: {content}")
        return "\n".join(lines)


# Singleton
grounding_checker = GroundingChecker()