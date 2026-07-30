# AI Coding Agent

An autonomous AI coding agent built in Python 3.11+ that explores an existing Node.js codebase, understands its architecture, creates an implementation plan, and modifies the code to fulfil a product requirement — all with minimal human guidance.

## 🎯 Objective

Given only the request:

> *"Improve the application so users can better organise and search their notes."*

The agent autonomously:
1. Explores the [node-easy-notes-app](https://github.com/callicoder/node-easy-notes-app) repository
2. Identifies relevant files (model, controller, routes, config)
3. Creates an execution plan (tags, categories, search)
4. Modifies the codebase while preserving existing functionality
5. Summarises all changes

---

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────────┐
│                   main.py (CLI)                      │
│         Parses args, validates inputs, runs agent    │
└──────────────────────┬───────────────────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────────────────┐
│              agent.py (CodingAgent)                  │
│         ReAct Loop: Reason → Act → Observe           │
│                                                      │
│  ┌─────────┐    ┌──────────┐    ┌──────────────┐    │
│  │ Explore  │ →  │   Plan   │ →  │   Execute    │    │
│  │  Phase   │    │  Phase   │    │   Phase      │    │
│  └─────────┘    └──────────┘    └──────────────┘    │
└──────────┬───────────────────────────┬───────────────┘
           │                           │
           ▼                           ▼
┌─────────────────────┐   ┌────────────────────────────┐
│   llm_client.py     │   │       tools.py             │
│   Google Gemini     │   │  • list_directory          │
│   Function Calling  │   │  • read_file               │
│                     │   │  • write_file              │
│                     │   │  • search_in_files         │
│                     │   │  • run_command             │
└─────────────────────┘   └────────────────────────────┘
```

### Components

| File | Purpose |
|------|---------|
| `main.py` | CLI entry point — parses arguments, validates config, launches the agent |
| `agent.py` | Core ReAct loop — orchestrates explore → plan → execute → summarise |
| `llm_client.py` | Google Gemini wrapper — handles conversation history & function calling |
| `tools.py` | Tool registry — 5 tools the agent can invoke (list, read, write, search, command) |
| `config.py` | Configuration — API key, model name, temperature, max iterations |

---

## 🔄 Agent Workflow

### Phase 1: Explore
The agent uses `list_directory` and `read_file` to discover and understand:
- Project structure (directories, file layout)
- `package.json` (dependencies, scripts)
- `server.js` (Express app setup, middleware, DB connection)
- `app/models/note.model.js` (Mongoose schema)
- `app/controllers/note.controller.js` (CRUD logic)
- `app/routes/note.routes.js` (API endpoints)
- `config/database.config.js` (MongoDB connection string)

### Phase 2: Plan
After exploration, the LLM outputs a numbered plan. For the given request, a typical plan includes:
1. Add `tags` (array) and `category` (string) fields to the Note model
2. Add a MongoDB text index on `title` and `content` for full-text search
3. Update the controller to handle tags/category in create and update
4. Add search, filter-by-tag, and filter-by-category endpoints
5. Register new routes

### Phase 3: Execute
The agent uses `write_file` to modify:
- **Model** — Adds `tags`, `category`, and text index
- **Controller** — Updates CRUD + adds `search`, `findByTag`, `findByCategory`
- **Routes** — Registers new GET endpoints for search and filtering

### Phase 4: Summarise
The agent outputs a markdown summary of every file changed, what was modified, and how to test the new features. This summary is saved to `CHANGES_SUMMARY.md`.

---

## 🔍 How the Repository Is Explored

The agent uses a **breadth-first discovery** approach:

1. `list_directory(repo_root)` → discovers top-level structure
2. `read_file(package.json)` → understands dependencies and project metadata
3. `read_file(server.js)` → understands app bootstrap, middleware, DB connection
4. `list_directory(app/)` → discovers MVC structure (models/, controllers/, routes/)
5. `read_file` on each source file → reads model schema, controller logic, route definitions
6. `read_file(config/database.config.js)` → understands DB configuration

The agent decides the exploration order autonomously based on LLM reasoning. It typically starts with the root, then follows `require()` / `import` chains to find dependent files.

---

## 🚀 Quick Start

### Prerequisites
- Python 3.11+
- A Google Gemini API key ([get one free](https://aistudio.google.com/apikey))
- Git

### Setup

```bash
# Clone this repository
git clone <this-repo-url>
cd agent

# Clone the target repository
git clone https://github.com/callicoder/node-easy-notes-app.git

# Install Python dependencies
pip install -r requirements.txt

# Set your API key
export GEMINI_API_KEY="your-api-key-here"    # Linux/Mac
set GEMINI_API_KEY=your-api-key-here          # Windows CMD
$env:GEMINI_API_KEY="your-api-key-here"       # PowerShell
```

### Run

```bash
# Run with defaults (uses ./node-easy-notes-app and Gemini provider)
python main.py

# Or specify the Groq provider (Free tier, highly recommended!)
python main.py --provider groq --api-key gsk_YOUR_GROQ_KEY

# Or specify a custom repo and request
python main.py --repo /path/to/repo --request "Add authentication to the API"
```

---

## 📋 Assumptions & Trade-offs

### Assumptions
- **MongoDB text indexes** are available (MongoDB 2.6+) — used for full-text search
- The agent writes **complete files** rather than diffs to avoid merge conflicts
- Gemini 2.0 Flash is used for speed and cost (free tier eligible)
- The target repo uses **CommonJS** (`require`/`module.exports`), so the agent writes in the same style

### Trade-offs
| Decision | Rationale |
|----------|-----------|
| **ReAct loop** vs. hard-coded pipeline | ReAct is more flexible — the LLM can adapt to unexpected repo structures |
| **Gemini** vs. OpenAI/Claude | Free tier availability and native function calling; easily swappable |
| **Full-file writes** vs. surgical diffs | Simpler and more reliable; avoids off-by-one errors in line-based patching |
| **No AST parsing** | Keeps the agent simple; LLM understands code well enough for small repos |
| **Max 40 iterations** | Safety bound to prevent infinite loops; typical runs use 8–15 iterations |

### What the Agent Adds to the Notes App
1. **Tags** — `tags: [String]` array on each note for flexible labelling
2. **Categories** — `category: String` field for grouping notes
3. **Full-text search** — `GET /notes/search?q=keyword` using MongoDB text index
4. **Filter by tag** — `GET /notes/tag/:tagName`
5. **Filter by category** — `GET /notes/category/:categoryName`
6. **Backward compatible** — All existing endpoints (`POST /notes`, `GET /notes`, `GET /notes/:id`, `PUT /notes/:id`, `DELETE /notes/:id`) continue to work unchanged

---

## 🧪 Testing the Changes

After the agent runs, you can test the modified app:

```bash
cd node-easy-notes-app
npm install
# Make sure MongoDB is running
node server.js
```

```bash
# Create a note with tags and category
curl -X POST http://localhost:3000/notes \
  -H "Content-Type: application/json" \
  -d '{"title":"Meeting Notes","content":"Discuss Q3 goals","tags":["work","meetings"],"category":"Work"}'

# Search notes
curl http://localhost:3000/notes/search?q=goals

# Filter by tag
curl http://localhost:3000/notes/tag/work

# Filter by category
curl http://localhost:3000/notes/category/Work

# Existing endpoints still work
curl http://localhost:3000/notes
```

---

## 📁 Project Structure

```
agent/
├── main.py              # CLI entry point
├── agent.py             # Core ReAct agent loop
├── llm_client.py        # Gemini API wrapper
├── tools.py             # Tool implementations (5 tools)
├── config.py            # Configuration
├── requirements.txt     # Python dependencies
├── README.md            # This file
├── CHANGES_SUMMARY.md   # Generated after agent run
└── node-easy-notes-app/ # Target repo (cloned separately)
    ├── server.js
    ├── package.json
    ├── config/
    │   └── database.config.js
    └── app/
        ├── models/
        │   └── note.model.js
        ├── controllers/
        │   └── note.controller.js
        └── routes/
            └── note.routes.js
```

---

## 📜 License

MIT
