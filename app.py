import os
import hashlib
import json
import tempfile
import logging
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, jsonify, session, flash
from werkzeug.utils import secure_filename
from werkzeug.exceptions import RequestEntityTooLarge
from utils.pdf_parser import extract_text_from_pdf, get_pdf_info, extract_text_chunks
from utils.groq_client import (
    groq_summarize,
    groq_answer,
    groq_extract_key_topics,
    test_groq_connection,
    groq_compare_documents,
    groq_sentiment_analysis,
    groq_extract_entities,
    groq_generate_keywords,
)
from dotenv import load_dotenv
import re
import uuid
from collections import Counter
import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend
import matplotlib.pyplot as plt
import seaborn as sns
import io
import base64

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Configuration
ALLOWED_EXTENSIONS = {"pdf"}
MAX_FILE_SIZE = 25 * 1024 * 1024  # 25MB

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')
app.config['MAX_CONTENT_LENGTH'] = MAX_FILE_SIZE

# Cache configuration
CACHE_DIR = os.getenv('CACHE_DIR', 'cache')
os.makedirs(CACHE_DIR, exist_ok=True)

# Upload configuration
UPLOAD_FOLDER = os.getenv('UPLOAD_FOLDER', tempfile.gettempdir())
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Session configuration
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=2)


def _add_no_cache_headers(response):
    """Attach no-cache headers to dynamic/API responses to prevent stale data."""
    try:
        content_type = response.headers.get('Content-Type', '')
        path = request.path if hasattr(request, 'path') else ''
        # Only apply to JSON responses or API routes
        if path.startswith('/api') or content_type.startswith('application/json'):
            response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
            response.headers['Pragma'] = 'no-cache'
            response.headers['Expires'] = '0'
    except Exception:
        pass
    return response


@app.after_request
def apply_no_cache(response):
    """Ensure API responses are never cached by the browser."""
    return _add_no_cache_headers(response)


