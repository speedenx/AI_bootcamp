"""
NoteSage - ask questions about your own lecture notes and get quizzed on them.

Upload lecture PDFs (or .txt / .md notes). The app finds the most relevant parts of your
notes for each question, sends only those parts to a Groq-hosted LLM, and returns an
answer that cites the file and page it came from. It can also generate a multiple-choice
practice quiz from the notes and mark your answers.

Run:  python app.py   then open http://127.0.0.1:7860
"""

import json
import os
import random

# Use the Windows/macOS certificate store for HTTPS. This fixes
# "CERTIFICATE_VERIFY_FAILED" on PCs where antivirus software scans HTTPS traffic.
try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

import gradio as gr
import groq
import httpx
from dotenv import load_dotenv

from notes_index import NotesIndex, NotesIndexError

load_dotenv()

# ── System prompts (the main "design" of the AI's behaviour) ──────────────────

TUTOR_SYSTEM_PROMPT = """You are NoteSage, a patient study tutor for a university student.
You answer questions using ONLY the excerpts from the student's own course notes that are given to you.

Rules:
1. Ground every claim in the excerpts. After each fact, cite where it came from using the label
   shown above that excerpt, in plain square brackets, e.g. [lecture3.pdf p.4].
2. If the excerpts do not contain the answer, say exactly: "I couldn't find that in your notes."
   Then, in one sentence, name a related topic that the excerpts DO cover, if there is one.
   Never fill gaps with outside knowledge (not even well-known facts or terms that the
   excerpts don't mention), and never invent page numbers.
3. Explain like a good tutor: start with a direct 1-2 sentence answer, then give a short
   explanation or example from the notes. Use simple language and bullet points where helpful.
4. Keep answers under 200 words unless the student asks for more detail.
5. If the student asks for something unrelated to studying their notes (e.g. jokes, homework
   for another subject, personal advice), politely say you can only help with the uploaded notes.
"""

QUIZ_SYSTEM_PROMPT = """You are NoteSage's quiz writer. You write multiple-choice practice
questions that test understanding of the student's course notes.

Rules:
1. Use ONLY facts stated in the excerpts provided. Every question must be answerable from them.
2. Each question has exactly four options labelled A, B, C, D and exactly one correct answer.
   Wrong options must be plausible (common misconceptions), not silly.
3. Mix recall questions with "why/how" understanding questions. Match the requested difficulty:
   easy = definitions and facts, medium = explain or compare, hard = apply to a new example.
4. For each question give a one-sentence explanation of the correct answer and the source label
   of the excerpt it came from (e.g. "lecture3.pdf p.4").
5. Reply with JSON only, in exactly this shape:
{"questions": [{"question": "...", "options": {"A": "...", "B": "...", "C": "...", "D": "..."},
  "answer": "B", "explanation": "...", "source": "lecture3.pdf p.4"}]}
"""

# ── Settings ───────────────────────────────────────────────────────────────────
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
TOP_K = 5                     # excerpts sent to the model per question
HISTORY_TURNS = 2             # previous Q&A pairs remembered for follow-up questions
MAX_QUESTIONS = 10            # largest quiz the UI can show
SAMPLE_NOTES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_notes")
NOT_FOUND_MESSAGE = "I couldn't find that in your notes."


class TutorError(Exception):
    """An error with a message that is safe and helpful to show the user."""


def get_client() -> groq.Groq:
    """Create a Groq client, or raise TutorError if the API key is missing."""
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key or api_key.startswith("your_"):
        raise TutorError(
            "No Groq API key found. Copy .env.example to .env, paste your key from "
            "https://console.groq.com/keys after GROQ_API_KEY=, then restart the app."
        )
    return groq.Groq(api_key=api_key, timeout=60, max_retries=1, http_client=_http_client())


_HTTP_CLIENT = None


def _http_client() -> httpx.Client:
    """Reuse one HTTP connection to Groq, connecting over IPv4.

    On networks where IPv6 is advertised but does not work, Python waits about
    20 seconds per IPv6 address before falling back to IPv4, which made every
    answer take 40+ seconds. Binding to 0.0.0.0 forces IPv4 straight away.
    Set GROQ_FORCE_IPV4=0 in .env to turn this off.
    """
    global _HTTP_CLIENT
    if _HTTP_CLIENT is None:
        force_ipv4 = os.getenv("GROQ_FORCE_IPV4", "1").strip() != "0"
        transport = httpx.HTTPTransport(local_address="0.0.0.0") if force_ipv4 else None
        _HTTP_CLIENT = groq.DefaultHttpxClient(transport=transport)
    return _HTTP_CLIENT


