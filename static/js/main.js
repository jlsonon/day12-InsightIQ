// InsightIQ - Main JavaScript functionality
document.addEventListener('DOMContentLoaded', function() {
    initializeApp();
});

function initializeApp() {
    // Initialize theme system
    initThemeSystem();
    
    // Initialize navigation
    initNavigation();
    
    // Initialize modal system
    initModalSystem();
    
    // Initialize flash message handlers
    initFlashMessages();
    
    // Initialize session management
    initSessionManagement();
    
    // Initialize global error handling
    initErrorHandling();
    
    // Initialize any page-specific functionality
    const currentPage = document.body.getAttribute('data-page') || detectCurrentPage();
    if (currentPage === 'index') {
        initUploadPage();
    } else if (currentPage === 'viewer') {
        initViewerPage();
    }
}

// Theme system
function initThemeSystem() {
    const themeToggle = document.getElementById('theme-toggle');
    const html = document.documentElement;
    
    // Load saved theme or default to light
    const savedTheme = localStorage.getItem('theme') || 'light';
    html.setAttribute('data-theme', savedTheme);
    updateThemeIcon(savedTheme);
    
    if (themeToggle) {
        themeToggle.addEventListener('click', toggleTheme);
    }
}

function toggleTheme() {
    const html = document.documentElement;
    const currentTheme = html.getAttribute('data-theme');
    const newTheme = currentTheme === 'light' ? 'dark' : 'light';
    
    html.setAttribute('data-theme', newTheme);
    localStorage.setItem('theme', newTheme);
    updateThemeIcon(newTheme);
    
    // Add transition class for smooth switching
    html.classList.add('theme-transition');
    setTimeout(() => {
        html.classList.remove('theme-transition');
    }, 300);
}

function updateThemeIcon(theme) {
    const themeIcon = document.querySelector('.theme-icon');
    if (themeIcon) {
        themeIcon.textContent = theme === 'light' ? '🌙' : '☀️';
    }
}

// Navigation system
function initNavigation() {
    const navToggle = document.getElementById('nav-toggle');
    const navMenu = document.getElementById('nav-menu');
    
    if (navToggle && navMenu) {
        navToggle.addEventListener('click', () => {
            navMenu.classList.toggle('active');
            navToggle.classList.toggle('active');
        });
        
        // Close menu when clicking outside
        document.addEventListener('click', (e) => {
            if (!navMenu.contains(e.target) && !navToggle.contains(e.target)) {
                navMenu.classList.remove('active');
                navToggle.classList.remove('active');
            }
        });
        
        // Close menu when clicking on nav links
        const navLinks = document.querySelectorAll('.nav-link');
        navLinks.forEach(link => {
            link.addEventListener('click', () => {
                navMenu.classList.remove('active');
                navToggle.classList.remove('active');
            });
        });
    }
}

function detectCurrentPage() {
    if (document.querySelector('.upload-section')) return 'index';
    if (document.querySelector('.viewer')) return 'viewer';
    if (document.querySelector('.about-page')) return 'about';
    return 'unknown';
}

// Flash message handling
function initFlashMessages() {
    const flashMessages = document.querySelectorAll('.flash-message');
    
    flashMessages.forEach(message => {
        // Auto-hide success messages after 5 seconds
        if (message.classList.contains('flash-success') || message.classList.contains('flash-info')) {
            setTimeout(() => {
                hideFlashMessage(message);
            }, 5000);
        }
        
        // Close button handler
        const closeBtn = message.querySelector('.flash-close');
        if (closeBtn) {
            closeBtn.addEventListener('click', () => hideFlashMessage(message));
        }
    });
}

function hideFlashMessage(messageElement) {
    messageElement.style.animation = 'slideUp 0.3s ease-out forwards';
    setTimeout(() => {
        messageElement.remove();
    }, 300);
}

// Session management
function initSessionManagement() {
    const clearSessionBtn = document.getElementById('clear-session');
    if (clearSessionBtn) {
        clearSessionBtn.addEventListener('click', clearSession);
    }
}

async function clearSession() {
    if (!confirm('Are you sure you want to clear the current document and start over?')) {
        return;
    }
    
    try {
        const response = await fetch('/clear-session', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            }
        });
        
        if (response.ok) {
            window.location.href = '/';
        } else {
            console.error('Failed to clear session');
            showNotification('Failed to clear session. Please refresh the page.', 'error');
        }
    } catch (error) {
        console.error('Error clearing session:', error);
        showNotification('Error clearing session. Please refresh the page.', 'error');
    }
}

