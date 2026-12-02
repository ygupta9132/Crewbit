# Crewbit

A modular HR automation platform combining advanced AI (using FastAPI, LLMs/Ollama, and React) to answer employee queries and automate HR workflows.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Prerequisites](#prerequisites)
- [Project Structure Overview](#project-structure-overview)
- [Setup Instructions](#setup-instructions)
- [Running the Backends and Frontend](#running-the-backends-and-frontend)
- [Using the Application](#using-the-application)
- [Ollama Model Management Notes](#ollama-model-management-notes)
- [Stopping the Application](#stopping-the-application)
- [Features](#features)
- [Support & Contributions](#support--contributions)
- [License](#license)

---

## Project Overview

Crewbit answers employee HR questions from your own policy PDFs. Every answer is built from the indexed documents and cited back to its file and page, and retrieval is gated on a relevance score: when nothing in the policies is close enough to the question, the API refuses rather than hand an empty context to the model and let it improvise a policy. Sentiment is used only to set the tone of the reply and is optional.

Built with Python (FastAPI) for retrieval and the model, Node.js (Express, MongoDB) for accounts and authentication, and React for the frontend. The language model runs locally through Ollama, so policy documents never leave the machine.

---

## Prerequisites

1. Install **Python 3.11+**  
   - [https://www.python.org/downloads/](https://www.python.org/downloads/)

2. Install **Node.js (LTS) & npm**  
   - [https://nodejs.org/](https://nodejs.org/)

3. Install **Ollama CLI**  
   - [https://ollama.com/docs/install](https://ollama.com/docs/install)  
   - Ensure Ollama CLI is in your PATH.

4. Confirm installations:

python --version
node --version
npm --version
ollama --version

If not recognized, install or fix your PATH.

---
``` bash

Crewbit/
│
├── backend/
│   ├── main.py               # FastAPI backend entry point
│   ├── requirements.txt      # Python dependencies
│   ├── hr_agent.py           # Core HR AI logic
│   ├── sentiment.py          # Sentiment analysis module
│   ├── vectorstore.py        # Vector database utilities
│   └── ...                   # Additional backend modules
│
├── frontend/
│   ├── package.json          # React app dependencies
│   ├── package-lock.json     # Locked dependency versions
│   ├── public/               # Static assets (index.html, favicon, etc.)
│   ├── src/                  # React components, pages, and API calls
│   └── README.md             # (Optional) frontend guide
│
├── setup.bat                 # Windows setup script for dependencies & Ollama models
└── README.md                 # Main setup and usage guide (this file)


```
---

## Setup Instructions

1. Open Command Prompt or PowerShell in the project root:  
   `HR-AI-AGENT/`

2. Run the setup script:
   - `.\setup.bat`    (PowerShell)
   - `setup.bat`      (Command Prompt)

3. The script will:
   - Verify Ollama CLI is installed.
   - Pull required Ollama models:
       - llama3.2
       - mxbai-embed-large
   - Create a Python virtual environment at `backend/venv`.
   - Install backend Python dependencies.
   - Install frontend Node.js dependencies.

4. If any errors occur (e.g., Ollama missing), follow on-screen instructions and rerun as needed.

---

## Running the Backends and Frontend

### 1. FastAPI Backend Server (AI API)

cd backend
call venv\Scripts\activate
uvicorn main:app --reload --port 9001

- Access at: http://localhost:9001

### 2. Express Backend with MongoDB

cd backend
npm run dev

- Access at: http://localhost:8000

### 3. Frontend (React App)

cd frontend
npm start

- App opens at: http://localhost:3000

---

## Using the Application

- The app frontend: http://localhost:3000
- Key navigation:
  - Upload multiple HR policy PDFs (“HR Policy Upload” page)
  - Query policies (“Employee Query” page)
- Uploaded PDFs stored in: `backend/policy_uploads/`
- Embedded data stored at: `backend/chrome_langchain_db/`

---

## API

Both routes are on the FastAPI service (port 9001).

### `POST /upload-policy`

Multipart, field `file`, PDF only. Saves the file and indexes it.

```json
{ "status": "success", "filename": "Sample-HR-Policy.pdf",
  "saved_as": "./policy_uploads/<uuid>-Sample-HR-Policy.pdf", "chunks_indexed": 8 }
```

### `POST /ask-query`

```json
{ "question": "how much leave carries over?" }
```

Answered, when retrieval clears the threshold:

```json
{ "answer": "...", "grounded": true,
  "sources": [{ "source": "Sample-HR-Policy.pdf", "page": 4, "score": 0.82 }] }
```

Refused, when it does not. Note `grounded: false` and the empty source list.
The model is not called in this case:

```json
{ "answer": "I could not find anything in the uploaded HR policies ...",
  "grounded": false, "sources": [] }
```

A failing vector store or model server returns 502 rather than a made-up
answer. The threshold is `RETRIEVAL_SCORE_THRESHOLD`, default 0.35.

## Tests

```
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
.venv/Scripts/python -m pytest tests/ -q
```

They stub the vector store and the model, so neither Ollama nor ChromaDB has to
be running. What they cover is the part this project adds: chunk metadata, the
relevance gate, the refusal path and the error paths.

## Ollama Model Management Notes

- Ollama CLI and required models must run on the backend server’s machine.
- Models power vector search and answers.
- List installed models:


- Pull/update models:

ollama pull <model-name>


- More info: https://ollama.com/docs

---

## Stopping the Application

- Stop any backend (FastAPI/Node) or frontend: **Ctrl+C** in its terminal.

---

## Features

- Employee questions answered from your own policy PDFs, every answer carrying
  the file and page it came from
- **Refuses rather than guesses.** Retrieval runs first and its best match must
  clear a relevance threshold. Below it the model is never called at all, because
  an invented HR policy is worse than an admission of ignorance
- Policy PDFs are chunked with source and page metadata on upload and indexed
  into ChromaDB
- Everything runs locally on Ollama: no policy text and no employee question
  leaves the machine
- Sentiment of a question sets the tone of the reply, and degrades to a neutral
  tone when the model is unavailable
- Modular backend (FastAPI + Node) and a React UI

---

## Support & Contributions

- Contributions are welcome! Open issues or submit PRs for improvements.
- For support, create a GitHub issue or contact your maintainer.

---

## License

MIT License.  
See `LICENSE` file for details.

---

Thank you for using the HR AI Agent!
