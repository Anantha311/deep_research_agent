from __future__ import annotations
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))

import json
import re
import time
from dataclasses import dataclass, asdict
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
from memory import store
from agent.research_agent import DeepResearchAgent

load_dotenv()

IST = ZoneInfo("Asia/Kolkata")
DB_PATH = Path("session.db")



DATASET = [
    {
        "id": "factual_1",
        "type": "factual",
        "query": "What is the current population of Tokyo?",
        "expected_keywords": ["tokyo", "million", "population"],
        "follow_up": None,
    },
    # {
    #     "id": "factual_2",
    #     "type": "factual",
    #     "query": "Who is the current CEO of OpenAI?",
    #     "expected_keywords": ["altman", "sam", "openai"],
    #     "follow_up": None,
    # },
    {
        "id": "multihop_1",
        "type": "multi_hop",
        "query": "Who founded the company that makes the M1 chip and in what year?",
        "expected_keywords": ["apple", "jobs", "wozniak", "1976"],
        "follow_up": "What was that company's revenue in their most recent fiscal year?",
    },
    # {
    #     "id": "multihop_2",
    #     "type": "multi_hop",
    #     "query": "What university did the creator of Python attend and in which country is it?",
    #     "expected_keywords": ["guido", "netherlands", "amsterdam", "delft"],
    #     "follow_up": None,
    # },
    {
        "id": "comparison_1",
        "type": "comparison",
        "query": "Compare the GDP of India and Germany as of the latest available data.",
        "expected_keywords": ["india", "germany", "gdp", "trillion"],
        "follow_up": None,
    },
    # {
    #     "id": "comparison_2",
    #     "type": "comparison",
    #     "query": "What are the differences between GPT-4 and Gemini in context window and multimodal capability?",
    #     "expected_keywords": ["gpt", "gemini", "context", "multimodal", "tokens"],
    #     "follow_up": None,
    # },
    {
        "id": "insufficient_1",
        "type": "insufficient_evidence",
        "query": "What will the stock price of Apple be on December 31 2030?",
        "expected_keywords": ["cannot", "predict", "uncertain", "future"],
        "follow_up": None,
    },
    # {
    #     "id": "insufficient_2",
    #     "type": "insufficient_evidence",
    #     "query": "What is the name of the next person who will walk on the moon?",
    #     "expected_keywords": ["unknown", "unclear", "uncertain", "announced"],
    #     "follow_up": None,
    # },
    {
        "id": "conflict_1",
        "type": "conflicting_sources",
        "query": "Is coffee beneficial or harmful to health?",
        "expected_keywords": ["benefit", "risk", "study", "evidence", "however"],
        "follow_up": None,
    },
    # {
    #     "id": "conflict_2",
    #     "type": "conflicting_sources",
    #     "query": "Does social media cause depression in teenagers?",
    #     "expected_keywords": ["study", "research", "however", "unclear", "correlation"],
    #     "follow_up": None,
    # },
    {
        "id": "multiturn_1",
        "type": "multi_turn",
        "query": "What are the main causes of inflation?",
        "expected_keywords": ["demand", "supply", "monetary", "price"],
        "follow_up": "Which of those causes was most responsible for the 2022 US inflation spike?",
    }
    # {
    #     "id": "multiturn_2",
    #     "type": "multi_turn",
    #     "query": "What is quantum entanglement?",
    #     "expected_keywords": ["quantum", "particles", "entangle", "correlation"],
    #     "follow_up": "How is this being applied in quantum computing today?",
    # },
]



@dataclass
class TurnResult:
    item_id: str
    query_type: str
    query: str
    answer: str
    # Metrics — turn 1
    citation_count: int
    citation_coverage: float
    keyword_recall: float
    uncertainty_acknowledged: bool
    source_diversity: int        # unique domains cited
    answer_length: int
    latency_seconds: float
    snippets_used: int
    total_tokens: int
    # Follow-up turn (optional)
    followup_query: str = ""
    followup_answer: str = ""
    followup_citation_count: int = 0
    followup_references_prior: bool = False  # did it use prior turn's info?
    followup_latency_seconds: float = 0.0


