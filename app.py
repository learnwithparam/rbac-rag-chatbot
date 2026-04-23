"""
App entry point
===============

Gradio UI wiring. Three tabs:

- Login:  authenticate → store session token + role in Gradio state
- Chat:   role-gated RAG Q&A
- Admin:  user management + document upload (admin role only)

Run with:
    uv run python app.py
"""

from __future__ import annotations

import logging

import gradio as gr

from config import (
    GRADIO_SERVER_NAME,
    GRADIO_SERVER_PORT,
    RATE_LIMIT_MAX_REQUESTS,
    RATE_LIMIT_WINDOW_SECONDS,
    ROLES,
)
from rag_chat import RAGChat
from rate_limiter import RateLimiter
from sample_data import add_sample_documents
from user_auth import UserAuth
from utils.llm_provider import get_llm_provider
from vector_store import VectorDocumentStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Bootstrap
# ---------------------------------------------------------------------------
provider = get_llm_provider()
logger.info("LLM provider ready: %s", provider.__class__.__name__)

user_auth = UserAuth()
doc_store = VectorDocumentStore()
rag_chat = RAGChat(provider, doc_store)
rate_limiter = RateLimiter()

if not any(doc_store.list_documents(role) for role in ROLES):
    add_sample_documents(doc_store)


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------
def login_user(username: str, password: str):
    if not username or not password:
        return "", "", "", "Enter a username and password."
    result = user_auth.authenticate(username, password)
    if result:
        token, role = result
        return token, username, role, f"Logged in as `{username}` with role `{role}`."
    return "", "", "", "Login failed. Check your credentials or wait if your account is locked."


def logout(token: str):
    if token:
        user_auth.logout(token)
    return "", "", "", "Logged out."


def update_user_info(token: str, user: str, role: str):
    if not token or not user or not role:
        return "Please log in first.", "No documents available."

    session = user_auth.validate_session(token)
    if not session:
        return "Session expired. Please log in again.", "No documents available."

    docs = doc_store.list_documents(role)
    doc_text = (
        "## Available Documents\n" + "\n".join(f"- {d}" for d in docs)
        if docs
        else "No documents available for your role."
    )
    return f"## Logged in as: {user} (Role: {role})", doc_text


def respond(token: str, user: str, role: str, question: str, history):
    if history is None:
        history = []

    if not token or not user or not role:
        return history + [[question or "", "Please log in first."]], "Not logged in."

    session = user_auth.validate_session(token)
    if not session:
        return (
            history + [[question or "", "Your session has expired. Please log in again."]],
            "Session expired.",
        )

    if not rate_limiter.check_rate_limit(user):
        limit_msg = (
            f"Rate limit exceeded. Limit is {RATE_LIMIT_MAX_REQUESTS} requests "
            f"per {RATE_LIMIT_WINDOW_SECONDS} seconds."
        )
        return history + [[question, "Rate limit exceeded. Please try again shortly."]], limit_msg

    if not question:
        return history, f"Requests remaining: {rate_limiter.remaining(user)}"

    answer = rag_chat.chat(role, question)
    remaining_msg = (
        f"Requests remaining: {rate_limiter.remaining(user)} "
        f"per {RATE_LIMIT_WINDOW_SECONDS}s"
    )
    return history + [[question, answer]], remaining_msg


def clear_chat():
    return [], ""


def check_admin_panel(token: str, role: str):
    if not token:
        return "## Admin Panel\nPlease log in first."
    if not user_auth.validate_session(token):
        return "## Admin Panel\nSession expired. Please log in again."
    if role != "admin":
        return "## Admin Panel\nAdmin privileges required."
    return "## Admin Panel\nYou have admin access. Use the sections below."


def add_new_user(token: str, current_role: str, username: str, password: str, role: str):
    if not token or current_role != "admin":
        return "Admin privileges required."
    if not user_auth.validate_session(token):
        return "Session expired."
    if not username or not password or role not in ROLES:
        return "Username, password, and a valid role are required."

    ok = user_auth.add_user(username, password, role)
    return f"Added user `{username}` with role `{role}`." if ok else f"Failed to add `{username}` (maybe already exists)."


def list_all_users(token: str, current_role: str):
    if not token or current_role != "admin":
        return "Admin privileges required."
    if not user_auth.validate_session(token):
        return "Session expired."
    users = user_auth.list_users()
    lines = [f"- `{username}`: {role}" for username, role in users.items()]
    return "## Users\n" + "\n".join(lines) if lines else "No users."