// Global error handling
function initErrorHandling() {
    window.addEventListener('error', function(event) {
        console.error('Global error:', event.error);
        showNotification('An unexpected error occurred. Please refresh the page.', 'error');
    });
    
    window.addEventListener('unhandledrejection', function(event) {
        console.error('Unhandled promise rejection:', event.reason);
        showNotification('A network error occurred. Please check your connection.', 'warning');
    });
}

// Upload page functionality
function initUploadPage() {
    const fileInput = document.getElementById('file-input');
    const uploadArea = document.getElementById('file-upload-area');
    const uploadBtn = document.getElementById('upload-btn');
    const uploadForm = document.getElementById('upload-form');
    const fileInfo = document.getElementById('file-info');
    const fileName = document.getElementById('file-name');
    const fileSize = document.getElementById('file-size');

    if (!fileInput || !uploadArea) return;

    let isUploading = false; // Prevent double uploads

    // File upload area click handler
    uploadArea.addEventListener('click', (e) => {
        // Don't trigger if clicking on file info area or during upload
        if (!e.target.closest('.file-info') && !isUploading) {
            fileInput.click();
        }
    });

    // Drag and drop handlers
    uploadArea.addEventListener('dragover', handleDragOver);
    uploadArea.addEventListener('dragleave', handleDragLeave);
    uploadArea.addEventListener('drop', handleDrop);

    // File input change handler
    fileInput.addEventListener('change', handleFileSelect);

    // Form submit handler
    if (uploadForm) {
        uploadForm.addEventListener('submit', handleFormSubmit);
    }

    function handleDragOver(e) {
        e.preventDefault();
        if (!isUploading) {
            uploadArea.classList.add('drag-over');
        }
    }

    function handleDragLeave(e) {
        // Only remove drag-over if leaving the upload area entirely
        if (!uploadArea.contains(e.relatedTarget) && !isUploading) {
            uploadArea.classList.remove('drag-over');
        }
    }

    function handleDrop(e) {
        e.preventDefault();
        uploadArea.classList.remove('drag-over');
        
        if (isUploading) return;
        
        const files = e.dataTransfer.files;
        if (files.length > 0) {
            if (validateFile(files[0])) {
                // Create a new FileList-like object
                const dt = new DataTransfer();
                dt.items.add(files[0]);
                fileInput.files = dt.files;
                updateFileInfo(files[0]);
            }
        }
    }

    function handleFileSelect(e) {
        if (isUploading) return;
        
        if (e.target.files.length > 0) {
            if (validateFile(e.target.files[0])) {
                updateFileInfo(e.target.files[0]);
            } else {
                // Clear the input if file is invalid
                e.target.value = '';
                hideFileInfo();
            }
        }
    }

    function validateFile(file) {
        // Check file type
        if (file.type !== 'application/pdf') {
            showNotification('Please select a PDF file.', 'error');
            return false;
        }

        // Check file size (25MB limit)
        const maxSize = 25 * 1024 * 1024;
        if (file.size > maxSize) {
            showNotification('File is too large. Maximum size is 25MB.', 'error');
            return false;
        }

        // Check if file is not empty
        if (file.size === 0) {
            showNotification('The selected file appears to be empty.', 'error');
            return false;
        }

        return true;
    }

    function updateFileInfo(file) {
        if (fileName) fileName.textContent = file.name;
        if (fileSize) fileSize.textContent = formatFileSize(file.size);
        if (fileInfo) fileInfo.style.display = 'block';
        if (uploadBtn) {
            uploadBtn.disabled = false;
            uploadBtn.classList.add('ready');
        }
        uploadArea.classList.add('file-selected');
        
        // Show file type icon
        const uploadIcon = uploadArea.querySelector('.upload-icon');
        if (uploadIcon) {
            uploadIcon.textContent = '📄';
        }
    }

    function hideFileInfo() {
        if (fileInfo) fileInfo.style.display = 'none';
        if (uploadBtn) {
            uploadBtn.disabled = true;
            uploadBtn.classList.remove('ready');
        }
        uploadArea.classList.remove('file-selected');
        
        // Reset upload icon
        const uploadIcon = uploadArea.querySelector('.upload-icon');
        if (uploadIcon) {
            uploadIcon.textContent = '📁';
        }
    }

    function handleFormSubmit(e) {
        if (isUploading) {
            e.preventDefault();
            showNotification('Upload already in progress. Please wait.', 'warning');
            return;
        }
        
        if (!fileInput.files.length) {
            e.preventDefault();
            showNotification('Please select a PDF file to upload.', 'error');
            return;
        }

        // Validate file again before upload
        if (!validateFile(fileInput.files[0])) {
            e.preventDefault();
            return;
        }

        // Set uploading state
        isUploading = true;
        
        // Show loading state
        showLoadingOverlay('Processing your document...');
        
        if (uploadBtn) {
            uploadBtn.disabled = true;
            uploadBtn.innerHTML = '<div class="loading-spinner-small"></div><span class="btn-text">Processing...</span>';
        }
        
        // Disable the upload area
        uploadArea.classList.add('uploading');
        
        // Add timeout fallback
        setTimeout(() => {
            if (isUploading) {
                hideLoadingOverlay();
                showNotification('Upload is taking longer than expected. Please check your connection.', 'warning');
            }
        }, 30000); // 30 second timeout
    }
    
    // Reset upload state if needed (for page reload scenarios)
    window.addEventListener('beforeunload', () => {
        isUploading = false;
    });
}

