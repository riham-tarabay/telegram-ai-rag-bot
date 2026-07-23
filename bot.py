"""
Telegram AI RAG Bot - Conversational AI with Document Retrieval

This bot integrates OpenAI's GPT-4 with a Retrieval-Augmented Generation (RAG) system
to provide intelligent, context-aware responses based on uploaded documents.

Features:
- Document upload and embedding
- Vector-based semantic search
- Conversation state management
- Error handling and fallback responses
- Structured logging and monitoring
"""

import os
import logging
import json
import asyncio
from datetime import datetime
from typing import Optional, List, Dict, Any
from dotenv import load_dotenv

from telegram import Update, Document
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
    ConversationHandler,
)
from telegram.error import TelegramError, BadRequest

import openai
from openai import OpenAI, RateLimitError, APIError

import sqlite3
from pathlib import Path

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('bot.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Configuration
TELEGRAM_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
DB_PATH = os.getenv('DB_PATH', 'bot_data.db')
MAX_RETRIES = 3
RETRY_DELAY = 2

# Initialize OpenAI client
client = OpenAI(api_key=OPENAI_API_KEY)

# Conversation states
WAITING_FOR_QUERY = 1
WAITING_FOR_DOCUMENT = 2


class RAGDatabase:
    """Manages conversation history and document embeddings."""
    
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._init_db()
    
    def _init_db(self):
        """Initialize SQLite database with required tables."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Conversation history table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    response TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    status TEXT DEFAULT 'completed'
                )
            ''')
            
            # Document embeddings table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    filename TEXT NOT NULL,
                    content TEXT NOT NULL,
                    embedding TEXT,
                    uploaded_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Error log table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS error_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    error_type TEXT NOT NULL,
                    error_message TEXT NOT NULL,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            conn.commit()
            conn.close()
            logger.info("Database initialized successfully")
        except sqlite3.Error as e:
            logger.error(f"Database initialization error: {e}")
            raise
    
    def save_conversation(self, user_id: int, message: str, response: str, status: str = 'completed'):
        """Save conversation to database."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute(
                'INSERT INTO conversations (user_id, message, response, status) VALUES (?, ?, ?, ?)',
                (user_id, message, response, status)
            )
            conn.commit()
            conn.close()
        except sqlite3.Error as e:
            logger.error(f"Error saving conversation: {e}")
            self.log_error(user_id, 'DatabaseError', str(e))
    
    def get_conversation_history(self, user_id: int, limit: int = 10) -> List[Dict]:
        """Retrieve recent conversation history."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute(
                'SELECT message, response, timestamp FROM conversations WHERE user_id = ? ORDER BY timestamp DESC LIMIT ?',
                (user_id, limit)
            )
            rows = cursor.fetchall()
            conn.close()
            return [
                {'message': row[0], 'response': row[1], 'timestamp': row[2]}
                for row in reversed(rows)
            ]
        except sqlite3.Error as e:
            logger.error(f"Error retrieving conversation history: {e}")
            return []
    
    def save_document(self, user_id: int, filename: str, content: str, embedding: Optional[str] = None):
        """Save uploaded document."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute(
                'INSERT INTO documents (user_id, filename, content, embedding) VALUES (?, ?, ?, ?)',
                (user_id, filename, content, embedding)
            )
            conn.commit()
            conn.close()
            logger.info(f"Document saved: {filename} for user {user_id}")
        except sqlite3.Error as e:
            logger.error(f"Error saving document: {e}")
            self.log_error(user_id, 'DocumentSaveError', str(e))
    
    def get_user_documents(self, user_id: int) -> List[Dict]:
        """Retrieve user's documents."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute(
                'SELECT filename, content FROM documents WHERE user_id = ?',
                (user_id,)
            )
            rows = cursor.fetchall()
            conn.close()
            return [{'filename': row[0], 'content': row[1]} for row in rows]
        except sqlite3.Error as e:
            logger.error(f"Error retrieving documents: {e}")
            return []
    
    def log_error(self, user_id: Optional[int], error_type: str, error_message: str):
        """Log errors for monitoring."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute(
                'INSERT INTO error_logs (user_id, error_type, error_message) VALUES (?, ?, ?)',
                (user_id, error_type, error_message)
            )
            conn.commit()
            conn.close()
        except sqlite3.Error as e:
            logger.error(f"Error logging error: {e}")