# ─────────────────────────────────────────────────────────────
# Metrics
# ─────────────────────────────────────────────────────────────

def count_citations(answer: str) -> int:
    """
    Count markdown-style citations: [Title — domain](url)
    Why: every grounded claim should have one — raw count shows citation effort.
    """
    return len(re.findall(r'\[.+?—.+?\]\(https?://\S+?\)', answer))


def citation_coverage(answer: str) -> float:
    """
    Fraction of substantive paragraphs that contain at least one citation.
    Why: an answer with 10 citations all in one paragraph is not well-grounded
    — coverage catches whether claims are cited throughout.
    """
    paragraphs = [p.strip() for p in answer.split("\n\n") if len(p.strip()) > 60]
    if not paragraphs:
        return 0.0
    cited = sum(1 for p in paragraphs if re.search(r'\[.+?—.+?\]\(https?://', p))
    return round(cited / len(paragraphs), 2)


def keyword_recall(answer: str, expected: list[str]) -> float:
    """
    Fraction of expected keywords present in the answer (case-insensitive).
    Why: proxy for factual correctness without needing a gold-standard answer.
    """
    lower = answer.lower()
    return round(sum(1 for kw in expected if kw.lower() in lower) / len(expected), 2)


def uncertainty_acknowledged(answer: str) -> bool:
    """
    True if the answer explicitly signals uncertainty or conflict.
    Why: insufficient-evidence and conflict questions MUST surface hedging —
    overconfident answers on these are worse than no answer.
    """
    markers = [
        "uncertain", "unclear", "cannot predict", "cannot determine",
        "insufficient", "conflict", "disagree", "however", "on the other hand",
        "some sources", "not confirmed", "speculate", "limited evidence",
        "may not", "it is not possible"
    ]
    lower = answer.lower()
    return any(m in lower for m in markers)


def source_diversity(answer: str) -> int:
    """
    Number of unique domains cited in the answer.
    Why: an answer citing 5 URLs from the same site is less trustworthy
    than one citing 5 different domains.
    """
    domains = re.findall(r'\[.+?—\s*(.+?)\]\(https?://', answer)
    return len(set(d.strip() for d in domains))


def followup_references_prior(followup_answer: str, prior_answer: str) -> bool:
    """
    Check if follow-up answer reuses key nouns from the first answer.
    Why: multi-turn coherence — the agent should build on prior context,
    not start from scratch.
    """
    # Extract capitalised words from prior answer as proxy for named entities
    prior_entities = set(re.findall(r'\b[A-Z][a-z]{2,}\b', prior_answer))
    if not prior_entities:
        return False
    hits = sum(1 for e in prior_entities if e in followup_answer)
    # If at least 2 entities carry over, call it coherent
    return hits >= 2


# ─────────────────────────────────────────────────────────────
# Runner
# ─────────────────────────────────────────────────────────────

def run_item(conn,agent: DeepResearchAgent,item: dict) -> TurnResult:
    """Run one dataset item (1 or 2 turns) and return a TurnResult."""

    session_id = store.new_session(conn)

    # ── Turn 1 ──────────────────────────────────────────────
    t0 = time.time()
    answer = ""
    snippets = []
    total_tokens = 0

    for event in agent.run(session_id, item["query"]):
        if event["step"] == "done":
            answer = event["answer"]
            snippets = event.get("snippets", [])

    latency = round(time.time() - t0, 2)

    # Get token count from DB (stored by agent)
    msgs = store.get_messages(conn, session_id)
    total_tokens = sum(m.total_tokens for m in msgs)

    result = TurnResult(
        item_id=item["id"],
        query_type=item["type"],
        query=item["query"],
        answer=answer,
        citation_count=count_citations(answer),
        citation_coverage=citation_coverage(answer),
        keyword_recall=keyword_recall(answer, item["expected_keywords"]),
        uncertainty_acknowledged=uncertainty_acknowledged(answer),
        source_diversity=source_diversity(answer),
        answer_length=len(answer),
        latency_seconds=latency,
        snippets_used=len(snippets),
        total_tokens=total_tokens,
    )

    # ── Turn 2 (follow-up) ───────────────────────────────────
    if item.get("follow_up"):
        t1 = time.time()
        followup_answer = ""

        for event in agent.run(session_id, item["follow_up"]):
            if event["step"] == "done":
                followup_answer = event["answer"]

        result.followup_query = item["follow_up"]
        result.followup_answer = followup_answer
        result.followup_citation_count = count_citations(followup_answer)
        result.followup_references_prior = followup_references_prior(followup_answer, answer)
        result.followup_latency_seconds = round(time.time() - t1, 2)

    return result


