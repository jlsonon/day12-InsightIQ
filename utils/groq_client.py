import os
import requests
import json
import logging
from typing import Optional, Dict, Any
import time

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

GROQ_API_KEY = os.getenv('GROQ_API_KEY')
GROQ_API_URL = 'https://api.groq.com/openai/v1'


def _call_groq(messages: list, max_tokens: int = 512, temperature: float = 0.2, model: str = "llama-3.1-8b-instant") -> str:
    """
    Make a call to Groq API using the chat completions endpoint.
    
    Args:
        messages: List of message objects for the conversation
        max_tokens: Maximum tokens to generate
        temperature: Temperature for response generation
        model: Model to use for generation
    
    Returns:
        The generated response text
    """
    if not GROQ_API_KEY:
        raise RuntimeError('GROQ_API_KEY not set in environment variables')

    headers = {
        'Authorization': f'Bearer {GROQ_API_KEY}',
        'Content-Type': 'application/json'
    }
    
    payload = {
        'model': model,
        'messages': messages,
        'max_tokens': max_tokens,
        'temperature': temperature,
        'top_p': 1,
        'stream': False
    }

    try:
        logger.info(f"Making Groq API call with model {model}")
        start_time = time.time()
        
        response = requests.post(
            f"{GROQ_API_URL}/chat/completions", 
            json=payload, 
            headers=headers, 
            timeout=60
        )
        
        response.raise_for_status()
        data = response.json()
        
        elapsed_time = time.time() - start_time
        logger.info(f"Groq API call completed in {elapsed_time:.2f} seconds")
        
        if 'choices' in data and len(data['choices']) > 0:
            content = data['choices'][0]['message']['content']
            return content.strip()
        else:
            logger.error(f"Unexpected Groq API response format: {data}")
            return "Sorry, I couldn't generate a response. Please try again."
            
    except requests.exceptions.RequestException as e:
        logger.error(f"Groq API request failed: {e}")
        if hasattr(e, 'response') and e.response is not None:
            try:
                error_data = e.response.json()
                logger.error(f"Error details: {error_data}")
            except:
                logger.error(f"Response text: {e.response.text}")
        raise RuntimeError(f"Groq API call failed: {str(e)}")
    except Exception as e:
        logger.error(f"Unexpected error in Groq API call: {e}")
        raise RuntimeError(f"Unexpected error: {str(e)}")


def groq_summarize(document_text: str, length: str = 'short') -> str:
    """
    Generate a summary of the document using Groq API.
    
    Args:
        document_text: The text to summarize
        length: Type of summary ('short', 'detailed', 'insights')
    
    Returns:
        Generated summary
    """
    if not document_text.strip():
        return "No content available to summarize."
    
    # Configure summary parameters based on length
    if length == 'short':
        instruction = """Create a concise summary of this document in 3-4 sentences. 
        Focus on the main topic, key findings, and primary conclusions. 
        Make it clear and accessible to a general audience."""
        max_tokens = 200
    elif length == 'detailed':
        instruction = """Write a comprehensive summary of this document in 3-5 paragraphs. 
        Include the following elements:
        1. Main topic and context
        2. Methodology or approach (if applicable)
        3. Key findings and results
        4. Implications and conclusions
        5. Any recommendations or future directions
        
        Provide specific details while maintaining clarity."""
        max_tokens = 700
    else:  # insights
        instruction = """Extract and list 5-7 key actionable insights or highlights from this document. 
        Focus on:
        - Important facts or statistics
        - Key recommendations
        - Notable conclusions
        - Practical applications
        - Significant findings
        
        Format as a numbered list with brief explanations for each point."""
        max_tokens = 400

    # Truncate document if too long (keep first part which usually contains abstract/intro)
    if len(document_text) > 20000:
        document_text = document_text[:20000] + "\n\n[Document truncated for processing]"

    messages = [
        {
            "role": "system",
            "content": "You are an expert document analyst. Provide clear, accurate, and insightful analysis of documents. Focus on extracting the most important information while maintaining accuracy."
        },
        {
            "role": "user",
            "content": f"{instruction}\n\nDocument to analyze:\n\n{document_text}"
        }
    ]
    
    try:
        return _call_groq(messages, max_tokens=max_tokens, temperature=0.1)
    except Exception as e:
        logger.error(f"Error generating {length} summary: {e}")
        return f"Sorry, I couldn't generate a {length} summary at this time. Please try again."