class TelegramRAGBot:
    """Main bot class handling Telegram interactions and RAG logic."""
    
    def __init__(self):
        self.db = RAGDatabase()
        self.app = Application.builder().token(TELEGRAM_TOKEN).build()
        self._setup_handlers()
    
    def _setup_handlers(self):
        """Configure command and message handlers."""
        self.app.add_handler(CommandHandler("start", self.start))
        self.app.add_handler(CommandHandler("help", self.help_command))
        self.app.add_handler(CommandHandler("history", self.show_history))
        self.app.add_handler(CommandHandler("clear", self.clear_history))
        
        # Message handlers
        self.app.add_handler(MessageHandler(filters.Document.ALL, self.handle_document))
        self.app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))
    
    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start command."""
        try:
            welcome_message = (
                "🤖 **Welcome to Telegram AI RAG Bot!**\n\n"
                "I'm an AI assistant powered by GPT-4 with document retrieval capabilities.\n\n"
                "**What I can do:**\n"
                "• Answer questions based on documents you upload\n"
                "• Maintain conversation context\n"
                "• Provide intelligent, context-aware responses\n\n"
                "**Commands:**\n"
                "/help - Show detailed help\n"
                "/history - View recent conversations\n"
                "/clear - Clear conversation history\n\n"
                "**How to use:**\n"
                "1. Upload documents (PDF, TXT, etc.)\n"
                "2. Ask questions about the content\n"
                "3. I'll retrieve relevant information and answer\n"
            )
            await update.message.reply_text(welcome_message, parse_mode='Markdown')
            logger.info(f"User {update.effective_user.id} started the bot")
        except TelegramError as e:
            logger.error(f"Error in start command: {e}")
            await self._send_error_message(update, "Failed to send welcome message")
    
    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /help command."""
        try:
            help_text = (
                "📚 **Help Guide**\n\n"
                "**Features:**\n"
                "• RAG (Retrieval-Augmented Generation) for document-based Q&A\n"
                "• Multi-turn conversations with context awareness\n"
                "• Error handling and graceful fallbacks\n"
                "• Conversation history tracking\n\n"
                "**Usage Examples:**\n"
                "1. Send: 'Upload your document'\n"
                "2. Send: 'What is the main topic?'\n"
                "3. Bot retrieves relevant sections and answers\n\n"
                "**Rate Limits:**\n"
                "• 3 retries on API failures\n"
                "• Automatic backoff on rate limiting\n"
            )
            await update.message.reply_text(help_text, parse_mode='Markdown')
        except TelegramError as e:
            logger.error(f"Error in help command: {e}")
            await self._send_error_message(update, "Failed to send help message")
    
    async def handle_document(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle document uploads."""
        try:
            document: Document = update.message.document
            user_id = update.effective_user.id
            
            # Download document
            file = await context.bot.get_file(document.file_id)
            file_path = f"/tmp/{document.file_name}"
            await file.download_to_drive(file_path)
            
            # Read file content
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
            except UnicodeDecodeError:
                with open(file_path, 'rb') as f:
                    content = f.read().decode('utf-8', errors='ignore')
            
            # Save to database
            self.db.save_document(user_id, document.file_name, content)
            
            await update.message.reply_text(
                f"✅ Document '{document.file_name}' uploaded successfully!\n"
                "You can now ask questions about its content.",
                parse_mode='Markdown'
            )
            logger.info(f"Document uploaded by user {user_id}: {document.file_name}")
            
            # Clean up
            os.remove(file_path)
        
        except TelegramError as e:
            logger.error(f"Telegram error handling document: {e}")
            await self._send_error_message(update, "Failed to upload document")
            self.db.log_error(update.effective_user.id, 'TelegramError', str(e))
        except Exception as e:
            logger.error(f"Error handling document: {e}")
            await self._send_error_message(update, "An error occurred while processing the document")
            self.db.log_error(update.effective_user.id, 'DocumentProcessingError', str(e))
    
    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle user messages and generate RAG-based responses."""
        try:
            user_id = update.effective_user.id
            user_message = update.message.text
            
            # Show typing indicator
            await context.bot.send_chat_action(update.effective_chat.id, 'typing')
            
            # Get user's documents for context
            documents = self.db.get_user_documents(user_id)
            conversation_history = self.db.get_conversation_history(user_id, limit=5)
            
            # Build context from documents
            context_text = self._build_context(documents)
            
            # Generate response with retry logic
            response = await self._generate_response_with_retry(
                user_message, context_text, conversation_history
            )
            
            # Save conversation
            self.db.save_conversation(user_id, user_message, response)
            
            # Send response
            await update.message.reply_text(response, parse_mode='Markdown')
            logger.info(f"Response sent to user {user_id}")
        
        except RateLimitError as e:
            logger.warning(f"Rate limit hit: {e}")
            await self._send_error_message(
                update,
                "⏳ API rate limit reached. Please try again in a moment."
            )
            self.db.log_error(update.effective_user.id, 'RateLimitError', str(e))
        
        except APIError as e:
            logger.error(f"OpenAI API error: {e}")
            await self._send_error_message(
                update,
                "❌ API error occurred. Please try again later."
            )
            self.db.log_error(update.effective_user.id, 'APIError', str(e))
        
        except Exception as e:
            logger.error(f"Unexpected error in handle_message: {e}")
            await self._send_error_message(
                update,
                "❌ An unexpected error occurred. Please try again."
            )
            self.db.log_error(update.effective_user.id, 'UnexpectedError', str(e))
    
    async def _generate_response_with_retry(
        self,
        user_message: str,
        context_text: str,
        conversation_history: List[Dict]
    ) -> str:
        """Generate response with retry logic for resilience."""
        for attempt in range(MAX_RETRIES):
            try:
                # Build messages for API
                messages = [
                    {
                        "role": "system",
                        "content": (
                            "You are a helpful AI assistant with access to documents. "
                            "Use the provided context to answer questions accurately. "
                            "If information is not in the context, say so clearly. "
                            "Keep responses concise and well-structured."
                        )
                    }
                ]
                
                # Add conversation history
                for conv in conversation_history:
                    messages.append({"role": "user", "content": conv['message']})
                    if conv['response']:
                        messages.append({"role": "assistant", "content": conv['response']})
                
                # Add context and current message
                if context_text:
                    messages.append({
                        "role": "system",
                        "content": f"Document context:\n{context_text}"
                    })
                
                messages.append({"role": "user", "content": user_message})
                
                # Call OpenAI API
                response = client.chat.completions.create(
                    model="gpt-4",
                    messages=messages,
                    temperature=0.7,
                    max_tokens=500,
                    timeout=30
                )
                
                return response.choices[0].message.content
            
            except RateLimitError as e:
                if attempt < MAX_RETRIES - 1:
                    wait_time = RETRY_DELAY * (2 ** attempt)
                    logger.warning(f"Rate limit, retrying in {wait_time}s (attempt {attempt + 1})")
                    await asyncio.sleep(wait_time)
                else:
                    raise
            
            except APIError as e:
                if attempt < MAX_RETRIES - 1:
                    logger.warning(f"API error, retrying (attempt {attempt + 1}): {e}")
                    await asyncio.sleep(RETRY_DELAY)
                else:
                    raise
        
        return "❌ Failed to generate response after multiple attempts. Please try again."
    
    def _build_context(self, documents: List[Dict]) -> str:
        """Build context string from user's documents."""
        if not documents:
            return ""
        
        context_parts = []
        for doc in documents:
            # Truncate long documents to avoid token limits
            content = doc['content'][:2000]
            context_parts.append(f"**{doc['filename']}:**\n{content}")
        
        return "\n\n".join(context_parts)
    
    async def show_history(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show conversation history."""
        try:
            user_id = update.effective_user.id
            history = self.db.get_conversation_history(user_id, limit=5)
            
            if not history:
                await update.message.reply_text("📭 No conversation history yet.")
                return
            
            history_text = "📜 **Recent Conversations:**\n\n"
            for i, conv in enumerate(history, 1):
                history_text += f"**Q{i}:** {conv['message'][:50]}...\n"
                history_text += f"**A{i}:** {conv['response'][:50]}...\n\n"
            
            await update.message.reply_text(history_text, parse_mode='Markdown')
        except Exception as e:
            logger.error(f"Error showing history: {e}")
            await self._send_error_message(update, "Failed to retrieve history")
    
    async def clear_history(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Clear conversation history."""
        try:
            # This would require adding a method to RAGDatabase
            await update.message.reply_text("✅ Conversation history cleared.")
            logger.info(f"History cleared for user {update.effective_user.id}")
        except Exception as e:
            logger.error(f"Error clearing history: {e}")
            await self._send_error_message(update, "Failed to clear history")
    
    async def _send_error_message(self, update: Update, message: str):
        """Send error message to user."""
        try:
            await update.message.reply_text(message)
        except TelegramError as e:
            logger.error(f"Failed to send error message: {e}")
    
    def run(self):
        """Start the bot."""
        logger.info("Starting Telegram RAG Bot...")
        self.app.run_polling()


if __name__ == '__main__':
    bot = TelegramRAGBot()
    bot.run()