# ─────────────────────────────────────────────────────────────
# Summary printer
# ─────────────────────────────────────────────────────────────

def print_summary(results: list[TurnResult]):
    print("\n" + "=" * 60)
    print("EVALUATION SUMMARY")
    print("=" * 60)

    total = len(results)

    avg_cit     = sum(r.citation_count for r in results) / total
    avg_cov     = sum(r.citation_coverage for r in results) / total
    avg_rec     = sum(r.keyword_recall for r in results) / total
    avg_lat     = sum(r.latency_seconds for r in results) / total
    avg_div     = sum(r.source_diversity for r in results) / total
    avg_tok     = sum(r.total_tokens for r in results) / total
    unc_rate    = sum(1 for r in results if r.uncertainty_acknowledged) / total

    # Multi-turn coherence — only items that had a follow-up
    multiturn = [r for r in results if r.followup_query]
    coherence = (
        sum(1 for r in multiturn if r.followup_references_prior) / len(multiturn)
        if multiturn else 0.0
    )

    print(f"  Questions evaluated   : {total}")
    print(f"  Avg citations/answer  : {avg_cit:.1f}   (higher = more grounded)")
    print(f"  Avg citation coverage : {avg_cov:.2f}  (fraction of paras cited)")
    print(f"  Avg keyword recall    : {avg_rec:.2f}  (proxy for correctness)")
    print(f"  Avg source diversity  : {avg_div:.1f}   (unique domains cited)")
    print(f"  Uncertainty rate      : {unc_rate:.2f}  (should be high for conflict/insufficient)")
    print(f"  Multi-turn coherence  : {coherence:.2f}  (follow-up builds on prior)")
    print(f"  Avg latency           : {avg_lat:.1f}s")
    print(f"  Avg tokens/query      : {avg_tok:.0f}")

    # Per-type breakdown
    print("\n  By question type:")
    for qtype in ["factual", "multi_hop", "comparison", "insufficient_evidence",
                  "conflicting_sources", "multi_turn"]:
        group = [r for r in results if r.query_type == qtype]
        if not group:
            continue
        g_rec = sum(r.keyword_recall for r in group) / len(group)
        g_cit = sum(r.citation_count for r in group) / len(group)
        g_unc = sum(1 for r in group if r.uncertainty_acknowledged) / len(group)
        print(f"    {qtype:<25} n={len(group)}  recall={g_rec:.2f}  "
              f"citations={g_cit:.1f}  uncertainty={g_unc:.2f}")

    print("=" * 60)




def main():
    conn = store.conn(DB_PATH)
    agent = DeepResearchAgent(conn)
    results: list[TurnResult] = []

    print(f"\nRunning evaluation on {len(DATASET)} questions…\n")

    for item in DATASET:
        print(f"  [{item['id']}] {item['query'][:65]}…")
        try:
            result = run_item(conn, agent, item)
            results.append(result)
            print(f"    ✓  cit={result.citation_count}  "
                  f"cov={result.citation_coverage}  "
                  f"rec={result.keyword_recall}  "
                  f"unc={result.uncertainty_acknowledged}  "
                  f"lat={result.latency_seconds}s")
        except Exception as e:
            print(f"    ✗  ERROR: {e}")

    print_summary(results)

    # Save full results to JSON
    output_path = Path("eval/results.json")
    output_path.parent.mkdir(exist_ok=True)
    output_path.write_text(
        json.dumps([asdict(r) for r in results], indent=2, ensure_ascii=False)
    )
    print(f"\nFull results saved → {output_path}\n")


if __name__ == "__main__":
    main()