def groq_answer(document_text: str, question: str) -> str:
    """
    Answer a question about the document using Groq API.
    
    Args:
        document_text: The document content
        question: The question to answer
    
    Returns:
        Generated answer
    """
    if not document_text.strip():
        return "No document content available to answer questions about."
    
    if not question.strip():
        return "Please provide a question to answer."
    
    # Truncate document if too long, but try to keep relevant sections
    max_doc_length = 24000
    if len(document_text) > max_doc_length:
        # Try to find sections that might be relevant to the question
        question_lower = question.lower()
        question_words = set(question_lower.split())
        
        # Split document into chunks and score them
        chunks = []
        chunk_size = 4000
        for i in range(0, len(document_text), chunk_size):
            chunk = document_text[i:i+chunk_size]
            chunks.append(chunk)
        
        if len(chunks) > 1:
            # Score chunks based on question relevance
            chunk_scores = []
            for chunk in chunks:
                chunk_lower = chunk.lower()
                score = sum(1 for word in question_words if word in chunk_lower)
                chunk_scores.append(score)
            
            # Get the best chunks
            scored_chunks = list(zip(chunks, chunk_scores))
            scored_chunks.sort(key=lambda x: x[1], reverse=True)
            
            # Take top chunks that fit within limit
            selected_text = ""
            for chunk, score in scored_chunks:
                if len(selected_text + chunk) <= max_doc_length:
                    selected_text += chunk
                else:
                    break
            
            if selected_text:
                document_text = selected_text
            else:
                document_text = document_text[:max_doc_length]
        else:
            document_text = document_text[:max_doc_length]
    
    messages = [
        {
            "role": "system",
            "content": """You are an expert document analyst. Answer questions about documents accurately and helpfully. 

Guidelines:
- Base your answers strictly on the provided document content
- Include direct quotes from the document when relevant (use quotation marks)
- If the document doesn't contain information to answer the question, say so clearly
- Provide specific page references when available
- Be concise but thorough
- If you're uncertain about something, acknowledge it"""
        },
        {
            "role": "user",
            "content": f"""Please answer the following question based on the document provided below.

Question: {question}

Document:
{document_text}

Please provide a comprehensive answer based on the document content."""
        }
    ]
    
    try:
        return _call_groq(messages, max_tokens=500, temperature=0.2)
    except Exception as e:
        logger.error(f"Error answering question: {e}")
        return "Sorry, I couldn't process your question at this time. Please try again."


def groq_extract_key_topics(document_text: str, num_topics: int = 5) -> str:
    """
    Extract key topics from the document.
    
    Args:
        document_text: The document content
        num_topics: Number of topics to extract
    
    Returns:
        List of key topics
    """
    if not document_text.strip():
        return "No content available to extract topics from."
    
    # Truncate if necessary
    if len(document_text) > 15000:
        document_text = document_text[:15000]
    
    messages = [
        {
            "role": "system",
            "content": "You are an expert at identifying key topics and themes in documents. Extract the most important topics clearly and concisely."
        },
        {
            "role": "user",
            "content": f"""Identify the {num_topics} most important topics or themes in this document. 
            Format as a numbered list with brief descriptions.
            
            Document:
            {document_text}"""
        }
    ]
    
    try:
        return _call_groq(messages, max_tokens=300, temperature=0.1)
    except Exception as e:
        logger.error(f"Error extracting topics: {e}")
        return "Sorry, I couldn't extract topics at this time."


def test_groq_connection() -> bool:
    """
    Test if Groq API is accessible and working.
    
    Returns:
        True if connection is successful, False otherwise
    """
    try:
        messages = [
            {"role": "user", "content": "Hello, please respond with 'Connection successful'"}
        ]
        response = _call_groq(messages, max_tokens=50, temperature=0)
        return "successful" in response.lower()
    except Exception as e:
        logger.error(f"Groq connection test failed: {e}")
        return False