// Viewer page functionality
function initViewerPage() {
    initTabs();
    initQAndA();
}

function initTabs() {
    const tabButtons = document.querySelectorAll('.tab-btn');
    const tabContents = document.querySelectorAll('.tab-content');

    tabButtons.forEach(button => {
        button.addEventListener('click', () => {
            const tabName = button.getAttribute('data-tab');
            switchTab(tabName, tabButtons, tabContents);
        });
    });
}

function switchTab(tabName, tabButtons, tabContents) {
    // Remove active class from all tabs and contents
    tabButtons.forEach(btn => btn.classList.remove('active'));
    tabContents.forEach(content => content.classList.remove('active'));
    
    // Add active class to selected tab and content
    const activeButton = document.querySelector(`[data-tab="${tabName}"]`);
    const activeContent = document.getElementById(`${tabName}-tab`);
    
    if (activeButton) activeButton.classList.add('active');
    if (activeContent) activeContent.classList.add('active');
}

function initQAndA() {
    const askBtn = document.getElementById('ask-btn');
    const questionInput = document.getElementById('question-input');
    const answerArea = document.getElementById('answer-area');
    const qaHistoryList = document.getElementById('qa-history-list');
    const quickQuestionButtons = document.querySelectorAll('.quick-question-btn');

    if (!askBtn || !questionInput || !answerArea) return;

    let qaCounter = 0;
    let qaHistory = [];

    // Quick question buttons
    quickQuestionButtons.forEach(button => {
        button.addEventListener('click', () => {
            const question = button.getAttribute('data-question');
            questionInput.value = question;
            askQuestion();
        });
    });

    // Ask button click
    askBtn.addEventListener('click', askQuestion);

    // Enter key in textarea (Ctrl+Enter to submit)
    questionInput.addEventListener('keydown', (e) => {
        if ((e.key === 'Enter' && e.ctrlKey) || (e.key === 'Enter' && !e.shiftKey)) {
            e.preventDefault();
            askQuestion();
        }
    });

    // Auto-resize textarea
    questionInput.addEventListener('input', autoResizeTextarea);

    async function askQuestion() {
        const question = questionInput.value.trim();
        if (!question) {
            showNotification('Please enter a question.', 'warning');
            return;
        }

        if (question.length > 500) {
            showNotification('Question is too long. Please keep it under 500 characters.', 'error');
            return;
        }

        // Update UI to loading state
        setAskButtonLoading(true);
        showAnswerLoading();

        try {
            const response = await fetch('/ask', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ question })
            });

            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }

            const data = await response.json();

            if (data.error) {
                showAnswerError(data.error);
            } else {
                showAnswer(question, data.answer, data.cached);
                addToQAHistory(question, data.answer, data.cached);
                questionInput.value = '';
                autoResizeTextarea({ target: questionInput });
            }
        } catch (error) {
            console.error('Q&A request failed:', error);
            showAnswerError('Failed to get an answer. Please check your connection and try again.');
        } finally {
            setAskButtonLoading(false);
        }
    }

    function setAskButtonLoading(loading) {
        askBtn.disabled = loading;
        if (loading) {
            askBtn.innerHTML = '<div class="loading-spinner-small"></div><span class="btn-text">Thinking...</span>';
        } else {
            askBtn.innerHTML = '<span class="btn-icon">🔍</span><span class="btn-text">Ask Question</span>';
        }
    }

    function showAnswerLoading() {
        answerArea.innerHTML = `
            <div class="answer-loading">
                <div class="loading-spinner"></div>
                <p>Analyzing your question...</p>
                <p class="loading-subtext">This may take a moment</p>
            </div>
        `;
    }

    function showAnswer(question, answer, cached) {
        const timestamp = new Date().toLocaleTimeString();
        const cachedBadge = cached ? '<span class="cached-badge">📋 Cached</span>' : '<span class="fresh-badge">✨ Fresh</span>';
        
        answerArea.innerHTML = `
            <div class="answer-container">
                <div class="question-display">
                    <span class="question-icon">❓</span>
                    <span class="question-text">${escapeHtml(question)}</span>
                </div>
                <div class="answer-display">
                    <span class="answer-icon">💡</span>
                    <div class="answer-content">
                        <div class="answer-text">${formatAnswer(answer)}</div>
                        <div class="answer-meta">
                            <span class="timestamp">${timestamp}</span>
                            ${cachedBadge}
                        </div>
                    </div>
                </div>
            </div>
        `;
        
        // Scroll to answer
        answerArea.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }

    function showAnswerError(errorMessage) {
        answerArea.innerHTML = `
            <div class="answer-error">
                <span class="error-icon">⚠️</span>
                <p class="error-text">${escapeHtml(errorMessage)}</p>
                <button class="retry-btn" onclick="document.getElementById('ask-btn').click()">
                    Try Again
                </button>
            </div>
        `;
    }

    function addToQAHistory(question, answer, cached) {
        qaCounter++;
        const timestamp = new Date().toLocaleTimeString();
        const entry = { question, answer, cached, timestamp, id: qaCounter };
        qaHistory.unshift(entry);

        updateQAHistoryDisplay();
    }

    function updateQAHistoryDisplay() {
        if (!qaHistoryList) return;

        qaHistoryList.innerHTML = '';
        
        qaHistory.slice(0, 10).forEach(entry => { // Show last 10 Q&As
            const historyItem = document.createElement('div');
            historyItem.className = 'history-item';
            historyItem.innerHTML = createHistoryItemHTML(entry);
            qaHistoryList.appendChild(historyItem);
        });

        // Show history section if there are items
        const historySection = document.getElementById('qa-history');
        if (historySection) {
            historySection.style.display = qaHistory.length > 0 ? 'block' : 'none';
        }
    }

    function createHistoryItemHTML(entry) {
        const cachedBadge = entry.cached ? '<span class="history-cached">📋</span>' : '';
        
        return `
            <div class="history-question" onclick="toggleHistoryAnswer(${entry.id})">
                <span class="history-q-icon">❓</span>
                <span class="history-q-text">${escapeHtml(entry.question)}</span>
                <span class="history-toggle">▼</span>
            </div>
            <div class="history-answer" id="history-answer-${entry.id}" style="display: none;">
                <span class="history-a-icon">💡</span>
                <div class="history-a-content">
                    ${formatAnswer(entry.answer)}
                    <div class="history-meta">
                        <span class="history-time">${entry.timestamp}</span>
                        ${cachedBadge}
                    </div>
                </div>
            </div>
        `;
    }

    // Make toggleHistoryAnswer global for onclick handlers
    window.toggleHistoryAnswer = function(id) {
        const answerDiv = document.getElementById(`history-answer-${id}`);
        if (!answerDiv) return;

        const isVisible = answerDiv.style.display !== 'none';
        answerDiv.style.display = isVisible ? 'none' : 'block';
        
        // Update toggle icon
        const toggleIcon = answerDiv.previousElementSibling?.querySelector('.history-toggle');
        if (toggleIcon) {
            toggleIcon.textContent = isVisible ? '▼' : '▲';
        }
    };

    function autoResizeTextarea(event) {
        const textarea = event.target;
        textarea.style.height = 'auto';
        textarea.style.height = Math.min(textarea.scrollHeight, 120) + 'px';
    }
}