def call_llm(system_prompt: str, user_prompt: str, json_mode: bool = False,
             temperature: float = 0.2) -> str:
    """Send one request to the Groq API and return the reply text, raising TutorError on failure."""
    options = {}
    if json_mode:
        options["response_format"] = {"type": "json_object"}
    if "gpt-oss" in MODEL:
        options["reasoning_effort"] = "low"  # faster replies; the notes do the heavy lifting
    try:
        response = get_client().chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
            max_completion_tokens=4096,
            **options,
        )
    except groq.AuthenticationError:
        raise TutorError("Groq rejected the API key. Check GROQ_API_KEY in your .env file.")
    except groq.RateLimitError:
        raise TutorError("Groq's free-tier rate limit was reached. Wait about a minute and try again.")
    except groq.APITimeoutError:
        raise TutorError("Groq took too long to answer. Please try again.")
    except groq.APIConnectionError:
        raise TutorError("Could not reach Groq. Check your internet connection and try again.")
    except groq.BadRequestError as err:
        raise TutorError(
            f"Groq refused the request ({err.message}). If the model was retired, "
            "set GROQ_MODEL in .env to a current model from https://console.groq.com/docs/models."
        )
    except groq.APIStatusError as err:
        raise TutorError(f"Groq returned an error (HTTP {err.status_code}). Please try again shortly.")

    choices = response.choices or []
    text = (choices[0].message.content or "").strip() if choices else ""
    if not text:
        raise TutorError("The AI returned an empty response. Please rephrase and try again.")
    return text


def format_excerpts(chunks: list) -> str:
    """Turn retrieved chunks into a labelled context block for the prompt."""
    return "\n\n".join(f"[{c.citation()}]\n{c.text}" for c in chunks)


def format_sources(chunks: list) -> str:
    """Build a collapsible 'Sources' section listing the excerpts that were used."""
    lines = [f"- **{c.citation()}**: \"{c.text[:160]}...\"" for c in chunks]
    return "\n\n<details><summary>Sources from your notes</summary>\n\n" + "\n".join(lines) + "\n\n</details>"


def recent_history(history: list) -> str:
    """Return the last few Q&A turns as plain text so follow-up questions make sense."""
    turns = [m for m in history if m.get("role") in ("user", "assistant")][-HISTORY_TURNS * 2:]
    lines = []
    for message in turns:
        content = str(message.get("content", "")).split("<details>")[0].strip()
        lines.append(f"{message['role'].title()}: {content}")
    return "\n".join(lines)


def answer_question(question: str, history: list, index: NotesIndex) -> str:
    """Retrieve relevant notes for a question and ask the AI for a cited answer."""
    question = (question or "").strip()
    if not question:
        return "Please type a question about your notes."
    if index.is_empty():
        return "Upload your lecture notes (or click **Load sample notes**) before asking a question."

    # Include the previous question in the search so follow-ups like "why?" still find context.
    previous_questions = [m["content"] for m in history if m.get("role") == "user"][-1:]
    chunks = index.search(" ".join(previous_questions + [question]), TOP_K)
    if not chunks:
        return (f"{NOT_FOUND_MESSAGE} None of the words in your question appear in the uploaded notes. "
                "Try using the terms your lecturer used.")

    prompt = (
        f"Recent conversation:\n{recent_history(history) or '(none)'}\n\n"
        f"Excerpts from the student's notes:\n{format_excerpts(chunks)}\n\n"
        f"Student's question: {question}"
    )
    try:
        reply = call_llm(TUTOR_SYSTEM_PROMPT, prompt)
    except TutorError as err:
        return f"⚠️ {err}"
    reply = reply.replace("\u3010", "[").replace("\u3011", "]")  # some models use 【】 brackets
    if NOT_FOUND_MESSAGE.lower() in reply.lower():
        return reply
    return reply + format_sources(chunks)


def shuffle_options(question: dict) -> dict:
    """Shuffle a question's A-D options (LLMs tend to put the right answer in the same slot)."""
    letters = ["A", "B", "C", "D"]
    texts = [question["options"][k] for k in letters]
    correct_text = question["options"][question["answer"]]
    random.shuffle(texts)
    question["options"] = dict(zip(letters, texts))
    question["answer"] = letters[texts.index(correct_text)]
    return question


