import json
import re
from typing import List, Optional
from openai import AsyncOpenAI
from genaiapp.config import settings

FALLBACK_PHRASES = [
    "i couldn't find",
    "not found in the document",
    "no relevant information",
    "i don't have information about",
    "the document does not contain",
    "not mentioned in the document",
    "cannot find this in",
    "not available in the provided",
    "i cannot find this",
    "the provided context does not",
    "outside the scope of the document",
    "not covered in the uploaded",
]

class GroundingChecker:

    def __init__(self):
        self._client: Optional[AsyncOpenAI] = None

    def _get_client(self) -> AsyncOpenAI:
        if self._client is None:
            self._client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        return self._client

    # ═══════════════════════════════════════════════════════════
    # MAIN ENTRY
    # ═══════════════════════════════════════════════════════════
    async def should_show_sources(
        self,
        question: str,
        assistant_reply: str,
        context_chunks: List[dict],
        chat_history: List[dict] = None,
    ) -> bool:

        # GATE 1: No chunks
        if not context_chunks:
            print("[Grounding] HIDE — no chunks retrieved")
            return False

        # GATE 2: LLM said "not found"
        reply_lower = assistant_reply.lower().strip()
        if any(phrase in reply_lower for phrase in FALLBACK_PHRASES):
            print("[Grounding] HIDE — reply is fallback/not-found")
            return False

        # GATE 3: Direct word overlap check
        # Check if ANY word from source content appears in reply
        word_match, matched_words = self._direct_word_overlap(
            assistant_reply=assistant_reply,
            context_chunks=context_chunks,
        )
        print(f"[Grounding] Direct word overlap: {word_match} | matched={matched_words}")

        if word_match:
            print(f"[Grounding] SHOW — direct word match found: {matched_words}")
            return True

        # GATE 4: LLM semantic judge (only if word match failed)
        print("[Grounding] Word match failed → calling LLM semantic judge")
        decision = await self._run_semantic_judge(
            question=question,
            assistant_reply=assistant_reply,
            context_chunks=context_chunks,
            chat_history=chat_history or [],
        )
        grounded = decision.get("grounded", False)
        print(f"[Grounding] LLM decision: {decision}")
        print(f"[Grounding] FINAL → {'SHOW' if grounded else 'HIDE'}")
        return grounded

    # ═══════════════════════════════════════════════════════════
    # DIRECT WORD OVERLAP
    # Extracts ALL meaningful words from source content
    # Checks if they appear in assistant reply
    # No "unique/rare" filter — ANY content word counts
    # ═══════════════════════════════════════════════════════════
    def _direct_word_overlap(
        self,
        assistant_reply: str,
        context_chunks: List[dict],
    ):
        reply_lower = assistant_reply.lower()

        # Only skip pure grammar words — keep ALL content words
        stopwords = {
            "the","a","an","is","are","was","were","be","been","being",
            "have","has","had","do","does","did","will","would","could",
            "should","may","might","shall","can","to","of","in","on",
            "at","by","for","with","about","as","this","that","these",
            "those","it","its","and","or","but","if","then","than","so",
            "yet","not","no","nor","just","also","very","only","more",
            "from","into","onto","upon","out","up","down","over","under",
            "he","she","they","we","you","i","me","him","her","them","us",
            "my","his","her","their","our","your","its","one","two","all",
            "each","every","both","few","many","most","other","some","such",
        }

        matched_words = []

        for chunk in context_chunks:
            content = chunk.get("content", "").lower()

            # ── Single words (4+ chars) ──────────────────────
            words = re.findall(r'\b[a-z]{4,}\b', content)
            for word in words:
                if word not in stopwords and word in reply_lower:
                    matched_words.append(word)

            # ── 2-word phrases ───────────────────────────────
            word_list = content.split()
            for i in range(len(word_list) - 1):
                w1 = re.sub(r'[^a-z]', '', word_list[i].lower())
                w2 = re.sub(r'[^a-z]', '', word_list[i+1].lower())
                if (w1 not in stopwords and w2 not in stopwords
                        and len(w1) >= 3 and len(w2) >= 3):
                    phrase = f"{w1} {w2}"
                    if phrase in reply_lower:
                        matched_words.append(phrase)

            # ── Numbers ──────────────────────────────────────
            numbers = re.findall(r'\b\d+\.?\d*\b', content)
            for num in numbers:
                if num in reply_lower:
                    matched_words.append(f"#{num}")

        unique = list(dict.fromkeys(matched_words))  # deduplicate, preserve order

        # Need 2+ word matches to be confident
        if len(unique) >= 2:
            return True, unique[:8]
        return False, unique

    # ═══════════════════════════════════════════════════════════
    # LLM SEMANTIC JUDGE
    # Only called when direct word overlap fails
    # Uses semantic/meaning match — NOT rare word match
    # ═══════════════════════════════════════════════════════════
    async def _run_semantic_judge(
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

=== QUESTION ===
{question}

=== CONVERSATION HISTORY ===
{formatted_history if formatted_history else "(none)"}

=== RETRIEVED DOCUMENT PASSAGES ===
{formatted_context}

=== ASSISTANT REPLY ===
{assistant_reply}

=== YOUR TASK ===

Step 1 — WORD CHECK:
List every word or phrase that appears in BOTH the passages AND the reply.
Include ALL shared words — common words count too (like "first aid", "safety", "emergency").
Write: "shared words: word1, word2, word3..."
If none at all, write: "shared words: none"

Step 2 — TOPIC CHECK:
Does the reply discuss the same topic as the passages?
Write: "topic match: YES" or "topic match: NO"

Step 3 — MEANING CHECK:
Does the reply explain, describe, or use information from the passages
even if using different words?
Write: "meaning match: YES" or "meaning match: NO"

Step 4 — FINAL DECISION:
grounded = TRUE if ANY of these are true:
  - Step 1 found shared words (even common ones like "first aid")
  - Step 2 is YES (same topic)
  - Step 3 is YES (same meaning)

grounded = FALSE only if ALL of these are true:
  - Step 1 found NO shared words
  - Step 2 is NO (completely different topics)
  - Step 3 is NO (no connection at all)

CRITICAL RULES:
- "first aid" appearing in both passage and reply = SHARED WORD = grounded TRUE
- "safety" in both = SHARED WORD = grounded TRUE
- Common words DO count — do not ignore them
- Same topic = grounded TRUE
- Only FALSE if reply is completely unrelated to all passages

Return ONLY valid JSON:
{{
  "shared_words": "list of words/phrases found in both passage and reply, or 'none'",
  "topic_match": "YES or NO",
  "meaning_match": "YES or NO",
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
                            "Find ALL shared words between reply and passages — "
                            "common words count too. "
                            "Same topic or same meaning = grounded true. "
                            "Return valid JSON only."
                        ),
                    },
                    {"role": "user", "content": agent_prompt},
                ],
                response_format={"type": "json_object"},
            )

            raw = response.choices[0].message.content.strip()
            result = json.loads(raw)

            # Safety overrides
            shared = result.get("shared_words", "none").lower().strip()
            topic  = result.get("topic_match", "NO").upper().strip()
            meaning = result.get("meaning_match", "NO").upper().strip()

            if (shared != "none" or topic == "YES" or meaning == "YES"):
                if not result.get("grounded", False):
                    result["grounded"] = True
                    result["reason"] = "override: shared words or topic/meaning match found"

            return result

        except json.JSONDecodeError:
            return {"grounded": True, "reason": "parse_error", "confidence": 0.5}
        except Exception as e:
            print(f"[Grounding] LLM error: {e}")
            return {"grounded": True, "reason": "agent_error", "confidence": 0.5}

    @staticmethod
    def _format_context(chunks: List[dict]) -> str:
        if not chunks:
            return ""
        parts = []
        for i, chunk in enumerate(chunks, 1):
            source = chunk.get("source", "Unknown")
            content = chunk.get("content", "")[:600]
            score  = round(float(chunk.get("score", 0)), 4)
            parts.append(
                f"[Passage {i} | Source: {source} | Score: {score}]\n{content}"
            )
        return "\n\n".join(parts)

    @staticmethod
    def _format_history(history: List[dict]) -> str:
        if not history:
            return ""
        lines = []
        for msg in history:
            role    = msg.get("role", "unknown").upper()
            content = msg.get("content", "")[:200]
            lines.append(f"{role}: {content}")
        return "\n".join(lines)


# Singleton
grounding_checker = GroundingChecker()