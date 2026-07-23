# Telegram AI RAG Bot

A production-ready Telegram bot powered by OpenAI's GPT-4 with Retrieval-Augmented Generation (RAG) capabilities. This bot enables users to upload documents and ask intelligent questions about their content.

## Features

✨ **Core Capabilities**
- **RAG System**: Retrieve relevant information from uploaded documents and generate context-aware responses
- **Conversational AI**: Maintains multi-turn conversations with context awareness
- **Document Management**: Upload and store multiple documents for retrieval
- **Error Handling**: Robust error handling with automatic retries and graceful fallbacks
- **Conversation History**: Track and retrieve recent conversations
- **Production Logging**: Comprehensive logging for monitoring and debugging

🔧 **Technical Features**
- **Async/Await**: Fully asynchronous message handling
- **Webhook Support**: Ready for webhook-based deployment
- **Rate Limiting**: Automatic retry logic with exponential backoff
- **Database Persistence**: SQLite for conversation and document storage
- **Docker Support**: Containerized deployment
- **Error Monitoring**: Structured error logging and tracking

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Telegram User                             │
└────────────────────┬────────────────────────────────────────┘
                     │
                     ▼
        ┌────────────────────────────┐
        │  Telegram Bot API          │
        │  (python-telegram-bot)     │
        └────────────┬───────────────┘
                     │
        ┌────────────▼───────────────┐
        │  Message Handler           │
        │  - Document Upload         │
        │  - User Queries            │
        │  - Commands                │
        └────────────┬───────────────┘
                     │
        ┌────────────▼───────────────────────────────┐
        │  RAG Pipeline                              │
        │  - Document Retrieval                      │
        │  - Context Building                        │
        │  - Conversation History                    │
        └────────────┬────────────────────────────────┘
                     │
        ┌────────────▼───────────────┐
        │  OpenAI GPT-4 API          │
        │  - Chat Completions        │
        │  - Embeddings (optional)   │
        └────────────┬───────────────┘
                     │
        ┌────────────▼───────────────┐
        │  SQLite Database           │
        │  - Conversations           │
        │  - Documents               │
        │  - Error Logs              │
        └────────────────────────────┘
```

## Installation

### Prerequisites
- Python 3.11+
- Telegram Bot Token (from BotFather)
- OpenAI API Key

### Local Setup

1. **Clone the repository**
```bash
git clone https://github.com/riham-tarabay/telegram-ai-rag-bot.git
cd telegram-ai-rag-bot
```

2. **Create virtual environment**
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. **Install dependencies**
```bash
pip install -r requirements.txt
```

4. **Configure environment**
```bash
cp .env.example .env
# Edit .env with your credentials
# TELEGRAM_BOT_TOKEN=your_token
# OPENAI_API_KEY=your_key
```

5. **Run the bot**
```bash
python bot.py
```

### Docker Deployment

1. **Build image**
```bash
docker build -t telegram-ai-rag-bot .
```

2. **Run container**
```bash
docker run -d \
  --name telegram-bot \
  -e TELEGRAM_BOT_TOKEN=your_token \
  -e OPENAI_API_KEY=your_key \
  -v bot-data:/app/data \
  telegram-ai-rag-bot
```

3. **View logs**
```bash
docker logs -f telegram-bot
```

## Usage

### Commands

| Command | Description |
|---------|-------------|
| `/start` | Initialize the bot and show welcome message |
| `/help` | Display detailed help and usage guide |
| `/history` | Show last 5 conversations |
| `/clear` | Clear conversation history |

### Workflow

1. **Start the bot**
   ```
   /start
   ```

2. **Upload a document**
   - Send any text file, PDF, or document
   - Bot confirms upload and readiness

3. **Ask questions**
   - Type your question about the document
   - Bot retrieves relevant content and generates response

4. **Review history**
   - Use `/history` to see recent conversations
   - Use `/clear` to reset history

## API Integration

### Message Flow

```
User Message
    ↓
[Validation & Logging]
    ↓
[Retrieve User Documents]
    ↓
[Build Context from Documents]
    ↓
[Retrieve Conversation History]
    ↓
[Call OpenAI GPT-4]
    ├─ System Prompt
    ├─ Conversation History
    ├─ Document Context
    └─ User Query
    ↓
[Save to Database]
    ↓
