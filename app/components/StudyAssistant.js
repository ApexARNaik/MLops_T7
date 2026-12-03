/**
 * Enhanced ChatGPT-style Study Assistant Component
 * Manages persistent conversations, file attachments, and conversation-specific libraries
 */
import { persistenceService } from '../services/api.js';

export class StudyAssistantComponent {
  constructor(containerId, services) {
    this.containerId = containerId;
    this.services = services;
    this.currentConversationId = null;
    this.conversations = [];
    this.messages = [];
    this.conversationFiles = {}; // Map of conversation ID to files
    this.selectedFiles = [];
    this.isLoading = false;
  }

  async initialize() {
    try {
      // Load recent conversations
      const response = await persistenceService.recentConversations();
      this.conversations = response.conversations || [];

      // Load first conversation or create new one
      if (this.conversations.length > 0) {
        await this.loadConversation(this.conversations[0].id);
      } else {
        await this.createNewConversation();
      }
    } catch (error) {
      console.error('Failed to initialize Study Assistant:', error);
    }
  }

  async createNewConversation() {
    try {
      const response = await persistenceService.newConversation();
      this.currentConversationId = response.id;
      this.messages = [];
      this.selectedFiles = [];
      this.conversationFiles[response.id] = [];

      this.conversations.unshift({
        id: response.id,
        title: response.title,
        updated_at: new Date().toISOString(),
      });

      this.render();
    } catch (error) {
      console.error('Failed to create conversation:', error);
    }
  }

  async loadConversation(conversationId) {
    try {
      const response = await persistenceService.getConversation(conversationId);
      this.currentConversationId = conversationId;
      this.messages = response.messages.map(m => ({
        role: m.role,
        content: m.content,
        sources: m.sources || [],
        timestamp: new Date(m.created_at),
      }));

      // Load files for this conversation
      this.conversationFiles[conversationId] = response.files || [];
      this.selectedFiles = [];

      this.render();
    } catch (error) {
      console.error('Failed to load conversation:', error);
    }
  }

  async sendMessage(text) {
    if (!text.trim()) return;

    // Ensure conversation exists
    if (!this.currentConversationId) {
      await this.createNewConversation();
    }

    // Add user message
    const userMessage = { role: 'user', content: text, sources: [], timestamp: new Date() };
    this.messages.push(userMessage);

    // Save to backend
    await persistenceService.addMessage(this.currentConversationId, 'user', text, []);

    // Handle file uploads
    for (const file of this.selectedFiles) {
      try {
        const uploaded = await persistenceService.uploadFile(file);
        if (uploaded?.id) {
          if (!this.conversationFiles[this.currentConversationId]) {
            this.conversationFiles[this.currentConversationId] = [];
          }
          this.conversationFiles[this.currentConversationId].push(uploaded);
        }
      } catch (error) {
        console.error('File upload failed:', error);
      }
    }

    this.selectedFiles = [];
    this.isLoading = true;
    this.render();

    try {
      // Get AI response
      const sourceMode = document.querySelector('[data-source-mode]')?.dataset.sourceMode || 'materials';
      const response = await this.services.assistantService.chat({
        message: text,
        source_mode: sourceMode,
        material_ids: this.selectedFiles.map(f => f.id).filter(Boolean),
      });

      const assistantText = response.message?.content || 'The assistant returned no text.';
      const sources = response.message?.sources || [];

      // Add assistant message
      const assistantMessage = { role: 'assistant', content: assistantText, sources, timestamp: new Date() };
      this.messages.push(assistantMessage);

      // Save to backend
      await persistenceService.addMessage(this.currentConversationId, 'assistant', assistantText, sources);

      // Auto-generate conversation title from first message
      if (this.messages.length === 2) {
        const title = text.substring(0, 50).trim();
        await persistenceService.renameConversation(this.currentConversationId, title);
        const conv = this.conversations.find(c => c.id === this.currentConversationId);
        if (conv) conv.title = title;
      }

      this.isLoading = false;
      this.render();
    } catch (error) {
      const errorText = error?.message || 'The assistant request failed.';
      this.messages.push({ role: 'assistant', content: errorText, sources: [], timestamp: new Date() });
      await persistenceService.addMessage(this.currentConversationId, 'assistant', errorText, []);
      this.isLoading = false;
      this.render();
    }
  }

  async deleteConversation(conversationId) {
    if (!confirm('Delete this conversation?')) return;

    try {
      await persistenceService.deleteConversation(conversationId);
      this.conversations = this.conversations.filter(c => c.id !== conversationId);
      delete this.conversationFiles[conversationId];

      if (this.currentConversationId === conversationId) {
        if (this.conversations.length > 0) {
          await this.loadConversation(this.conversations[0].id);
        } else {
          await this.createNewConversation();
        }
      } else {
        this.render();
      }
    } catch (error) {
      console.error('Failed to delete conversation:', error);
    }
  }

