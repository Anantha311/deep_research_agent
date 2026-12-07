from __future__ import annotations
import os
from dotenv import load_dotenv
from google import genai
from typing import List, Generator,Optional, Any
import json
import tiktoken
from memory import store
from retrieval import tavily_client, page_fetcher
from dataclasses import dataclass
from pathlib import Path
import time
from google.genai.errors import ServerError

@dataclass
class ContextSnippet:
    url: str
    title: str
    domain: str
    text: str
    score: Optional[float] = None




class DeepResearchAgent:
    def __init__(self,conn):
        load_dotenv()
        self.client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        self.model = "gemini-2.5-flash"
        self.MAX_CONTEXT_TOKENS = 8_000
        self.SNIPPET_CHARS = 1_200
        self.system_prompt = """You are a deep research assistant.\nYour task:\n- Answer ONLY using the provided context\n- Do NOT hallucinate information\n- If sources conflict, explicitly mention the disagreement\n- If evidence is weak or insufficient, clearly state uncertainty\n- Always include citations using title/domain/URL\n"""
        self.db = conn

    def _answer(self, prompt, retries=5):
        for attempt in range(retries):
            try:
                response = self.client.models.generate_content(model=self.model,contents=prompt)
                usage = response.usage_metadata
                return {
                    "text": response.text,
                    "prompt_tokens": usage.prompt_token_count,
                    "thought_tokens": usage.thoughts_token_count,
                    "output_tokens": usage.candidates_token_count,
                    "total_tokens": usage.total_token_count
                }

            except ServerError as e:
                if "503" in str(e):
                    wait = 2 ** attempt
                    print(f"Gemini overloaded. Retrying in {wait}s...")
                    time.sleep(wait)
                else:
                    raise

        raise Exception("Gemini API unavailable after retries.")

    def _plan_queries(self, query: str, summary: str) -> tuple[list[str], int]:
        prompt = (
            f"USER:\n"
            f"User question: {query}\n\n"
            f"Conversation summary: {summary or 'None'}\n\n"
            "Output a JSON array of 2–4 specific web search queries. "
            "JSON only, no preamble."
        )
        raw = self._answer(prompt)
        total_planning_tokens = raw['total_tokens']
        try:
            qs = json.loads(raw['text'])
            if isinstance(qs, list):
                return [str(q) for q in qs[:4]],total_planning_tokens
        except Exception:
            pass
        return [query],total_planning_tokens
    
    def _count_tokens(self,text: str) -> int:
        try:
            enc = tiktoken.encoding_for_model("gpt-4o-mini")
        except KeyError:
            enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text))
    
    def _build_context(self,search_results:list[tavily_client.SearchResult],fetched_pages :list[page_fetcher.PageContent]) -> tuple[list[ContextSnippet], str]:
        page_map = {p.url: p for p in fetched_pages} # {"url_of_object":Object}
        candidates = []
        for sr in sorted(search_results, key=lambda r: r.score or 0, reverse=True):
            page = page_map.get(sr.url)
            text = (page.content[:self.SNIPPET_CHARS] if page else sr.snippet)[:self.SNIPPET_CHARS]
            candidates.append(ContextSnippet(url=sr.url, title=sr.title,domain=sr.domain, text=text, score=sr.score))
        selected, total = [], 0
        for cs in candidates:
            t = self._count_tokens(cs.text)
            if total + t > self.MAX_CONTEXT_TOKENS:
                break
            selected.append(cs)
            total += t
        parts = [f"[SOURCE {i}] {cs.title} ({cs.domain})\nURL: {cs.url}\n\n{cs.text}" for i, cs in enumerate(selected, 1)]
        return selected, "\n\n---\n\n".join(parts)
    

    def _chat_completion(self,messages:list[dict],query):
            history = "This is the of messages History:\n"
            for i in range(0,len(messages) - 1):
                hist = messages[i]
                p = f"{hist['role']}:\n{hist['content']}:\n"
                history = history + p
            
            user_query = f"This is the main User Query:\n{query}\n"
            current_context = f"The main Current Context:\n{messages[-1]['role']}\n{messages[-1]['content']}"
            prompt = self.system_prompt + history + current_context + user_query
            answer = self._answer(prompt)
            return answer
            
    def run(self,session_id: str, user_query: str,max_search_results: int = 4) -> Generator[dict[str, Any], None, None]:
        """Yields progress dicts; final dict has step="done" and key "answer"."""

        yield {"step": "planning", "data": "Decomposing question into search queries…"}
        summary = store.get_summary(self.db,session_id)
        queries, planning_tokens = self._plan_queries(user_query, summary)

        yield {"step": "planning", "data": f"Queries: {queries}"}

        yield {"step": "searching", "data": f"Running {len(queries)} searches via Tavily…"}
        per_q = max(1, max_search_results // len(queries))
        all_results = []
        seen: set[str] = set() # seen is a set which has strings which is initialized as an empty set
        for query in queries:
            for result in tavily_client.search(query, max_results=per_q):
                if result.url not in seen:
                    seen.add(result.url)
                    all_results.append(result)

        yield {"step": "searching", "data": f"Found {len(all_results)} unique sources"}

        urls = [r.url for r in all_results[:8]]
        yield {"step": "fetching", "data": f"Fetching {len(urls)} pages…"}

        fetched_pages = [p for url in urls if (p := page_fetcher.fetch_pages(url)) is not None]
    
        yield {"step": "fetching", "data": f"Retrieved {len(fetched_pages)} pages"}

        yield {"step": "selecting", "data": "Ranking and selecting snippets…"}

        snippets, context_str = self._build_context(all_results, fetched_pages)

        yield {"step": "selecting","data": f"{len(snippets)} snippets · {sum(len(s.text) for s in snippets):,} chars"}

        yield {"step": "answering", "data": "Generating cited answer…"}

        history = [{"role": m.role, "content": m.content} for m in store.get_messages(self.db,session_id)[-2:]]

        llm_msgs = history + [{"role": "user", "content": f"## Sources\n\n{context_str}\n"}]
        
        answer = self._chat_completion(llm_msgs, user_query)

        planning_tokens = planning_tokens
        answer_tokens = answer["total_tokens"]
        total_tokens = planning_tokens + answer_tokens

        store.add_message(self.db, session_id, "user", user_query, self._count_tokens(user_query))
        store.add_message(self.db, session_id, "assistant", answer["text"], answer_tokens)
        store.save_turn(self.db,session_id, user_query,queries,urls,[s.url for s in snippets],answer["text"],planning_tokens,answer_tokens,total_tokens)
        store.update_session_tokens(self.db, session_id,planning_tokens, answer_tokens,total_tokens)

        all_msgs = store.get_messages(self.db,session_id) # Outputs a list with all messages within the sesion id

        if len(all_msgs) > 4:
            sp = ("Summarise this conversation in 3–5 sentences:\n\n" + "\n".join(f"{m.role}: {m.content[:300]}" for m in all_msgs[-4:]))
            summary = self._answer("User:\n" + sp)
            store.update_summary(self.db,session_id,summary['text'])

        yield {"step": "done", "data": "Complete", "answer": answer['text'], "snippets": snippets}















