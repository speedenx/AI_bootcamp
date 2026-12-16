# How to use Course Notes Tutor

This guide walks you through the app from a fresh start to a finished quiz. If you haven't installed it yet, follow **Setup Instructions** in the [README](../README.md) first.

## 1. Start the app

Open a terminal in the project folder and run this one line (it works in both PowerShell and Command Prompt):

```
.venv\Scripts\python.exe app.py
```

It uses the project's own Python, which has all the libraries installed. (If you type plain `python app.py` without activating the virtual environment first, you'll get `No module named 'gradio'`.)

When you see `Running on local URL: http://127.0.0.1:7860`, open that address in your browser. Leave the PowerShell window open: closing it stops the app. Press **Ctrl + C** in that window when you're done.

If a **Setup needed** line appears at the top of the page, your `.env` file is missing or has no key. Fix it, then restart the app.

## 2. Load your notes

At the top of the page there are two ways to give the tutor something to read:

- **Your own notes:** drag one or more PDF, `.txt` or `.md` files into the upload box (or click it to browse), then click **Index my notes**.
- **The demo notes:** click **Load sample notes** to use the included 5-page ML101 lecture notes.

The status box on the right confirms what was loaded, for example `Loaded 1 file(s), 10 chunks: ML101_lecture_notes.pdf (5 pages)`. If a file can't be read (for example a scanned PDF with no text), it tells you which one and why, and still loads the others.

Indexing again replaces the previous notes, so upload all the files for one module together.

## 3. Ask questions (💬 Ask tab)

1. Type a question in **Ask a question about your notes** and press **Enter** or click **Ask**.
2. The answer appears in the chat. Facts end with a citation like **[ML101_lecture_notes.pdf p.4]**: that's the page to reread.
3. Click **Sources from your notes** under an answer to see the exact excerpts the tutor used.
4. Ask follow-ups naturally ("how can I reduce it?", "give me an example"). The tutor remembers the last two questions and answers.
5. Click **Clear chat** to start a fresh conversation (your notes stay loaded).

If you see **"I couldn't find that in your notes."**, the topic isn't in what you uploaded, or you used different words from your lecturer. Try the term from the slides.

Good questions to try with the sample notes:

- What is the difference between overfitting and underfitting?
- What happens if the learning rate is too large?
- When is recall more important than precision?
- Why do neural networks need activation functions?

## 4. Quiz yourself (📝 Quiz me tab)

1. **Topic:** type a topic (e.g. `gradient descent`) or leave it blank to cover all your notes.
2. **Questions:** drag the slider (1 to 10).
3. **Difficulty:** Easy tests definitions, Medium asks you to explain or compare, Hard asks you to apply ideas to new examples.
4. Click **Generate quiz** and wait a few seconds.
5. Pick an answer for each question, then click **Check my answers** (scroll down if you have many questions).
6. You get a score, and for every question: whether you were right, the correct answer, a one-line explanation and the page it came from. Reread the cited pages for the ones you missed.

Click **Generate quiz** again for a new set of questions on the same topic.

## 5. Messages you might see

| Message | What to do |
|---|---|
| No Groq API key found | Copy `.env.example` to `.env`, paste your key after `GROQ_API_KEY=`, restart the app. |
| Groq rejected the API key | The key is wrong or was deleted. Make a new one at console.groq.com/keys. |
| Free-tier rate limit was reached | Wait about a minute, then try again. |
| Could not reach Groq | Check your internet connection. |
| No text found in 'file.pdf' | The PDF is scanned images. Export your slides as a normal PDF, or copy the text into a `.txt` file. |
| The AI's quiz came back in the wrong format | Rare. Click **Generate quiz** again. |
| Groq refused the request ... model was retired | Put a current model name from console.groq.com/docs/models in `.env` as `GROQ_MODEL=...`. |

## 6. Tips for best results

- Upload text-based PDFs (exported from PowerPoint, Google Slides or Word), not phone photos of pages.
- Use the same words your lecturer used. The search matches words, not meanings.
- Ask one thing at a time; short, specific questions get the best citations.
- For a full revision session: ask about each lecture's key terms, then run a Medium quiz with the topic blank.

## 7. Changing how the tutor behaves

The AI's behaviour is set by two named constants at the top of `app.py`:

- `TUTOR_SYSTEM_PROMPT`: how answers are written (notes only, cite every fact, under 200 words, refuse off-topic requests).
- `QUIZ_SYSTEM_PROMPT`: how quiz questions are written (4 options, one correct, plausible wrong answers, JSON format).

Edit the text, save, and restart the app to see the change. Other settings (`TOP_K`, `HISTORY_TURNS`, `MAX_QUESTIONS`) are just below the prompts.