// Utility functions
function formatAnswer(answer) {
    return escapeHtml(answer)
        .replace(/\n\n/g, '</p><p>')
        .replace(/\n/g, '<br>')
        .replace(/^(.*)$/gm, '<p>$1</p>')
        .replace(/<p><\/p>/g, '')
        .replace(/"([^"]+)"/g, '<span class="quote">"$1"</span>');
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function formatFileSize(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
}

function showLoadingOverlay(message = 'Processing...') {
    const overlay = document.getElementById('loading-overlay');
    if (overlay) {
        const loadingText = overlay.querySelector('.loading-text');
        if (loadingText) loadingText.textContent = message;
        overlay.style.display = 'flex';
    }
}

function hideLoadingOverlay() {
    const overlay = document.getElementById('loading-overlay');
    if (overlay) {
        overlay.style.display = 'none';
    }
}

function showNotification(message, type = 'info') {
    // Create notification element
    const notification = document.createElement('div');
    notification.className = `flash-message flash-${type}`;
    notification.innerHTML = `
        <span class="flash-icon">
            ${type === 'error' ? '⚠️' : type === 'warning' ? '⚠️' : 'ℹ️'}
        </span>
        <span class="flash-text">${escapeHtml(message)}</span>
        <button class="flash-close" onclick="this.parentElement.remove()">×</button>
    `;

    // Add to page
    const container = document.querySelector('.container main') || document.body;
    container.insertBefore(notification, container.firstChild);

    // Auto-remove after delay
    setTimeout(() => {
        if (notification.parentNode) {
            notification.remove();
        }
    }, type === 'error' ? 8000 : 5000);
}

