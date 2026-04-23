"""
RAG chat
========

Role-aware retrieval-augmented generation. The role is passed all the way
from the Gradio session state down into `search_documents` so the vector
store itself enforces the access wall. The system prompt also embeds the
role so the model knows the persona it's answering as.
"""

from __future__ import annotations

import logging

from utils.llm_provider import LLMProvider
from vector_store import VectorDocumentStore

logger = logging.getLogger(__name__)


class RAGChat:
    def __init__(self, provider: LLMProvider, doc_store: VectorDocumentStore) -> None:
        self.provider = provider
        self.doc_store = doc_store

    def chat(self, role: str, query: str) -> str:
        docs = self.doc_store.search_documents(role, query, top_k=3)
        if not docs:
            return "I couldn't find any relevant documents to help answer your question."

        context = "\n\n".join(
            f"Document: {doc['title']}\n{doc['content']}" for doc in docs
        )

        system_prompt = (
            f"You are a helpful assistant with access to {role} documents.\n"
            f"Answer the user's question based only on the retrieved documents.\n"
            f"If the documents don't contain the information needed, say so clearly.\n"
            f"Use a professional, helpful tone appropriate for a {role} professional."
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": f"Retrieved documents:\n{context}\n\nQuestion: {query}",
            },
        ]

        try:
            return self.provider.chat(messages, temperature=0.2, max_tokens=800)
        except Exception as e:
            logger.error("Error generating response: %s", e)
            return f"I encountered an error while generating a response: {e}"