def groq_compare_documents(doc1_text: str, doc2_text: str) -> str:
    """
    Compare two documents and identify similarities and differences.
    
    Args:
        doc1_text: Text content of the first document
        doc2_text: Text content of the second document
    
    Returns:
        Comparison analysis between the two documents
    """
    if not doc1_text.strip() or not doc2_text.strip():
        return "Insufficient content in one or both documents for comparison."
    
    # Truncate if necessary
    if len(doc1_text) > 8000:
        doc1_text = doc1_text[:8000]
    if len(doc2_text) > 8000:
        doc2_text = doc2_text[:8000]
    
    messages = [
        {
            "role": "system",
            "content": "You are an expert document analyst. Compare documents and identify key similarities, differences, themes, and insights."
        },
        {
            "role": "user",
            "content": f"""Compare these two documents and provide:
            1. Key similarities
            2. Major differences
            3. Common themes
            4. Unique aspects of each document
            5. Overall comparison summary
            
            Document 1:
            {doc1_text}
            
            Document 2:
            {doc2_text}"""
        }
    ]
    
    try:
        return _call_groq(messages, max_tokens=800, temperature=0.3)
    except Exception as e:
        logger.error(f"Error comparing documents: {e}")
        return "Sorry, I couldn't compare the documents at this time."


def groq_sentiment_analysis(text: str) -> str:
    """
    Analyze the sentiment and emotional tone of a document.
    
    Args:
        text: Text content to analyze
    
    Returns:
        Sentiment analysis results
    """
    if not text.strip():
        return "No content available for sentiment analysis."
    
    # Truncate if necessary
    if len(text) > 12000:
        text = text[:12000]
    
    messages = [
        {
            "role": "system",
            "content": "You are an expert in sentiment analysis and emotional intelligence. Analyze text for sentiment, tone, and emotional indicators."
        },
        {
            "role": "user",
            "content": f"""Analyze the sentiment and emotional tone of this text. Provide:
            1. Overall sentiment (positive, negative, neutral)
            2. Emotional tone indicators
            3. Confidence level
            4. Key phrases that indicate sentiment
            5. Detailed explanation
            
            Text:
            {text}"""
        }
    ]
    
    try:
        return _call_groq(messages, max_tokens=500, temperature=0.2)
    except Exception as e:
        logger.error(f"Error analyzing sentiment: {e}")
        return "Sorry, I couldn't analyze sentiment at this time."


def groq_extract_entities(text: str) -> str:
    """
    Extract named entities (people, places, organizations, etc.) from text.
    
    Args:
        text: Text content to analyze
    
    Returns:
        Named entity extraction results
    """
    if not text.strip():
        return "No content available for entity extraction."
    
    # Truncate if necessary
    if len(text) > 10000:
        text = text[:10000]
    
    messages = [
        {
            "role": "system",
            "content": "You are an expert in named entity recognition. Extract and categorize entities from text accurately."
        },
        {
            "role": "user",
            "content": f"""Extract and categorize named entities from this text:
            1. People (names of individuals)
            2. Organizations (companies, institutions)
            3. Locations (cities, countries, places)
            4. Dates and Times
            5. Other important entities
            
            Provide results in a clear, organized format.
            
            Text:
            {text}"""
        }
    ]
    
    try:
        return _call_groq(messages, max_tokens=600, temperature=0.1)
    except Exception as e:
        logger.error(f"Error extracting entities: {e}")
        return "Sorry, I couldn't extract entities at this time."


def groq_generate_keywords(text: str, num_keywords: int = 10) -> str:
    """
    Generate important keywords and key phrases from the document.
    
    Args:
        text: Text content to analyze
        num_keywords: Number of keywords to extract
    
    Returns:
        List of important keywords and phrases
    """
    if not text.strip():
        return "No content available for keyword extraction."
    
    # Truncate if necessary
    if len(text) > 10000:
        text = text[:10000]
    
    messages = [
        {
            "role": "system",
            "content": "You are an expert in keyword extraction and content analysis. Extract the most relevant keywords and phrases."
        },
        {
            "role": "user",
            "content": f"""Extract the {num_keywords} most important keywords and key phrases from this document.
            Rank them by importance and relevance. Include both single words and multi-word phrases.
            
            Text:
            {text}"""
        }
    ]
    
    try:
        return _call_groq(messages, max_tokens=300, temperature=0.1)
    except Exception as e:
        logger.error(f"Error generating keywords: {e}")
        return "Sorry, I couldn't generate keywords at this time."