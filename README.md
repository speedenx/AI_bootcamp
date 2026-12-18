# NoteSage 📚

## 1. Project Title and Description

**NoteSage** is a study app that answers questions **only from your own lecture notes** (PDF, .txt or .md), cites the file and page for every answer, and generates multiple-choice practice quizzes that it marks for you. It is for students revising for tests and exams from their own course material.

## 2. Problem Statement

When revising, students spend more time *finding* where a topic was covered across 100+ pages of lecture slides than actually understanding it. General chatbots answer from the internet instead of the student's own module, may contradict what the lecturer taught, and cannot point to the page to reread. NoteSage keeps the AI grounded in the uploaded notes, shows its sources, and turns the same notes into practice questions.

## 3. Technology Stack

| Part | Used |
|---|---|
| Language | Python 3.10+ (tested on 3.11 and 3.14) |
| AI API | [Groq API](https://console.groq.com) (free tier), default model `openai/gpt-oss-120b` |
| Libraries | `groq`, `gradio` (web UI), `pypdf` (reads PDF text), `python-dotenv` (loads the API key), `truststore` (uses the OS certificate store for HTTPS) |
| Retrieval | BM25 keyword ranking written in plain Python (`notes_index.py`), no vector database needed |

**How it works:** upload notes → each page is split into overlapping chunks tagged with file name and page number → for each question the 5 best-matching chunks are found with BM25 → only those excerpts plus the system prompt are sent to the Groq LLM → the answer comes back with `[file p.N]` citations. Quizzes use Groq's JSON mode, are validated, and have their options shuffled before they are shown.

The two system prompts, `TUTOR_SYSTEM_PROMPT` and `QUIZ_SYSTEM_PROMPT`, are named constants at the top of [`app.py`](app.py).

## 4. Setup Instructions

You need Python 3.10 or newer (tested on 3.11 and 3.14) and a free Groq API key.

1. **Clone the repository**
   ```bash
   git clone https://github.com/speedenx/AI_bootcamp.git
   cd AI_bootcamp
   ```
2. **Create and activate a virtual environment** (recommended)
   ```bash
   python -m venv .venv
   # Windows (PowerShell):
   .venv\Scripts\Activate.ps1
   # Windows (Command Prompt):
   .venv\Scripts\activate.bat
   # macOS / Linux:
   source .venv/bin/activate
   ```
3. **Install the dependencies**
   ```bash
   pip install -r requirements.txt
   ```
4. **Add your API key**: get a free key at <https://console.groq.com/keys>, copy the example file, then open `.env` and paste the key after `GROQ_API_KEY=`.
   ```bash
   # Windows:
   copy .env.example .env
   # macOS / Linux:
   cp .env.example .env
   ```
5. **Run the app** (with the virtual environment activated). On Windows you can skip steps 2 to 5: just double-click `run.bat`, which creates the environment, installs everything, asks for your key the first time and opens the app in your browser.
   ```bash
   python app.py
   ```
   If you see `ModuleNotFoundError: No module named 'gradio'`, the virtual environment isn't active. Run `.venv\Scripts\python.exe app.py` (Windows) or `.venv/bin/python app.py` (macOS/Linux) instead.
6. Open **http://127.0.0.1:7860** in your browser. Click **Load sample notes** to try it with the included ML101 lecture notes, or upload your own files and click **Index my notes**.

A full walkthrough of every feature is in [docs/HOW_TO_USE.md](docs/HOW_TO_USE.md).

## 5. Usage Examples

All examples use the bundled `sample_notes/ML101_lecture_notes.pdf` (click **Load sample notes**). Outputs are real responses from the app; the AI's wording changes slightly each run.

**Example 1: a question that is in the notes (Ask tab)**

> **Input:** What is the difference between overfitting and underfitting?
>
> **Output:**
> - **Underfitting** occurs when the model is too simple to capture the underlying pattern in the data, leading to poor performance on both training and new data (high bias).
> - **Overfitting** happens when the model learns the training data, including its random noise, too closely, giving very low training error but high error on unseen data (high variance).
>
> Underfitting: "A model underfits when it is too simple to capture the pattern in the data. It performs badly on both the training set and new data. This is described as high bias." [ML101_lecture_notes.pdf p.4]
>
> ▸ Sources from your notes (expandable list of the excerpts used)

**Example 2: a follow-up question (Ask tab, same chat)**

> **Input:** How can I reduce it?
>
> **Output:** You can reduce overfitting by: collecting more training data, choosing a simpler model, applying regularisation (e.g. L2), using dropout in neural networks, and early stopping when validation loss stops improving. [ML101_lecture_notes.pdf p.4]

The app remembers the last two turns, so "it" is understood as overfitting.

**Example 3: a question that is NOT in the notes (Ask tab)**

> **Input:** Who won the World Cup in 2022?
>
> **Output:** I couldn't find that in your notes. Your notes do cover model evaluation methods such as validation sets, test sets, and K-fold cross-validation.

The tutor refuses to guess instead of answering from general knowledge.

**Example 4: a practice quiz (Quiz me tab)**

> **Input:** Topic `gradient descent`, 5 questions, Medium
>
> **Output (first question, then after clicking Check my answers):**
>
> **Q1. Why might a learning rate that is too large cause the loss to increase during training?**
> A. It causes updates to overshoot the minimum · B. It prevents the use of mini-batches · C. It reduces the number of epochs needed · D. It makes the gradient computation inaccurate
>
> **Q1: ✅ Correct.** The notes state that a too-large learning rate makes updates overshoot the minimum, causing the loss to bounce around or increase. *[ML101_lecture_notes.pdf p.3]*

**Example 5: error handling**

| Situation | What the app shows |
|---|---|
| No `.env` file / no key | ⚠️ No Groq API key found. Copy .env.example to .env, paste your key ... then restart the app. |
| Wrong key | ⚠️ Groq rejected the API key. Check GROQ_API_KEY in your .env file. |
| No internet | ⚠️ Could not reach Groq. Check your internet connection and try again. |
| Free-tier limit hit | ⚠️ Groq's free-tier rate limit was reached. Wait about a minute and try again. |
| Empty AI reply / broken quiz JSON | ⚠️ The AI returned an empty response ... / The AI's quiz came back in the wrong format. Click Generate again. |
| Scanned PDF with no text | ⚠️ No text found in 'file.pdf'. If it is a scanned PDF (photos of pages), it needs OCR first ... |
| Asking before uploading notes | Upload your lecture notes (or click **Load sample notes**) before asking a question. |

## 6. Known Limitations

- **Keyword search, not meaning search.** BM25 matches words, so a question phrased with very different words from the notes (e.g. "when the model memorises" instead of "overfitting") may miss the right page. Using the lecturer's terms works best.
- **Scanned PDFs are not supported.** Slides exported as images have no text layer, so the app reports "No text found" instead of reading them (no OCR). Diagrams and equations are read as plain text only.
- **Notes are kept in memory only.** Uploaded notes, chat history and quiz scores are lost when the app is restarted.
- **Free-tier limits.** Groq's free tier limits requests per minute, so many fast questions in a row may show the rate-limit message.

## 7. Future Improvements

- Add embedding-based (semantic) search alongside BM25 so questions phrased differently from the notes still find the right page, plus OCR for scanned slides.
- Save quiz results between sessions to track weak topics and generate a "what to revise next" summary.

---

### Project structure

```
app.py               Gradio UI, system prompts, Groq calls, quiz logic and error handling
notes_index.py       PDF/text loading, chunking with page numbers, BM25 search
sample_notes/        ML101 sample lecture notes used for the demo
docs/HOW_TO_USE.md   Step-by-step user guide
requirements.txt     Python dependencies
run.bat              Windows one-click launcher (setup + start)
.env.example         Template for the API key (copy to .env)
```

### Security

The API key is read from `.env`, which is listed in `.gitignore` and never committed. Only `.env.example` (with a placeholder) is in the repository.