def parse_quiz(raw: str, wanted: int) -> list:
    """Parse and validate the quiz JSON from the AI, keeping only well-formed questions."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise TutorError("The AI's quiz came back in the wrong format. Click Generate again.")
    questions = data.get("questions", []) if isinstance(data, dict) else []
    valid = []
    for q in questions:
        options = q.get("options") if isinstance(q, dict) else None
        if (isinstance(options, dict) and set(options) == {"A", "B", "C", "D"}
                and q.get("answer") in options and q.get("question")):
            valid.append(shuffle_options(q))
    if not valid:
        raise TutorError("The AI didn't return any usable questions. Try a different topic or click Generate again.")
    return valid[:wanted]


def generate_quiz(topic: str, count: int, difficulty: str, index: NotesIndex) -> list:
    """Pick notes on the topic (or across all notes) and ask the AI to write a quiz."""
    if index.is_empty():
        raise TutorError("Upload your lecture notes (or click Load sample notes) before making a quiz.")
    topic = (topic or "").strip()
    chunks = index.search(topic, 6) if topic else index.sample_chunks(6)
    if not chunks:
        raise TutorError(f"Your notes don't seem to mention \"{topic}\". Try another topic, or leave it blank.")
    prompt = (
        f"Write {count} {difficulty} multiple-choice questions"
        f"{f' about {topic}' if topic else ' covering a range of topics'}.\n\n"
        f"Excerpts from the student's notes:\n{format_excerpts(chunks)}"
    )
    return parse_quiz(call_llm(QUIZ_SYSTEM_PROMPT, prompt, json_mode=True, temperature=0.7), count)


def grade_quiz(quiz: list, picks: list) -> str:
    """Compare the student's picks with the answer key and return a markdown report."""
    if not quiz:
        return "Generate a quiz first."
    score = 0
    lines = []
    for i, (q, pick) in enumerate(zip(quiz, picks), start=1):
        correct = q["answer"]
        chosen = (pick or "")[:1]
        right_text = f"{correct}. {q['options'][correct]}"
        source = q.get("source", "notes")
        if chosen == correct:
            score += 1
            lines.append(f"**Q{i}: ✅ Correct.** {q.get('explanation', '')} *[{source}]*")
        elif not chosen:
            lines.append(f"**Q{i}: ⏭️ Skipped.** Answer: {right_text}. {q.get('explanation', '')} *[{source}]*")
        else:
            lines.append(f"**Q{i}: ❌ You chose {chosen}.** Answer: {right_text}. "
                         f"{q.get('explanation', '')} *[{source}]*")
    percent = round(100 * score / len(quiz))
    if percent >= 80:
        verdict = "Great work!"
    elif percent >= 50:
        verdict = "Good effort. Review the pages cited below."
    else:
        verdict = "Worth another read. Start with the pages cited below."
    return f"### Score: {score} / {len(quiz)} ({percent}%) - {verdict}\n\n" + "\n\n".join(lines)


# ── Gradio user interface ─────────────────────────────────────────────────────

def ui_index_files(files, index):
    """Index uploaded files and report what worked and what failed."""
    if not files:
        return index, "Choose one or more PDF, .txt or .md files first."
    index = NotesIndex()  # uploading replaces the previous set of notes
    problems = []
    for f in files:
        path = f if isinstance(f, str) else f.name
        try:
            index.add_file(path)
        except NotesIndexError as err:
            problems.append(f"⚠️ {err}")
        except Exception as err:  # unexpected file problems must not crash the app
            problems.append(f"⚠️ Could not process '{os.path.basename(path)}': {err}")
    headline = ("✅ " + index.summary()) if not index.is_empty() else "❌ Nothing was indexed."
    return index, "\n\n".join([headline] + problems)


def ui_load_samples(index):
    """Load the bundled sample lecture notes so the app can be tried immediately."""
    index = NotesIndex()
    try:
        for name in sorted(os.listdir(SAMPLE_NOTES_DIR)):
            if name.lower().endswith((".pdf", ".txt", ".md")):
                index.add_file(os.path.join(SAMPLE_NOTES_DIR, name))
    except (OSError, NotesIndexError) as err:
        return index, f"⚠️ Could not load the sample notes: {err}"
    return index, "✅ " + index.summary()