[Send Response to User]
```

### Error Handling

The bot implements comprehensive error handling:

- **Rate Limiting**: Automatic retry with exponential backoff (up to 3 attempts)
- **API Errors**: Graceful fallback with user-friendly messages
- **Database Errors**: Logged and tracked for monitoring
- **Telegram Errors**: Handled separately with appropriate responses
- **Timeout Handling**: 30-second timeout on API calls

## Database Schema

### Conversations Table
```sql
CREATE TABLE conversations (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    message TEXT NOT NULL,
    response TEXT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    status TEXT DEFAULT 'completed'
);
```

### Documents Table
```sql
CREATE TABLE documents (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    filename TEXT NOT NULL,
    content TEXT NOT NULL,
    embedding TEXT,
    uploaded_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

### Error Logs Table
```sql
CREATE TABLE error_logs (
    id INTEGER PRIMARY KEY,
    user_id INTEGER,
    error_type TEXT NOT NULL,
    error_message TEXT NOT NULL,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

## Monitoring & Logging

### Log Levels
- `INFO`: Normal operations, bot events
- `WARNING`: Rate limits, retries
- `ERROR`: API errors, database issues
- `DEBUG`: Detailed operation traces

### Log Output
```
2024-07-23 10:30:45,123 - __main__ - INFO - User 123456789 started the bot
2024-07-23 10:31:12,456 - __main__ - INFO - Document uploaded by user 123456789: sample.txt
2024-07-23 10:31:45,789 - __main__ - INFO - Response sent to user 123456789
```

### Error Monitoring
All errors are logged to the database for analysis:
```python
# View recent errors
SELECT * FROM error_logs ORDER BY timestamp DESC LIMIT 10;
```

## Performance Considerations

### Optimization Tips
1. **Document Size**: Keep individual documents under 10MB
2. **Context Window**: Limit context to 2000 characters for token efficiency
3. **Conversation History**: Store only last 5 conversations for context
4. **Retry Logic**: Exponential backoff prevents rate limit hammering

### Scalability
- SQLite suitable for single-user/small-scale deployments
- For larger scale, migrate to PostgreSQL
- Consider Redis for caching embeddings
- Implement async task queue (Celery) for heavy processing

## Security

### Best Practices Implemented
- ✅ Environment variables for secrets (no hardcoding)
- ✅ Input validation on all user messages
- ✅ Error messages don't expose internal details
- ✅ Database queries use parameterized statements
- ✅ Timeout on external API calls
- ✅ Structured logging without sensitive data

### Additional Recommendations
- Use HTTPS/TLS for webhook deployment
- Implement rate limiting per user
- Add authentication for admin commands
- Encrypt sensitive data in database
- Regular security audits of dependencies

## Troubleshooting

### Bot doesn't respond
1. Check `TELEGRAM_BOT_TOKEN` is correct
2. Verify bot is running: `python bot.py`
3. Check logs: `tail -f bot.log`

### API errors
1. Verify `OPENAI_API_KEY` is valid
2. Check API quota and billing
3. Review error logs in database

### Database issues
1. Ensure write permissions in directory
2. Check disk space
3. Verify SQLite installation

## Development

### Running Tests
```bash
# Unit tests (to be implemented)
pytest tests/

# Integration tests
pytest tests/integration/
```

### Code Quality
```bash
# Format code
black bot.py

# Lint
pylint bot.py

# Type checking
mypy bot.py
```

## Deployment

### Production Checklist
- [ ] Set `LOG_LEVEL=WARNING` in production
- [ ] Use PostgreSQL instead of SQLite
- [ ] Enable HTTPS for webhook
- [ ] Set up monitoring and alerting
- [ ] Configure backup strategy
- [ ] Test error scenarios
- [ ] Document API keys management
- [ ] Set up CI/CD pipeline

### Webhook Deployment
```python
# Instead of polling, use webhook
application.run_webhook(
    listen="0.0.0.0",
    port=8443,
    url_path="/telegram",
    webhook_url="https://yourdomain.com/telegram"
)
```

## Contributing

Contributions welcome! Please:
1. Fork the repository
2. Create feature branch: `git checkout -b feature/amazing-feature`
3. Commit changes: `git commit -m 'Add amazing feature'`
4. Push to branch: `git push origin feature/amazing-feature`
5. Open Pull Request

## License

This project is licensed under the MIT License - see LICENSE file for details.

## Support

For issues, questions, or suggestions:
- Open an issue on GitHub
- Contact: rihamtarabay.rt@gmail.com
- LinkedIn: https://www.linkedin.com/in/rihamtarabay/

## Acknowledgments

- **python-telegram-bot**: Telegram Bot API wrapper
- **OpenAI**: GPT-4 and API services
- **SQLite**: Lightweight database solution

---

**Built with ❤️ by Riham Tarabay**
