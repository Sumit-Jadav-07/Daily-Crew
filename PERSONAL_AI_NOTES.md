## 1. AI Was Writing My AI_NOTES.md

While working on the project, I noticed that OpenCode was writing `AI_NOTES.md` on its own.

I stopped it because the assignment asks me to explain the mistakes made by AI, how I found them and how I fixed them. These should be based on my own experience.

I decided to maintain a separate file called `PERSONAL_AI_NOTES.md` where I will write down the mistakes I find while working with AI.

**What I learned:** I should not let AI make decisions or write my personal observations for me. I should review its work and record my own experience.

## 2. Missing `.venv` Step Caused `ModuleNotFoundError` in `retriever.py`

In Part B, the AI shared BM25 retrieval scores as verified, without mentioning the exact command or environment needed to run it.

When I ran `python retriever.py` myself, it failed with `ModuleNotFoundError: No module named 'rank_bm25'` because `rank_bm25` was only installed inside `.venv`, not in my global Python.

I fixed this by activating `.venv` before running Part B scripts, and updating `retriever.py` to catch the import error and print the exact interpreter and commands that work.

**What I learned:** A result is only reproducible if the exact command and environment are written down, not assumed.

## 3. Overruling AI on the Part C Stack: Java + Spring Boot Instead of Python

The assignment allowed any language (mentioning Python or Node as easiest), and the JD looks for strong fundamentals in a language like JavaScript/TypeScript, Python, Java, or Dart. The AI suggested a quick Python `http.server` script so everything stayed in Python.

I overruled that and chose **Java 21 + Spring Boot 3.5** with `JdbcTemplate` and SQLite, because **Java is my core language**, not Python or Node.

To keep setup easy on any machine, I also committed the Maven wrapper (`mvnw` and `mvnw.cmd`) so anyone can run it without installing Maven globally.

**What I learned:** Choosing the language where you have strong fundamentals matters more than chasing a quick script in another language.