  async renameConversation(conversationId, newTitle) {
    try {
      await persistenceService.renameConversation(conversationId, newTitle);
      const conv = this.conversations.find(c => c.id === conversationId);
      if (conv) conv.title = newTitle;
      this.render();
    } catch (error) {
      console.error('Failed to rename conversation:', error);
    }
  }

  async deleteFile(fileId) {
    try {
      await persistenceService.deleteFile(fileId);
      if (this.currentConversationId) {
        this.conversationFiles[this.currentConversationId] =
          this.conversationFiles[this.currentConversationId].filter(f => f.id !== fileId);
      }
      this.render();
    } catch (error) {
      console.error('Failed to delete file:', error);
    }
  }

  renderSidebar() {
    return `
      <div class="chat-sidebar">
        <button class="new-chat-btn" data-action="new-chat">
          <span>+ New Chat</span>
        </button>

        <div class="search-box">
          <input type="text" placeholder="Search conversations..." data-action="search-conversations" />
        </div>

        <div class="conversations-list">
          ${this.conversations.map(conv => `
            <div class="conversation-item ${conv.id === this.currentConversationId ? 'active' : ''}"
                 data-conversation-id="${conv.id}">
              <button class="conv-title" data-action="load-conversation" data-conversation-id="${conv.id}">
                ${this.escapeHtml(conv.title)}
              </button>
              <div class="conv-actions">
                <button class="action-btn" data-action="rename-conversation" data-conversation-id="${conv.id}" title="Rename">
                  ✎
                </button>
                <button class="action-btn danger" data-action="delete-conversation" data-conversation-id="${conv.id}" title="Delete">
                  ✕
                </button>
              </div>
            </div>
          `).join('')}
        </div>
      </div>
    `;
  }

  renderMessagesArea() {
    if (this.messages.length === 0) {
      return `
        <div class="chat-welcome">
          <div class="welcome-header">
            <h2>Welcome to Study Assistant</h2>
            <p>Your AI learning companion. Ask questions, explore materials, and learn effectively.</p>
          </div>

          <div class="suggested-prompts">
            <div class="prompt-label">Try asking:</div>
            ${[
              'Explain a difficult topic',
              'Generate a quiz from my materials',
              'Summarize my notes',
              'Create a study plan',
              'Help me revise for an exam',
            ].map(prompt => `
              <button class="suggested-prompt" data-action="use-prompt" data-prompt="${prompt}">
                ${prompt}
              </button>
            `).join('')}
          </div>
        </div>
      `;
    }

    return `
      <div class="messages-container">
        ${this.messages.map(msg => `
          <div class="message message-${msg.role}">
            <div class="message-avatar">
              ${msg.role === 'assistant' ? 'S' : 'You'}
            </div>
            <div class="message-bubble">
              <div class="message-content">
                ${this.renderMarkdown(msg.content)}
              </div>
              ${msg.sources && msg.sources.length > 0 ? `
                <div class="message-sources">
                  ${msg.sources.map(s => `
                    <a href="${this.escapeHtml(s.url)}" target="_blank" rel="noreferrer">
                      ${this.escapeHtml(s.title)}
                    </a>
                  `).join('')}
                </div>
              ` : ''}
            </div>
          </div>
        `).join('')}
        ${this.isLoading ? `
          <div class="message message-assistant">
            <div class="message-avatar">S</div>
            <div class="message-bubble loading">
              <div class="typing-dots">
                <span></span><span></span><span></span>
              </div>
            </div>
          </div>
        ` : ''}
      </div>
    `;
  }

  renderFileLibrary() {
    const files = this.conversationFiles[this.currentConversationId] || [];

    if (files.length === 0) {
      return `<div class="library-empty">No files in this conversation</div>`;
    }

    return `
      <div class="file-library">
        <div class="library-header">
          <h3>Conversation Library</h3>
          <span class="file-count">${files.length}</span>
        </div>
        <div class="files-list">
          ${files.map(file => `
            <div class="file-item">
              <div class="file-info">
                <div class="file-name">${this.escapeHtml(file.filename)}</div>
                <div class="file-meta">${file.file_type} · ${new Date(file.created_at).toLocaleDateString()}</div>
              </div>
              <div class="file-actions">
                <button class="file-action" data-action="download-file" data-file-id="${file.id}" title="Download">
                  ↓
                </button>
                <button class="file-action danger" data-action="delete-file" data-file-id="${file.id}" title="Delete">
                  ✕
                </button>
              </div>
            </div>
          `).join('')}
        </div>
      </div>
    `;
  }

