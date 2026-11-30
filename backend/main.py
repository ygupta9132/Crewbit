import os
import uuid
import requests
import secrets
from dotenv import load_dotenv
from fastapi import FastAPI, File, UploadFile, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from starlette.responses import RedirectResponse, JSONResponse
import msal
from pydantic import BaseModel

import sentiment
from hr_agent import query_hr_agent
from vectorstore import citations, format_context, ingest_pdf, search

# ------------------ Load environment ------------------
load_dotenv()
CLIENT_ID = os.getenv("CLIENT_ID")
TENANT_ID = os.getenv("TENANT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")
REDIRECT_URI = os.getenv("REDIRECT_URI", "http://localhost:8000/ms/callback")

AUTHORITY = f"https://login.microsoftonline.com/{TENANT_ID}"
SCOPES = [
    "openid", "profile", "offline_access",
    "User.Read", "Mail.Read", "Files.Read.All", "Sites.Read.All"
]

# ------------------ FastAPI app ------------------
app = FastAPI()

# Allow frontend (React/Teams app) to call backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Session middleware for storing token & user
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SESSION_SECRET", secrets.token_urlsafe(32)),
    session_cookie="chatbot_session",
    max_age=3600,
    same_site="lax",
    https_only=False,
)

# ------------------ MSAL helpers ------------------
def build_msal_app(cache=None):
    return msal.ConfidentialClientApplication(
        CLIENT_ID,
        authority=AUTHORITY,
        client_credential=CLIENT_SECRET,
        token_cache=cache
    )

# ------------------ Routes ------------------

@app.get("/")
async def index(request: Request):
    """Home route showing login status"""
    user = request.session.get("user")
    if user:
        return {"message": f"Welcome {user['name']}", "email": user['email']}
    return {"message": "Not logged in. Go to /ms/login"}

@app.get("/ms/login")
def ms_login(request: Request):
    """Redirect to Microsoft login"""
    msal_app = build_msal_app()
    auth_url = msal_app.get_authorization_request_url(
        scopes=SCOPES, redirect_uri=REDIRECT_URI
    )
    return RedirectResponse(auth_url)

@app.get("/ms/callback")
def ms_callback(request: Request):
    """Microsoft OAuth2 callback"""
    code = request.query_params.get("code")
    if not code:
        raise HTTPException(status_code=400, detail="Missing authorization code")

    msal_app = build_msal_app()
    result = msal_app.acquire_token_by_authorization_code(
        code, scopes=SCOPES, redirect_uri=REDIRECT_URI
    )

    if "access_token" in result:
        request.session["access_token"] = result["access_token"]
        request.session["user"] = {
            "name": result.get("id_token_claims", {}).get("name"),
            "email": result.get("id_token_claims", {}).get("preferred_username"),
        }
        return RedirectResponse("/")
    else:
        return {"error": result.get("error_description")}

@app.get("/me/emails")
async def get_emails(request: Request):
    """Fetch last 5 emails from signed-in user"""
    token = request.session.get("access_token")
    if not token:
        return {"error": "Not logged in"}

    headers = {"Authorization": f"Bearer {token}"}
    graph_url = "https://graph.microsoft.com/v1.0/me/messages?$top=5&$orderby=receivedDateTime DESC"
    resp = requests.get(graph_url, headers=headers)
    return JSONResponse(resp.json())

UPLOAD_DIR = os.getenv("POLICY_UPLOAD_DIR", "./policy_uploads")


class QueryRequest(BaseModel):
    question: str


@app.post("/upload-policy")
async def upload_policy(file: UploadFile = File(...)):
    """Save a policy PDF and index it so questions can be answered from it."""
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF policies are supported")

    # The directory is not in the repository, so create it rather than failing
    # on the first upload the way the previous version did.
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    file_location = os.path.join(UPLOAD_DIR, f"{uuid.uuid4()}-{file.filename}")
    with open(file_location, "wb") as f:
        f.write(await file.read())

    try:
        chunks = ingest_pdf(file_location, source_name=file.filename)
    except Exception as exc:
        # Keep the file: indexing can be retried, a lost upload cannot.
        raise HTTPException(
            status_code=502,
            detail=f"Saved the file but could not index it: {exc}",
        )

    return {
        "status": "success",
        "filename": file.filename,
        "saved_as": file_location,
        "chunks_indexed": chunks,
    }


@app.post("/ask-query")
async def ask_query(payload: QueryRequest):
    """Answer from the indexed policies, or refuse.

    Retrieval runs first and its best hit must clear a relevance threshold.
    Below it there is no answer to give: the model is never asked to fill the
    gap, because an invented HR policy is worse than an admission of ignorance.
    """
    question = (payload.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="question is required")

    try:
        hits = search(question)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Retrieval failed: {exc}")

    if not hits:
        return {
            "answer": (
                "I could not find anything in the uploaded HR policies that "
                "answers that. Rather than guess, I would rather say so. Try "
                "rewording the question, or upload the policy that covers it."
            ),
            "sources": [],
            "grounded": False,
        }

    try:
        answer = query_hr_agent(
            context=format_context(hits),
            question=question,
            user_sentiment=sentiment.classify(question),
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Model call failed: {exc}")

    return {"answer": answer, "sources": citations(hits), "grounded": True}

@app.get("/sentiment")
async def analyze_sentiment(request: Request):
    """Placeholder: Run sentiment analysis on last 5 emails"""
    token = request.session.get("access_token")
    if not token:
        return {"error": "Not logged in"}

    headers = {"Authorization": f"Bearer {token}"}
    graph_url = "https://graph.microsoft.com/v1.0/me/messages?$top=5&$orderby=receivedDateTime DESC"
    resp = requests.get(graph_url, headers=headers).json()

    sentiments = []
    for msg in resp.get("value", []):
        subject = msg.get("subject", "")
        # Placeholder: simple sentiment rule
        if any(word in subject.lower() for word in ["urgent", "problem", "issue"]):
            sentiment = "negative"
        else:
            sentiment = "neutral/positive"
        sentiments.append({"subject": subject, "sentiment": sentiment})

    return {"sentiments": sentiments}