// Modal System
function initModalSystem() {
    const modalOverlay = document.getElementById('modal-overlay');
    const modalTriggers = document.querySelectorAll('.modal-trigger');
    const modalCloses = document.querySelectorAll('.modal-close');
    
    // Open modal
    modalTriggers.forEach(trigger => {
        trigger.addEventListener('click', function(e) {
            e.preventDefault();
            const modalId = this.getAttribute('data-modal');
            const modal = document.getElementById(modalId);
            
            if (modal && modalOverlay) {
                // Hide all modals first
                const allModals = modalOverlay.querySelectorAll('.modal');
                allModals.forEach(m => m.style.display = 'none');
                
                // Show target modal
                modal.style.display = 'block';
                modalOverlay.classList.add('active');
                document.body.style.overflow = 'hidden'; // Prevent background scrolling
            }
        });
    });
    
    // Close modal
    modalCloses.forEach(closeBtn => {
        closeBtn.addEventListener('click', closeModal);
    });
    
    // Close modal when clicking overlay
    if (modalOverlay) {
        modalOverlay.addEventListener('click', function(e) {
            if (e.target === modalOverlay) {
                closeModal();
            }
        });
    }
    
    // Close modal with Escape key
    document.addEventListener('keydown', function(e) {
        if (e.key === 'Escape' && modalOverlay && modalOverlay.classList.contains('active')) {
            closeModal();
        }
    });
    
    // Initialize contact form
    initContactForm();
}

function closeModal() {
    const modalOverlay = document.getElementById('modal-overlay');
    if (modalOverlay) {
        modalOverlay.classList.remove('active');
        document.body.style.overflow = ''; // Restore scrolling
        
        // Hide all modals after transition
        setTimeout(() => {
            const allModals = modalOverlay.querySelectorAll('.modal');
            allModals.forEach(modal => modal.style.display = 'none');
        }, 200);
    }
}

function initContactForm() {
    const contactForm = document.getElementById('contact-form');
    if (contactForm) {
        contactForm.addEventListener('submit', function(e) {
            e.preventDefault();
            
            const formData = new FormData(contactForm);
            const name = formData.get('name');
            const email = formData.get('email');
            const message = formData.get('message');
            
            // Simulate form submission
            const submitBtn = contactForm.querySelector('button[type="submit"]');
            const originalText = submitBtn.textContent;
            
            submitBtn.disabled = true;
            submitBtn.innerHTML = '<span class="spinner"></span> Sending...';
            
            setTimeout(() => {
                submitBtn.disabled = false;
                submitBtn.textContent = originalText;
                
                // Show success message
                showNotification('Message sent successfully! Thank you for your feedback.', 'success');
                contactForm.reset();
                closeModal();
            }, 2000);
        });
    }
}

// Export functions for use in templates
window.InsightIQ = {
    showNotification,
    showLoadingOverlay,
    hideLoadingOverlay,
    formatFileSize,
    escapeHtml,
    closeModal,
    initModalSystem
};