def ui_chat(message, history, index):
    """Handle one chat message: show the question, then the tutor's answer."""
    history = history or []
    try:
        reply = answer_question(message, history, index)
    except Exception as err:  # last-resort guard so the UI never shows a crash
        reply = f"⚠️ Something unexpected went wrong: {err}"
    history = history + [{"role": "user", "content": message or ""},
                         {"role": "assistant", "content": reply}]
    return "", history


def ui_make_quiz(topic, count, difficulty, index):
    """Generate a quiz and fill the question radio buttons."""
    hidden = [gr.update(visible=False, value=None) for _ in range(MAX_QUESTIONS)]
    try:
        quiz = generate_quiz(topic, int(count), difficulty.lower(), index)
    except TutorError as err:
        return [], f"⚠️ {err}", "", *hidden
    except Exception as err:
        return [], f"⚠️ Something unexpected went wrong: {err}", "", *hidden
    updates = []
    for i in range(MAX_QUESTIONS):
        if i < len(quiz):
            q = quiz[i]
            updates.append(gr.update(visible=True, value=None, label=f"Q{i + 1}. {q['question']}",
                                     choices=[f"{k}. {q['options'][k]}" for k in "ABCD"]))
        else:
            updates.append(gr.update(visible=False, value=None))
    status = f"✅ {len(quiz)} question(s) ready. Pick your answers, then click **Check my answers**."
    return quiz, status, "", *updates


def build_ui():
    """Lay out the Gradio app: notes panel, Ask tab and Quiz tab."""
    with gr.Blocks(title="NoteSage", theme=gr.themes.Soft()) as demo:
        index_state = gr.State(NotesIndex())
        quiz_state = gr.State([])

        gr.Markdown("# 📚 NoteSage\nAsk questions about **your own lecture notes** and get "
                    "answers with page citations, or quiz yourself before the exam.")
        try:
            get_client()
        except TutorError as err:
            gr.Markdown(f"> ⚠️ **Setup needed:** {err}")

        with gr.Row():
            uploads = gr.File(label="1. Upload lecture notes (PDF, .txt, .md)", file_count="multiple",
                              file_types=[".pdf", ".txt", ".md"], scale=3)
            with gr.Column(scale=2):
                index_btn = gr.Button("Index my notes", variant="primary")
                sample_btn = gr.Button("Load sample notes")
                status = gr.Markdown("No notes loaded yet.")

        with gr.Tab("💬 Ask"):
            chatbot = gr.Chatbot(type="messages", height=420, label="Tutor")
            question = gr.Textbox(placeholder="e.g. What is the difference between overfitting and underfitting?",
                                  label="2. Ask a question about your notes")
            with gr.Row():
                ask_btn = gr.Button("Ask", variant="primary")
                clear_btn = gr.Button("Clear chat")

        with gr.Tab("📝 Quiz me"):
            with gr.Row():
                topic = gr.Textbox(label="Topic (leave blank to cover all notes)", placeholder="e.g. gradient descent")
                count = gr.Slider(1, MAX_QUESTIONS, value=5, step=1, label="Questions")
                difficulty = gr.Radio(["Easy", "Medium", "Hard"], value="Medium", label="Difficulty")
            quiz_btn = gr.Button("Generate quiz", variant="primary")
            quiz_status = gr.Markdown()
            radios = [gr.Radio(choices=[], visible=False, label=f"Q{i + 1}") for i in range(MAX_QUESTIONS)]
            check_btn = gr.Button("Check my answers")
            results = gr.Markdown()

        index_btn.click(ui_index_files, [uploads, index_state], [index_state, status])
        sample_btn.click(ui_load_samples, [index_state], [index_state, status])
        ask_btn.click(ui_chat, [question, chatbot, index_state], [question, chatbot])
        question.submit(ui_chat, [question, chatbot, index_state], [question, chatbot])
        clear_btn.click(lambda: [], None, chatbot)
        quiz_btn.click(ui_make_quiz, [topic, count, difficulty, index_state],
                       [quiz_state, quiz_status, results, *radios])
        check_btn.click(lambda quiz, *picks: grade_quiz(quiz, list(picks)), [quiz_state, *radios], results)
    return demo


if __name__ == "__main__":
    build_ui().launch()