def add_new_document(token: str, current_role: str, title: str, role: str, content: str):
    if not token or current_role != "admin":
        return "Admin privileges required."
    if not user_auth.validate_session(token):
        return "Session expired."
    if not title or role not in ROLES or not content:
        return "Title, role, and content are required."

    ok = doc_store.add_document(role, title, content)
    return f"Added document `{title}` for role `{role}`." if ok else "Failed to add document."


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------
with gr.Blocks(title="RBAC RAG Chatbot") as demo:
    session_token = gr.State("")
    current_user = gr.State("")
    current_role = gr.State("")

    gr.Markdown(
        "# RBAC RAG Chatbot\n"
        "Role-gated document Q&A. Log in, ask questions against your role's documents, "
        "and (if you're an admin) manage users and documents."
    )

    with gr.Tab("Login"):
        gr.Markdown("## User Login")
        username = gr.Textbox(label="Username", placeholder="finance_user")
        password = gr.Textbox(label="Password", type="password", placeholder="finance123")
        login_msg = gr.Markdown("")

        login_btn = gr.Button("Login", variant="primary")
        login_btn.click(
            fn=login_user,
            inputs=[username, password],
            outputs=[session_token, current_user, current_role, login_msg],
        )

        logout_btn = gr.Button("Logout")
        logout_btn.click(
            fn=logout,
            inputs=[session_token],
            outputs=[session_token, current_user, current_role, login_msg],
        )

        gr.Markdown(
            "**Seeded logins**  \n"
            "- `admin` / `admin123`  \n"
            "- `finance_user` / `finance123`  \n"
            "- `engineering_user` / `engineering123`"
        )

    with gr.Tab("Chat"):
        user_info = gr.Markdown("Please log in first.")
        doc_list = gr.Markdown("No documents available.")

        session_token.change(
            fn=update_user_info,
            inputs=[session_token, current_user, current_role],
            outputs=[user_info, doc_list],
        )

        chat_interface = gr.Chatbot(height=400, label="Chat")
        query = gr.Textbox(label="Your question", placeholder="Ask about your role's documents")
        send_btn = gr.Button("Send", variant="primary")
        clear_btn = gr.Button("Clear")
        rate_limit_info = gr.Markdown("")

        send_btn.click(
            fn=respond,
            inputs=[session_token, current_user, current_role, query, chat_interface],
            outputs=[chat_interface, rate_limit_info],
            queue=False,
        ).then(fn=lambda: "", inputs=None, outputs=[query])

        clear_btn.click(fn=clear_chat, inputs=None, outputs=[chat_interface, rate_limit_info])

    with gr.Tab("Admin"):
        admin_info = gr.Markdown("Admin panel — log in as an admin to access.")
        session_token.change(
            fn=check_admin_panel,
            inputs=[session_token, current_role],
            outputs=[admin_info],
        )

        with gr.Accordion("User Management", open=False):
            new_user = gr.Textbox(label="New Username")
            new_pass = gr.Textbox(label="New Password", type="password")
            new_role = gr.Dropdown(label="Role", choices=ROLES, value="finance")
            add_user_btn = gr.Button("Add User")
            user_result = gr.Markdown("")

            add_user_btn.click(
                fn=add_new_user,
                inputs=[session_token, current_role, new_user, new_pass, new_role],
                outputs=[user_result],
            )

            list_users_btn = gr.Button("List Users")
            user_list = gr.Markdown("")
            list_users_btn.click(
                fn=list_all_users,
                inputs=[session_token, current_role],
                outputs=[user_list],
            )

        with gr.Accordion("Document Management", open=False):
            doc_title = gr.Textbox(label="Document Title")
            doc_role = gr.Dropdown(label="Document Role", choices=ROLES, value="finance")
            doc_content = gr.Textbox(label="Document Content", lines=10)
            add_doc_btn = gr.Button("Add Document")
            doc_result = gr.Markdown("")

            add_doc_btn.click(
                fn=add_new_document,
                inputs=[session_token, current_role, doc_title, doc_role, doc_content],
                outputs=[doc_result],
            )


if __name__ == "__main__":
    demo.launch(
        server_name=GRADIO_SERVER_NAME,
        server_port=GRADIO_SERVER_PORT,
        share=False,
    )