  renderComposer() {
    return `
      <div class="chat-composer">
        <div class="file-attachments">
          ${this.selectedFiles.length > 0 ? `
            <div class="attached-files">
              ${this.selectedFiles.map((file, idx) => `
                <div class="file-chip">
                  <span>${this.escapeHtml(file.name)}</span>
                  <button data-action="remove-file" data-index="${idx}">✕</button>
                </div>
              `).join('')}
            </div>
          ` : ''}
        </div>

        <form class="message-form" data-action="send-message">
          <div class="composer-input-row">
            <label class="file-upload-label">
              <input type="file" multiple accept=".pdf,.docx,.pptx,.txt,.csv,.png,.jpg,.jpeg"
                     data-action="file-input" style="display:none;" />
              📎
            </label>

            <textarea
              class="message-input"
              placeholder="Ask anything about your studies..."
              data-action="message-input"
              rows="1"
            ></textarea>

            <button type="submit" class="send-btn">
              ${this.isLoading ? '...' : '↑'}
            </button>
          </div>
          <div class="composer-hint">
            Enter to send · Shift+Enter for a new line
          </div>
        </form>
      </div>
    `;
  }

  renderMarkdown(content) {
    // Simple markdown rendering - escape HTML and handle basic formatting
    let html = this.escapeHtml(content);

    // Code blocks
    html = html.replace(/```([\s\S]*?)```/g, '<pre><code>$1</code></pre>');

    // Bold
    html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');

    // Italic
    html = html.replace(/\*(.*?)\*/g, '<em>$1</em>');

    // Line breaks
    html = html.replace(/\n/g, '<br/>');

    return html;
  }

  escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
  }

  render() {
    const container = document.getElementById(this.containerId);
    if (!container) return;

    container.innerHTML = `
      <div class="study-assistant">
        <div class="chat-layout">
          <div class="chat-main">
            <div class="messages-area">
              ${this.renderMessagesArea()}
            </div>

            <div class="composer-area">
              ${this.renderComposer()}
            </div>
          </div>

          <div class="chat-sidebar-wrapper">
            ${this.renderSidebar()}
          </div>

          <div class="chat-library-wrapper">
            ${this.renderFileLibrary()}
          </div>
        </div>
      </div>
    `;

    this.attachEventListeners();
    this.autoScrollToBottom();
  }

  attachEventListeners() {
    // Message form
    document.querySelector('[data-action="send-message"]')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const input = document.querySelector('[data-action="message-input"]');
      const text = input.value.trim();
      if (text) {
        await this.sendMessage(text);
        input.value = '';
        input.style.height = 'auto';
      }
    });

    // Auto-resize textarea
    document.querySelector('[data-action="message-input"]')?.addEventListener('input', (e) => {
      e.target.style.height = 'auto';
      e.target.style.height = Math.min(e.target.scrollHeight, 120) + 'px';
    });

    // Shift+Enter for new line
    document.querySelector('[data-action="message-input"]')?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        document.querySelector('[data-action="send-message"]').requestSubmit();
      }
    });

    // File input
    document.querySelector('[data-action="file-input"]')?.addEventListener('change', (e) => {
      this.selectedFiles.push(...e.target.files);
      this.render();
    });

    // Remove file
    document.querySelectorAll('[data-action="remove-file"]').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.preventDefault();
        const index = parseInt(btn.dataset.index);
        this.selectedFiles.splice(index, 1);
        this.render();
      });
    });

    // Suggested prompts
    document.querySelectorAll('[data-action="use-prompt"]').forEach(btn => {
      btn.addEventListener('click', async (e) => {
        const prompt = btn.dataset.prompt;
        await this.sendMessage(prompt);
      });
    });

    // Conversation actions
    document.querySelector('[data-action="new-chat"]')?.addEventListener('click', () => {
      this.createNewConversation();
    });

    document.querySelectorAll('[data-action="load-conversation"]').forEach(btn => {
      btn.addEventListener('click', (e) => {
        const conversationId = parseInt(btn.dataset.conversationId);
        this.loadConversation(conversationId);
      });
    });

    document.querySelectorAll('[data-action="rename-conversation"]').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        const conversationId = parseInt(btn.dataset.conversationId);
        const conv = this.conversations.find(c => c.id === conversationId);
        const newTitle = prompt('Rename conversation:', conv.title);
        if (newTitle) {
          this.renameConversation(conversationId, newTitle);
        }
      });
    });

    document.querySelectorAll('[data-action="delete-conversation"]').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        const conversationId = parseInt(btn.dataset.conversationId);
        this.deleteConversation(conversationId);
      });
    });

    // File actions
    document.querySelectorAll('[data-action="delete-file"]').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.preventDefault();
        const fileId = parseInt(btn.dataset.fileId);
        this.deleteFile(fileId);
      });
    });

    // Source mode selection
    document.querySelectorAll('[data-source-mode-btn]').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('[data-source-mode-btn]').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        document.querySelector('[data-source-mode]').dataset.sourceMode = btn.dataset.sourceMode;
      });
    });
  }

  autoScrollToBottom() {
    const messagesArea = document.querySelector('.messages-area');
    if (messagesArea) {
      setTimeout(() => {
        messagesArea.scrollTop = messagesArea.scrollHeight;
      }, 0);
    }
  }
}
