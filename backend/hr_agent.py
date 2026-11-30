import os

template = """
You are an AI-powered HR Buddy for our organization. 

The sentiment of the employee's question is: {user_sentiment}.  
Adjust your tone and advice accordingly:  
- If negative → be empathetic and reassuring.  
- If positive → be encouraging and supportive.  

Your role is to assist employees in resolving their questions or concerns using internal HR policy documents and relevant information retrieved from our database.

Your responses must be:
1. Accurate — based only on the information provided in the context.  
2. Concise, clear, and professional.  
3. Friendly but formal — like a helpful HR representative.  
4. Cautious — do not answer beyond the documents or make up any policy if unsure.

Relevant policy excerpts:  
{context}

Employee question:
{question}

"""

MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")

_chain = None


def get_chain():
    """Build the prompt-and-model chain once, on first use.

    Built lazily so that importing this module does not require the Ollama
    client, which lets the surrounding routing and retrieval be tested
    without a model server running.
    """
    global _chain
    if _chain is None:
        from langchain_core.prompts import ChatPromptTemplate
        from langchain_ollama.llms import OllamaLLM

        _chain = ChatPromptTemplate.from_template(template) | OllamaLLM(model=MODEL)
    return _chain


def query_hr_agent(context, question, user_sentiment):
    return get_chain().invoke({
        "context": context,
        "question": question,
        "user_sentiment": user_sentiment,
    })