def allowed_file(filename):
    """Check if file extension is allowed."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def cache_key(document_text, question):
    """Generate a cache key for a document-question pair."""
    # Use first 1000 chars of document + question for cache key
    cache_string = document_text[:1000] + question
    return hashlib.sha256(cache_string.encode('utf-8')).hexdigest()


def cache_get(document_text, question):
    """Retrieve cached answer if available."""
    try:
        key = cache_key(document_text, question)
        cache_file = os.path.join(CACHE_DIR, f"{key}.json")
        
        if os.path.exists(cache_file):
            # Check if cache is not too old (24 hours)
            file_age = datetime.now() - datetime.fromtimestamp(os.path.getctime(cache_file))
            if file_age < timedelta(hours=24):
                with open(cache_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    logger.info("Cache hit for question")
                    return data.get('answer')
            else:
                # Remove old cache file
                os.remove(cache_file)
                logger.info("Removed expired cache file")
    except Exception as e:
        logger.warning(f"Error reading cache: {e}")
    
    return None


def cache_set(document_text, question, answer):
    """Store answer in cache."""
    try:
        key = cache_key(document_text, question)
        cache_file = os.path.join(CACHE_DIR, f"{key}.json")
        
        cache_data = {
            'answer': answer,
            'timestamp': datetime.now().isoformat(),
            'question': question[:100]  # Store first 100 chars of question for debugging
        }
        
        with open(cache_file, 'w', encoding='utf-8') as f:
            json.dump(cache_data, f, ensure_ascii=False, indent=2)
        
        logger.info("Answer cached successfully")
    except Exception as e:
        logger.warning(f"Error writing cache: {e}")


def cleanup_old_files():
    """Clean up old uploaded files and cache files."""
    try:
        current_time = datetime.now()
        
        # Clean cache files older than 24 hours
        for filename in os.listdir(CACHE_DIR):
            if filename.endswith('.json'):
                filepath = os.path.join(CACHE_DIR, filename)
                file_age = current_time - datetime.fromtimestamp(os.path.getctime(filepath))
                if file_age > timedelta(hours=24):
                    os.remove(filepath)
                    logger.info(f"Removed old cache file: {filename}")
        
        # Clean uploaded files older than 2 hours
        for filename in os.listdir(UPLOAD_FOLDER):
            if filename.endswith('.pdf'):
                filepath = os.path.join(UPLOAD_FOLDER, filename)
                file_age = current_time - datetime.fromtimestamp(os.path.getctime(filepath))
                if file_age > timedelta(hours=2):
                    os.remove(filepath)
                    logger.info(f"Removed old upload: {filename}")
                    
    except Exception as e:
        logger.warning(f"Error during cleanup: {e}")


@app.before_request
def before_request():
    """Run before each request."""
    # Make session permanent
    session.permanent = True
    
    # Periodic cleanup (roughly every 100 requests)
    import random
    if random.randint(1, 100) == 1:
        cleanup_old_files()


@app.errorhandler(RequestEntityTooLarge)
def handle_file_too_large(e):
    """Handle file too large errors."""
    flash(f'File is too large. Maximum size allowed is {MAX_FILE_SIZE // (1024*1024)}MB.', 'error')
    return redirect(url_for('index'))


@app.errorhandler(500)
def handle_internal_error(e):
    """Handle internal server errors."""
    logger.error(f"Internal server error: {e}")
    return jsonify({'error': 'Internal server error. Please try again.'}), 500


@app.route('/')
def index():
    """Home page with upload form."""
    # Test Groq connection on first load
    groq_status = test_groq_connection()
    if not groq_status:
        flash('Warning: AI service is not available. Some features may not work.', 'warning')
    
    return render_template('index.html', groq_available=groq_status)


@app.route('/upload', methods=['POST'])
def upload():
    """Handle PDF upload and initial processing."""
    try:
        # Validate file upload
        if 'file' not in request.files:
            flash('No file selected.', 'error')
            return redirect(url_for('index'))
        
        file = request.files['file']
        if file.filename == '':
            flash('No file selected.', 'error')
            return redirect(url_for('index'))
        
        if not file or not allowed_file(file.filename):
            flash('Please upload a PDF file.', 'error')
            return redirect(url_for('index'))
        
        # Ensure upload directory exists
        os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
        
        # Save uploaded file
        filename = secure_filename(file.filename)
        # Add timestamp to filename to avoid conflicts
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_')
        unique_filename = f"{timestamp}{filename}"
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
        
        # Save file with error handling
        try:
            file.save(filepath)
            logger.info(f"File saved successfully: {filepath}")
        except Exception as save_error:
            logger.error(f"Error saving file: {save_error}")
            flash('Error saving uploaded file. Please try again.', 'error')
            return redirect(url_for('index'))
        
        logger.info(f"File uploaded: {unique_filename}")
        
        # Verify file exists and is readable
        if not os.path.exists(filepath) or os.path.getsize(filepath) == 0:
            logger.error(f"File not found or empty after save: {filepath}")
            flash('File upload failed. Please try again.', 'error')
            return redirect(url_for('index'))
        
        # Get PDF information
        try:
            pdf_info = get_pdf_info(filepath)
            logger.info(f"PDF info: {pdf_info}")
        except Exception as info_error:
            logger.warning(f"Could not get PDF info: {info_error}")
            pdf_info = {'page_count': 0, 'file_size': os.path.getsize(filepath), 'file_name': filename}
        
        # Extract text from PDF
        try:
            logger.info("Starting text extraction...")
            document_text = extract_text_from_pdf(filepath, max_chars=60000)
            
            if not document_text or not document_text.strip():
                logger.error("No text extracted from PDF")
                flash('Could not extract text from the PDF. The file may be scanned, corrupted, or image-only.', 'error')
                # Clean up uploaded file
                try:
                    os.remove(filepath)
                except:
                    pass
                return redirect(url_for('index'))
            
            logger.info(f"Successfully extracted {len(document_text)} characters")
            
        except Exception as e:
            logger.error(f"Error extracting text: {e}")
            flash(f'Error processing PDF: {str(e)}', 'error')
            # Clean up uploaded file
            try:
                os.remove(filepath)
            except:
                pass
            return redirect(url_for('index'))
        
        # Store in session
        session['document_text'] = document_text
        session['document_name'] = filename
        session['unique_filename'] = unique_filename
        session['pdf_info'] = pdf_info
        session['upload_time'] = datetime.now().isoformat()
        session['file_path'] = filepath  # Store for potential future use
        
        logger.info("Document data stored in session")
        
        # Generate summaries with better error handling
        summaries = {}
        summary_errors = []
        
        try:
            logger.info("Generating short summary")
            summaries['short'] = groq_summarize(document_text, 'short')
            if not summaries['short'] or summaries['short'].strip() == "":
                summaries['short'] = "Unable to generate short summary."
                summary_errors.append('short')
        except Exception as e:
            logger.error(f"Error generating short summary: {e}")
            summaries['short'] = "Error generating short summary."
            summary_errors.append('short')
        
        try:
            logger.info("Generating detailed summary")
            summaries['detailed'] = groq_summarize(document_text, 'detailed')
            if not summaries['detailed'] or summaries['detailed'].strip() == "":
                summaries['detailed'] = "Unable to generate detailed summary."
                summary_errors.append('detailed')
        except Exception as e:
            logger.error(f"Error generating detailed summary: {e}")
            summaries['detailed'] = "Error generating detailed summary."
            summary_errors.append('detailed')
        
        try:
            logger.info("Generating insights")
            summaries['insights'] = groq_summarize(document_text, 'insights')
            if not summaries['insights'] or summaries['insights'].strip() == "":
                summaries['insights'] = "Unable to generate insights."
                summary_errors.append('insights')
        except Exception as e:
            logger.error(f"Error generating insights: {e}")
            summaries['insights'] = "Error generating insights."
            summary_errors.append('insights')
        
        # Try to extract key topics as well
        try:
            logger.info("Extracting key topics")
            summaries['topics'] = groq_extract_key_topics(document_text, 5)
            if not summaries['topics'] or summaries['topics'].strip() == "":
                summaries['topics'] = "Unable to extract key topics."
        except Exception as e:
            logger.error(f"Error extracting topics: {e}")
            summaries['topics'] = "Error extracting key topics."
        
        # Show warnings for any summary errors
        if summary_errors:
            flash(f'Some summaries could not be generated: {", ".join(summary_errors)}. The document was processed successfully.', 'warning')
        else:
            flash('Document processed successfully!', 'success')

        logger.info("Document processed successfully")
        return render_template('viewer.html', 
                         summaries=summaries, 
                         filename=filename,
                         pdf_info=pdf_info,
                         text_length=len(document_text),
                         upload_time=session.get('upload_time'),
                         unique_filename=session.get('unique_filename'))
        
    except Exception as e:
        logger.error(f"Unexpected error in upload: {e}")
        flash('An unexpected error occurred. Please try again.', 'error')
        return redirect(url_for('index'))


@app.route('/ask', methods=['POST'])
def ask():
    """Handle Q&A requests."""
    try:
        # Validate request
        if not request.is_json:
            return jsonify({'error': 'Request must be JSON.'}), 400
        
        question = request.json.get('question', '').strip()
        if not question:
            return jsonify({'error': 'No question provided.'}), 400
        
        if len(question) > 500:
            return jsonify({'error': 'Question is too long. Please keep it under 500 characters.'}), 400
        
        # Get document from session
        document_text = session.get('document_text')
        if not document_text:
            return jsonify({'error': 'No document loaded. Please upload a PDF first.'}), 400
        
        logger.info(f"Processing question: {question[:100]}...")
        
        # Check cache first
        cached_answer = cache_get(document_text, question)
        if cached_answer:
            return jsonify({
                'answer': cached_answer, 
                'cached': True,
                'timestamp': datetime.now().isoformat()
            })
        
        # Generate new answer
        try:
            answer = groq_answer(document_text, question)
            if not answer.strip():
                answer = "I couldn't generate an answer to your question. Please try rephrasing it."
        except Exception as e:
            logger.error(f"Error generating answer: {e}")
            return jsonify({'error': 'Error generating answer. Please try again.'}), 500
        
        # Cache the answer
        cache_set(document_text, question, answer)
        
        logger.info("Answer generated successfully")
        return jsonify({
            'answer': answer, 
            'cached': False,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Unexpected error in ask: {e}")
        return jsonify({'error': 'An unexpected error occurred. Please try again.'}), 500


@app.route('/document-info')
def document_info():
    """Get information about the currently loaded document."""
    document_text = session.get('document_text')
    pdf_info = session.get('pdf_info', {})
    upload_time = session.get('upload_time')
    
    if not document_text:
        return jsonify({'error': 'No document loaded.'}), 400
    
    return jsonify({
        'filename': session.get('document_name', 'Unknown'),
        'text_length': len(document_text),
        'upload_time': upload_time,
        'pdf_info': pdf_info
    })


@app.route('/clear-session', methods=['POST'])
def clear_session():
    """Clear the current session."""
    session.clear()
    return jsonify({'success': True})


@app.route('/about')
def about():
    """About page with project information."""
    return render_template('about.html')


@app.route('/export/<format>')
def export_analysis(format):
    """Export analysis in different formats."""
    document_text = session.get('document_text')
    if not document_text:
        flash('No document loaded for export.', 'error')
        return redirect(url_for('index'))
    
    filename = session.get('document_name', 'document')
    
    if format == 'txt':
        # Export as plain text
        response = app.response_class(
            document_text,
            mimetype='text/plain',
            headers={'Content-Disposition': f'attachment; filename={filename}_analysis.txt'}
        )
        return response
    elif format == 'json':
        # Export as JSON with full analysis
        analysis_data = {
            'document_name': filename,
            'upload_time': session.get('upload_time'),
            'text_length': len(document_text),
            'pdf_info': session.get('pdf_info', {}),
            'text_content': document_text[:10000],  # First 10k chars
            'timestamp': datetime.now().isoformat()
        }
        
        response = app.response_class(
            json.dumps(analysis_data, indent=2),
            mimetype='application/json',
            headers={'Content-Disposition': f'attachment; filename={filename}_analysis.json'}
        )
        return response
    else:
        flash('Unsupported export format.', 'error')
        return redirect(url_for('index'))


@app.route('/api/search', methods=['POST'])
def search_document():
    """Search within the current document."""
    try:
        data = request.get_json()
        search_term = data.get('query', '').strip()
        
        if not search_term:
            return jsonify({'error': 'No search term provided.'}), 400
        
        document_text = session.get('document_text')
        if not document_text:
            return jsonify({'error': 'No document loaded.'}), 400
        
        # Simple text search with context
        import re
        matches = []
        lines = document_text.split('\n')
        
        for i, line in enumerate(lines):
            if re.search(re.escape(search_term), line, re.IGNORECASE):
                # Get context (2 lines before and after)
                start = max(0, i - 2)
                end = min(len(lines), i + 3)
                context = '\n'.join(lines[start:end])
                
                matches.append({
                    'line_number': i + 1,
                    'line': line.strip(),
                    'context': context,
                    'position': start
                })
        
        return jsonify({
            'matches': matches[:20],  # Limit to 20 results
            'total_matches': len(matches),
            'search_term': search_term
        })
        
    except Exception as e:
        logger.error(f"Search error: {e}")
        return jsonify({'error': 'Search failed.'}), 500


@app.route('/api/analytics')
def get_analytics():
    """Get document analytics."""
    document_text = session.get('document_text')
    if not document_text:
        return jsonify({'error': 'No document loaded.'}), 400
    
    try:
        # Basic analytics
        words = document_text.split()
        sentences = document_text.split('.')
        paragraphs = document_text.split('\n\n')
        
        # Word frequency (top 10)
        from collections import Counter
        import re
        
        # Clean words for frequency analysis
        clean_words = [word.lower().strip('.,!?";:()[]{}') for word in words 
                      if len(word) > 3 and word.isalpha()]
        word_freq = Counter(clean_words).most_common(10)
        
        analytics = {
            'word_count': len(words),
            'sentence_count': len([s for s in sentences if s.strip()]),
            'paragraph_count': len([p for p in paragraphs if p.strip()]),
            'character_count': len(document_text),
            'average_words_per_sentence': round(len(words) / max(1, len(sentences)), 1),
            'top_words': word_freq,
            'reading_time_minutes': round(len(words) / 200, 1)  # Assuming 200 wpm
        }
        
        return jsonify(analytics)
        
    except Exception as e:
        logger.error(f"Analytics error: {e}")
        return jsonify({'error': 'Analytics failed.'}), 500


@app.route('/api/sentiment', methods=['POST'])
def analyze_sentiment():
    """Analyze document sentiment."""
    document_text = session.get('document_text')
    if not document_text:
        return jsonify({'error': 'No document loaded.'}), 400
    
    try:
        sentiment_result = groq_sentiment_analysis(document_text)
        return jsonify({'sentiment': sentiment_result})
    except Exception as e:
        logger.error(f"Sentiment analysis error: {e}")
        return jsonify({'error': 'Sentiment analysis failed.'}), 500


@app.route('/api/entities', methods=['POST'])
def extract_entities():
    """Extract named entities from document."""
    document_text = session.get('document_text')
    if not document_text:
        return jsonify({'error': 'No document loaded.'}), 400
    
    try:
        entities_result = groq_extract_entities(document_text)
        return jsonify({'entities': entities_result})
    except Exception as e:
        logger.error(f"Entity extraction error: {e}")
        return jsonify({'error': 'Entity extraction failed.'}), 500


@app.route('/api/keywords', methods=['POST'])
def generate_keywords():
    """Generate keywords from document."""
    document_text = session.get('document_text')
    if not document_text:
        return jsonify({'error': 'No document loaded.'}), 400
    
    try:
        keywords_result = groq_generate_keywords(document_text)
        return jsonify({'keywords': keywords_result})
    except Exception as e:
        logger.error(f"Keyword generation error: {e}")
        return jsonify({'error': 'Keyword generation failed.'}), 500


@app.route('/api/compare', methods=['POST'])
def compare_documents():
    """Compare current document with another uploaded document."""
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded for comparison.'}), 400
    
    file = request.files['file']
    if file.filename == '' or not allowed_file(file.filename):
        return jsonify({'error': 'Invalid file for comparison.'}), 400
    
    current_doc = session.get('document_text')
    if not current_doc:
        return jsonify({'error': 'No base document loaded.'}), 400
    
    try:
        # Save uploaded comparison file to a temporary path, then extract
        os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
        temp_name = secure_filename(file.filename)
        temp_path = os.path.join(app.config['UPLOAD_FOLDER'], f"compare_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{temp_name}")
        file.save(temp_path)
        try:
            compare_text = extract_text_from_pdf(temp_path)
        finally:
            # Clean up temp file
            try:
                os.remove(temp_path)
            except Exception:
                pass
        if not compare_text:
            return jsonify({'error': 'Could not extract text from comparison file.'}), 400
        
        # Compare documents
        comparison_result = groq_compare_documents(current_doc, compare_text)
        
        return jsonify({
            'comparison': comparison_result,
            'compare_filename': secure_filename(file.filename)
        })
        
    except Exception as e:
        logger.error(f"Document comparison error: {e}")
        return jsonify({'error': 'Document comparison failed.'}), 500


@app.route('/api/visualize/<chart_type>')
def generate_visualization(chart_type):
    """Generate data visualizations."""
    document_text = session.get('document_text')
    if not document_text:
        return jsonify({'error': 'No document loaded.'}), 400
    
    try:
        if chart_type == 'wordcloud':
            return generate_wordcloud()
        elif chart_type == 'word_frequency':
            return generate_word_frequency_chart()
        elif chart_type == 'sentence_length':
            return generate_sentence_length_chart()
        else:
            return jsonify({'error': 'Invalid chart type.'}), 400
            
    except Exception as e:
        logger.error(f"Visualization error: {e}")
        return jsonify({'error': 'Visualization generation failed.'}), 500


def generate_wordcloud():
    """Generate word cloud visualization."""
    try:
        from wordcloud import WordCloud
        
        document_text = session.get('document_text', '')
        
        # Generate word cloud
        wordcloud = WordCloud(
            width=800, height=400,
            background_color='white',
            max_words=100,
            colormap='viridis'
        ).generate(document_text)
        
        # Create plot
        plt.figure(figsize=(10, 5))
        plt.imshow(wordcloud, interpolation='bilinear')
        plt.axis('off')
        plt.title('Document Word Cloud', fontsize=16, fontweight='bold')
        
        # Convert to base64
        img_buffer = io.BytesIO()
        plt.savefig(img_buffer, format='png', bbox_inches='tight', dpi=150)
        img_buffer.seek(0)
        img_base64 = base64.b64encode(img_buffer.read()).decode()
        plt.close()
        
        return jsonify({'image': f'data:image/png;base64,{img_base64}'})
        
    except ImportError:
        return jsonify({'error': 'WordCloud library not available.'}), 500
    except Exception as e:
        logger.error(f"Word cloud generation error: {e}")
        return jsonify({'error': 'Word cloud generation failed.'}), 500


def generate_word_frequency_chart():
    """Generate word frequency chart."""
    try:
        document_text = session.get('document_text', '')
        words = document_text.split()
        
        # Clean words
        clean_words = [word.lower().strip('.,!?";:()[]{}') for word in words 
                      if len(word) > 3 and word.isalpha()]
        
        word_freq = Counter(clean_words).most_common(15)
        
        if not word_freq:
            return jsonify({'error': 'No words found for analysis.'}), 400
        
        # Create chart
        words_list, counts = zip(*word_freq)
        
        plt.figure(figsize=(12, 6))
        bars = plt.bar(range(len(words_list)), counts, color='skyblue', edgecolor='navy')
        plt.xlabel('Words', fontweight='bold')
        plt.ylabel('Frequency', fontweight='bold')
        plt.title('Top 15 Most Frequent Words', fontsize=16, fontweight='bold')
        plt.xticks(range(len(words_list)), words_list, rotation=45, ha='right')
        
        # Add value labels on bars
        for bar, count in zip(bars, counts):
            plt.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.1,
                    str(count), ha='center', va='bottom', fontweight='bold')
        
        plt.tight_layout()
        
        # Convert to base64
        img_buffer = io.BytesIO()
        plt.savefig(img_buffer, format='png', bbox_inches='tight', dpi=150)
        img_buffer.seek(0)
        img_base64 = base64.b64encode(img_buffer.read()).decode()
        plt.close()
        
        return jsonify({'image': f'data:image/png;base64,{img_base64}'})
        
    except Exception as e:
        logger.error(f"Word frequency chart error: {e}")
        return jsonify({'error': 'Word frequency chart generation failed.'}), 500


def generate_sentence_length_chart():
    """Generate sentence length distribution chart."""
    try:
        document_text = session.get('document_text', '')
        sentences = [s.strip() for s in document_text.split('.') if s.strip()]
        sentence_lengths = [len(s.split()) for s in sentences]
        
        if not sentence_lengths:
            return jsonify({'error': 'No sentences found for analysis.'}), 400
        
        plt.figure(figsize=(10, 6))
        plt.hist(sentence_lengths, bins=20, color='lightcoral', edgecolor='black', alpha=0.7)
        plt.xlabel('Sentence Length (words)', fontweight='bold')
        plt.ylabel('Frequency', fontweight='bold')
        plt.title('Distribution of Sentence Lengths', fontsize=16, fontweight='bold')
        plt.grid(True, alpha=0.3)
        
        # Add statistics
        avg_length = sum(sentence_lengths) / len(sentence_lengths)
        plt.axvline(avg_length, color='red', linestyle='--', linewidth=2,
                   label=f'Average: {avg_length:.1f} words')
        plt.legend()
        
        plt.tight_layout()
        
        # Convert to base64
        img_buffer = io.BytesIO()
        plt.savefig(img_buffer, format='png', bbox_inches='tight', dpi=150)
        img_buffer.seek(0)
        img_base64 = base64.b64encode(img_buffer.read()).decode()
        plt.close()
        
        return jsonify({'image': f'data:image/png;base64,{img_base64}'})
        
    except Exception as e:
        logger.error(f"Sentence length chart error: {e}")
        return jsonify({'error': 'Sentence length chart generation failed.'}), 500


@app.route('/health')
def health():
    """Health check endpoint."""
    groq_status = test_groq_connection()
    return jsonify({
        'status': 'healthy',
        'groq_available': groq_status,
        'cache_dir_exists': os.path.exists(CACHE_DIR),
        'upload_dir_exists': os.path.exists(UPLOAD_FOLDER),
        'session_active': bool(session.get('document_text'))
    })


if __name__ == '__main__':
    # Ensure directories exist
    os.makedirs(CACHE_DIR, exist_ok=True)
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    
    # Log startup information
    logger.info("Starting InsightIQ PDF Analyzer")
    logger.info(f"Cache directory: {CACHE_DIR}")
    logger.info(f"Upload directory: {UPLOAD_FOLDER}")
    
    # Test Groq connection
    if test_groq_connection():
        logger.info("Groq API connection successful")
    else:
        logger.warning("Groq API connection failed - check GROQ_API_KEY")
    
    # Run the app
    app.run(
        host='0.0.0.0', 
        port=int(os.getenv('PORT', 5000)), 
        debug=os.getenv('FLASK_ENV') == 'development'
    )