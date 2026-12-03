import { integrations, configuredUrl } from './config/integrations.js';
import { assistantService, authService, evaluationService, hobbyService, systemService, ApiError, quizService, summaryService, studyPlanService, profileService, libraryService, pdfSheetService, persistenceService } from './services/api.js';
import { HobbyRecommenderComponent } from './components/HobbyRecommender.js';
import { AnswerEvaluatorComponent } from './components/AnswerEvaluator.js';
import { TeacherReviewComponent } from './components/TeacherReview.js';
import { ModelInspectorComponent } from './components/ModelInspector.js';
import { MonitoringDashboardComponent } from './components/MonitoringDashboard.js';
import { StudyAssistantComponent } from './components/StudyAssistant.js';

const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]));
const state = { page: 'home', theme: localStorage.getItem('studysphere-theme') || 'light', collapsed: false, messages: [], selectedFile: null, quiz: null, plan: [], currentConversationId: null, conversations: [], recentFiles: [] };
const nav = [
  { group: 'Student workspace', items: [
    ['home', 'Home', '⌂'], ['assistant', 'Study Assistant', '✦'], ['quizzes', 'Quizzes', '✓'], ['summaries', 'Summaries', '▤'], ['plan', 'Study Plan', '◷'], ['evaluate', 'Evaluate Answer', '✎'], ['hobby', 'Hobby Learning', '♧'], ['models', 'Model Inspector', '◈'], ['monitoring', 'Monitoring', '▥'], ['profile', 'My Learning Profile', '◎'], ['library', 'My Study Library', '□'],
  ] },
];

function setTheme(theme) { state.theme = theme; localStorage.setItem('studysphere-theme', theme); document.documentElement.dataset.theme = theme; render(); }
function configuredAction(url, label) { const safe = configuredUrl(url); return safe ? `<a class="button secondary" href="${escapeHtml(safe)}" target="_blank" rel="noreferrer">${label} ↗</a>` : `<button class="button secondary" disabled title="Not configured">${label} · Not configured</button>`; }
function layout(content) {
  document.documentElement.dataset.theme = state.theme;
  document.getElementById('app').innerHTML = `<div class="shell ${state.collapsed ? 'sidebar-collapsed' : ''}">
    <aside class="sidebar"><div class="brand"><div class="brand-mark">S</div><div class="brand-copy"><strong>StudySphere</strong><span>Learn with clarity</span></div><button class="icon-button collapse" aria-label="Collapse sidebar">${state.collapsed ? '›' : '‹'}</button></div>
      <nav>${nav.map(section => `<div class="nav-section"><p class="nav-label">${section.group}</p>${section.items.map(([id, label, icon]) => `<button class="nav-item ${state.page === id ? 'active' : ''}" data-page="${id}"><span class="nav-icon">${icon}</span><span>${label}</span></button>`).join('')}</div>`).join('')}</nav>
      <div class="sidebar-footer"><div class="profile-chip"><span class="avatar">BS</span><span class="profile-copy"><strong>Student workspace</strong><small>Personal learning</small></span></div></div>
    </aside>
    <main class="main"><header class="topbar"><div><span class="eyebrow">${state.page === 'home' ? 'Your workspace' : nav.flatMap(s => s.items).find(item => item[0] === state.page)?.[1] || 'StudySphere'}</span><h1>${pageTitle(state.page)}</h1></div><div class="top-actions"><span class="api-status" id="api-status"><i></i> Checking system</span><button class="theme-toggle" id="theme-toggle" aria-label="Toggle theme">${state.theme === 'dark' ? '☼' : '☾'}</button></div></header><section class="page-content">${content}</section></main>
  </div>`;
  bindShell(); checkStatus();
}
function pageTitle(page) { return ({ home: 'Good evening, Bahul', assistant: 'Study Assistant', quizzes: 'Quiz workspace', summaries: 'Summaries', plan: 'Study Plan', evaluate: 'Evaluate Answer', hobby: 'Hobby Learning', models: 'Model Inspector', monitoring: 'Monitoring', profile: 'My Learning Profile', library: 'My Study Library', mlflow: 'MLflow', dvc: 'DVC & Data', artifacts: 'Artifacts', docker: 'Docker & Deployment', health: 'System Health' })[page] || 'StudySphere'; }
function bindShell() { document.querySelectorAll('[data-page]').forEach(button => button.addEventListener('click', () => { state.page = button.dataset.page; render(); })); document.querySelector('.collapse')?.addEventListener('click', () => { state.collapsed = !state.collapsed; render(); }); document.getElementById('theme-toggle')?.addEventListener('click', () => setTheme(state.theme === 'dark' ? 'light' : 'dark')); }
async function checkStatus() { const badge = document.getElementById('api-status'); if (!badge) return; try { await systemService.health(); badge.innerHTML = '<i class="online"></i> API connected'; } catch { badge.innerHTML = '<i></i> API unavailable'; } }
function card(title, body, extra = '') { return `<article class="card"><div class="card-head"><div><h2>${title}</h2>${extra}</div></div>${body}</article>`; }
function empty(title, text, action = '') { return `<div class="empty"><div class="empty-icon">✦</div><h3>${title}</h3><p>${text}</p>${action}</div>`; }
function homePage() { return `<div class="hero-grid"><div class="hero-copy"><span class="kicker">Your AI learning companion</span><h2>What would you like to study today?</h2><p>Ask questions, explore your materials, and turn uncertainty into a clear next step.</p><div class="prompt-grid">${['Explain a difficult topic', 'Generate a quiz', 'Summarise my notes', 'Create a study plan', 'Help me revise for an exam'].map(text => `<button class="prompt-card" data-prompt="${text}"><span>${text}</span><b>↗</b></button>`).join('')}</div></div><div class="focus-card"><span class="kicker">Today's focus</span><h3>Build a steady study rhythm</h3><p>Start with one question or choose a workspace from the sidebar.</p><div class="focus-line"><span>Study streak</span><strong>—</strong></div><div class="focus-line"><span>Next session</span><strong>Not planned</strong></div><button class="button primary" data-page="assistant">Open assistant <span>→</span></button></div></div>${chatMarkup()}`; }
function chatMarkup() {
  const messages = state.messages.length ? state.messages.map(message => `<div class="message ${message.role}"><div class="message-avatar">${message.role === 'assistant' ? 'S' : 'BS'}</div><div class="message-body"><span class="message-label">${message.role === 'assistant' ? 'StudySphere' : 'You'}</span><p>${escapeHtml(message.text).replace(/\n/g, '<br>')}</p>${message.sources?.length ? `<div class="citations"><span>Sources</span>${message.sources.map(s => `<a href="${escapeHtml(s.url)}" target="_blank" rel="noreferrer">${escapeHtml(s.title)} ↗</a>`).join('')}</div>` : ''}</div></div>`).join('') : `<div class="chat-welcome"><div class="welcome-orb">✦</div><h3>Start a focused study session</h3><p>I can explain concepts, work from your materials, or help you plan what to learn next.</p></div>`;
  const conversationTitle = state.currentConversationId && state.conversations.find(c => c.id === state.currentConversationId) ? state.conversations.find(c => c.id === state.currentConversationId).title : 'New conversation';
  return card('Study Assistant', `<div class="chat-toolbar"><div><span class="source-label">Answer from</span><div class="segmented"><button class="source active" data-source="materials">My materials</button><button class="source" data-source="web">Web research</button><button class="source" data-source="combined">Combined</button></div></div><div style="display:flex;gap:8px"><button class="text-button" id="new-chat">＋ New conversation</button><button class="text-button" id="chat-history" style="display:${state.conversations.length > 0 ? 'block' : 'none'}">📋 History</button></div></div><div style="display:${state.currentConversationId ? 'flex' : 'none'};gap:12px;align-items:center;padding:8px 12px;background:var(--surface-2);border-radius:9px;margin-bottom:12px;font-size:12px"><strong style="flex:1">${escapeHtml(conversationTitle)}</strong><button class="text-button" id="rename-conv" data-conversation="${state.currentConversationId}">Rename</button><button class="text-button" id="delete-conv" data-conversation="${state.currentConversationId}" style="color:var(--danger)">Delete</button></div><div class="chat-messages">${messages}</div><form class="chat-form" id="chat-form"><div class="attach-row"><label class="attach-button"><input type="file" id="chat-file" accept=".pdf,.ppt,.pptx,.doc,.docx,.txt" hidden>＋ Attach materials</label><span id="file-name">${state.selectedFile ? escapeHtml(state.selectedFile.name) : 'No file attached'}</span></div><div class="chat-input-row"><textarea id="chat-input" rows="2" placeholder="Ask anything about your studies…" required></textarea><button class="send-button" aria-label="Send message">↑</button></div><small>Enter to send · Shift + Enter for a new line</small></form>`, '<p class="card-subtitle">A calm place to think, practise, and make progress.</p>');
}

function assistantPage() { return `<div id="study-assistant-container" style="height:600px;display:flex;flex-direction:column"></div>`; }
function quizPage() { return `<div class="workspace-grid">${card('Build a quiz', `<form id="quiz-form" class="form-grid"><label>Subject<input id="quiz-subject" placeholder="Enter any subject..." required></label><label>Topic<input id="quiz-topic" placeholder="e.g. supervised learning" required></label><label>Difficulty<select id="quiz-difficulty"><option>Easy</option><option selected>Medium</option><option>Hard</option></select></label><label>Questions<select id="quiz-count"><option>5</option><option>10</option><option>15</option></select></label><fieldset><legend>Question types</legend><label class="check"><input type="checkbox" checked value="Multiple choice"> Multiple choice</label><label class="check"><input type="checkbox" value="True/False"> True / False</label><label class="check"><input type="checkbox" value="Short answer"> Short answer</label></fieldset><label>Source<select id="quiz-source"><option>Uploaded materials</option><option>Web research</option><option>Combined</option></select></label><div id="quiz-materials-section" style="display:none;border:1px solid var(--line);border-radius:9px;padding:12px;grid-column:1/-1;margin-top:6px"><label style="margin-bottom:12px"><strong>Study Materials</strong><small style="display:block;color:var(--muted);margin-top:4px">Select or upload files to generate questions from your materials</small></label><div class="upload-area"><label class="upload-zone" id="quiz-upload-zone"><input type="file" id="quiz-file-input" accept=".pdf,.ppt,.pptx,.doc,.docx,.txt" multiple hidden style="display:none"><span class="upload-icon">↑</span><strong>＋ Upload Files</strong><small>Drag and drop supported</small></label></div><div id="quiz-files-list" style="margin-top:12px"></div><div id="quiz-materials-select" style="margin-top:12px"><label style="display:flex;flex-direction:column;gap:6px"><small style="color:var(--muted)">Or select previously uploaded materials</small><select id="quiz-material-select" style="border:1px solid var(--line);background:var(--surface);color:var(--ink);border-radius:9px;padding:10px;font-size:13px;font-weight:400"><option value="">No materials</option></select></label></div></div><button class="button primary" type="submit">Generate quiz →</button></form><div id="quiz-status" class="inline-status">Generation uses the configured backend when available. No quiz is fabricated on failure.</div>` , '<p class="card-subtitle">Create practice that matches your current goal.</p>')}${card('Your quiz', `<div id="quiz-result">${empty('Nothing here yet', 'Configure a quiz to see generated questions, explanations, and your score.')}</div>`)}</div>`; }
function summaryPage() { return `<div class="workspace-grid">${card('Create a summary', `<form id="summary-form"><div class="form-grid"><label>Select document<select id="summary-material-select"><option value="">Loading materials…</option></select></label><label>Subject<input id="summary-subject" placeholder="e.g. Machine Learning"></label><label>Length<select id="summary-length"><option>Short</option><option selected>Medium</option><option>Long</option></select></label><label>Style<select id="summary-style"><option>Concise</option><option selected>Detailed</option><option>Conceptual</option><option>Exam-oriented</option><option>Bullet-point revision notes</option></select></label></div><button class="button primary" type="submit">Generate summary →</button></form><div id="summary-status" class="inline-status">Select a document to begin.</div>`)}${card('Your summary', `<div id="summary-result">${empty('Ready when you are', 'Upload a study document and the generated summary will appear here.')}</div>`)}</div>`; }
function planPage() { return `<div class="plan-layout">${card('Plan a study week', `<form id="plan-form" class="form-grid"><label>Subjects<textarea id="plan-subjects" rows="2" placeholder="Machine Learning, Statistics" required></textarea></label><label>Topics<textarea id="plan-topics" rows="2" placeholder="Classification, evaluation metrics" required></textarea></label><label>Exam date<input id="plan-date" type="date"></label><label>Available hours / week<input id="plan-hours" type="number" min="1" max="80" value="8"></label><label>Preferred session length<select id="plan-duration"><option>25 minutes</option><option selected>50 minutes</option><option>90 minutes</option></select></label><label>Preparation level<select id="plan-level"><option>Starting out</option><option selected>Building confidence</option><option>Revision</option></select></label><button class="button primary" type="submit">Generate plan →</button></form><div id="plan-status" class="inline-status">Plans are generated from your inputs when the backend contract is connected.</div>` , '<p class="card-subtitle">A realistic plan that adapts to your time and priorities.</p>')}${card('This week', `<div id="plan-result">${empty('No plan generated', 'Add your subjects and constraints to create a study plan.')}</div>`)}</div>`; }
function evaluatePage() { return `<div id="evaluate-component"></div><div style="margin-top:40px">${card('Evaluate Full Answer Sheet', `<form id="pdf-sheet-form" class="form-grid"><div style="grid-column:1/-1;padding:12px;background:var(--surface-2);border-radius:9px;border-left:3px solid var(--accent);font-size:12px;line-height:1.6;margin-bottom:12px"><div style="font-weight:700;color:var(--ink);margin-bottom:6px;">Upload a question paper and answer sheet for comprehensive evaluation</div><p style="margin:0;color:var(--muted)">StudySphere will extract questions and answers, match them, and estimate marks with detailed feedback for each question.</p></div><label style="grid-column:1/-1;font-weight:700;margin-top:12px;">Question Paper (PDF)</label><label class="upload-zone" id="qpaper-zone"><input id="qpaper-input" type="file" accept=".pdf" hidden style="display:none"><span class="upload-icon">↑</span><strong>Drag question paper here or click to browse</strong><small>PDF only · Max 50MB</small></label><div id="qpaper-display" style="grid-column:1/-1;display:none;padding:10px;background:var(--surface-2);border-radius:9px;font-size:12px"><div><strong id="qpaper-name"></strong><br><small style="color:var(--muted)"><span id="qpaper-size"></span> · <span id="qpaper-pages"></span></small></div><button type="button" class="text-button" id="qpaper-remove" style="color:var(--danger);margin-top:6px;">Remove</button></div><label style="grid-column:1/-1;font-weight:700;margin-top:18px;">Answer Sheet (PDF)</label><label class="upload-zone" id="asheet-zone"><input id="asheet-input" type="file" accept=".pdf" hidden style="display:none"><span class="upload-icon">↑</span><strong>Drag answer sheet here or click to browse</strong><small>PDF, scanned, or handwritten · Max 50MB</small></label><div id="asheet-display" style="grid-column:1/-1;display:none;padding:10px;background:var(--surface-2);border-radius:9px;font-size:12px"><div><strong id="asheet-name"></strong><br><small style="color:var(--muted)"><span id="asheet-size"></span> · <span id="asheet-pages"></span> · OCR: <span id="asheet-ocr">detecting</span></small></div><button type="button" class="text-button" id="asheet-remove" style="color:var(--danger);margin-top:6px;">Remove</button></div><button class="button primary" type="submit" id="pdf-evaluate-btn" style="grid-column:1/-1;margin-top:18px;">Evaluate Answer Sheet →</button></form><div id="pdf-status" class="inline-status" style="margin-top:12px;">Upload both documents to begin evaluation</div>`, '<p class="card-subtitle">Comprehensive analysis with question-wise scoring and improvement suggestions</p>')}</div>`; }
function profilePage() { return `<div class="profile-layout">${card('Learning preferences', `<div class="preference-list">${[['Explanation style','Conceptual with practical examples'],['Answer length','Medium'],['Examples','Worked examples'],['Format','Text-first'],['Step-by-step solutions','Usually'],['Preferred quiz types','Multiple choice, short answer'],['Difficulty','Medium']].map(([key, value]) => `<div class="preference"><div><strong>${key}</strong><small>Inferred · not yet confirmed</small></div><button class="text-button" data-edit-pref="${key}">${value} ✎</button></div>`).join('')}</div><button class="button secondary" id="confirm-memory">Confirm selected preferences</button>`)}${card('Memory controls', `<div class="memory-copy"><p>Your profile should be user-specific and persisted by the backend. This workspace does not pretend browser-only storage is durable memory.</p><div class="control-row"><span>Personalisation</span><button class="switch on" id="personalisation">On</button></div><button class="button secondary" id="clear-history">Clear learning history</button><button class="button danger" id="reset-profile">Reset learning profile</button></div>`)}${card('Learning progress', `<div class="progress-list"><div><span>Topics understood</span><strong>—</strong></div><div><span>Topics to revisit</span><strong>—</strong></div><div><span>Quiz performance</span><strong>—</strong></div><div><span>Recent activity</span><strong>Backend unavailable</strong></div></div>`)}</div>`; }
function componentPage(id, title, description) { return card(title, `<p class="card-subtitle">${description}</p><div id="${id}-component"></div>`); }
function hobbyPage() { return componentPage('hobby', 'Hobby Learning', 'Live Feature A model inference and validated hobby analogies.'); }
function modelsPage() { return componentPage('models', 'Model Inspector', 'Live champion model metadata and readiness.'); }
function monitoringPage() { return componentPage('monitoring', 'Monitoring', 'Live API telemetry and explicitly labelled replay data.'); }
function reviewPage() { return componentPage('review', 'Teacher Review', 'Approval is committed only for a genuine evaluation result.'); }
function mountComponents() {
  if (state.page === 'hobby') new HobbyRecommenderComponent('hobby-component').render();
  if (state.page === 'models') new ModelInspectorComponent('models-component').render();
  if (state.page === 'monitoring') { const dashboard = new MonitoringDashboardComponent('monitoring-component'); dashboard.render(); dashboard.fetchMonitoring(); }
  if (state.page === 'evaluate') new AnswerEvaluatorComponent('evaluate-component', { onSendToReview: data => { state.reviewData = data; state.page = 'review'; render(); } }).render();
  if (state.page === 'review') { const reviewer = new TeacherReviewComponent('review-component'); reviewer.setData(state.reviewData || {}); }
  if (state.page === 'assistant') {
    const assistantComponent = new StudyAssistantComponent('study-assistant-container', {
      assistantService,
      persistenceService,
      quizService,
      summaryService,
      studyPlanService,
    });
    assistantComponent.initialize();
  }
}
function libraryPage() { return `${card('Study Library', `<div class="library-toolbar"><input id="library-search" placeholder="Search your library…"><select><option>All types</option><option>Documents</option><option>Summaries</option><option>Quizzes</option><option>Research</option></select><button class="button primary" id="library-upload">＋ Upload</button></div><div id="library-items"><div class="loading">Loading your materials…</div></div>`, '<p class="card-subtitle">One home for the material that matters to you.</p>')}`; }

// PDF Sheet Evaluation State
const pdfSheetState = { qpaperFile: null, asheetFile: null, evaluation: null, loading: false };

function setupUploadZone(zoneId, inputId, fileKey, stateKey) {
  const zone = document.getElementById(zoneId);
  const input = document.getElementById(inputId);
  if (!zone || !input) return;

  ['dragover', 'dragenter'].forEach(evt => zone.addEventListener(evt, (e) => {
    e.preventDefault();
    zone.style.borderColor = 'var(--accent)';
    zone.style.background = 'var(--accent-soft)';
  }));

  ['dragleave', 'drop'].forEach(evt => zone.addEventListener(evt, (e) => {
    e.preventDefault();
    zone.style.borderColor = '';
    zone.style.background = '';
  }));

  zone.addEventListener('drop', (e) => {
    const files = e.dataTransfer.files;
    if (files.length > 0) {
      input.files = files;
      handlePDFFileSelection(inputId, stateKey);
    }
  });

  zone.addEventListener('click', () => input.click());
  input.addEventListener('change', () => handlePDFFileSelection(inputId, stateKey));
}

function handlePDFFileSelection(inputId, stateKey) {
  const input = document.getElementById(inputId);
  const file = input.files?.[0];
  if (!file) return;

  if (!file.name.toLowerCase().endsWith('.pdf')) {
    notice('evaluate', 'Only PDF files are supported.');
    return;
  }

  if (file.size > 50 * 1024 * 1024) {
    notice('evaluate', 'File exceeds 50MB limit.');
    return;
  }

  pdfSheetState[stateKey] = file;
  updatePDFFileDisplay(inputId, stateKey);
}

function updatePDFFileDisplay(inputId, stateKey) {
  const file = pdfSheetState[stateKey];
  const displayId = inputId === 'qpaper-input' ? 'qpaper-display' : 'asheet-display';
  const nameId = inputId === 'qpaper-input' ? 'qpaper-name' : 'asheet-name';
  const sizeId = inputId === 'qpaper-input' ? 'qpaper-size' : 'asheet-size';
  const pagesId = inputId === 'qpaper-input' ? 'qpaper-pages' : 'asheet-pages';

  const display = document.getElementById(displayId);
  if (!display) return;

  if (file) {
    document.getElementById(nameId).textContent = file.name;
    document.getElementById(sizeId).textContent = `${(file.size / 1024 / 1024).toFixed(1)}MB`;
    document.getElementById(pagesId).textContent = 'Processing...';
    display.style.display = 'block';

    // For now, we'll update pages count after upload
    if (inputId === 'asheet-input') {
      document.getElementById('asheet-ocr').textContent = 'detecting...';
    }
  } else {
    display.style.display = 'none';
  }

  updatePDFEvaluateButton();
}

function updatePDFEvaluateButton() {
  const btn = document.getElementById('pdf-evaluate-btn');
  const status = document.getElementById('pdf-status');
  if (!btn || !status) return;

  if (pdfSheetState.qpaperFile && pdfSheetState.asheetFile) {
    btn.disabled = false;
    status.textContent = 'Ready to evaluate. Click the button to begin.';
    status.className = 'inline-status';
  } else {
    btn.disabled = true;
    status.textContent = pdfSheetState.qpaperFile ? 'Upload answer sheet to continue' : pdfSheetState.asheetFile ? 'Upload question paper to continue' : 'Upload both documents to begin evaluation';
    status.className = 'inline-status';
  }
}

async function handlePDFSheetEvaluation(e) {
  e.preventDefault();
  const status = document.getElementById('pdf-status');
  if (!status) return;

  if (!pdfSheetState.qpaperFile || !pdfSheetState.asheetFile) {
    status.textContent = 'Both question paper and answer sheet are required.';
    status.className = 'inline-status warning';
    return;
  }

  pdfSheetState.loading = true;
  status.textContent = 'Uploading question paper...';
  status.className = 'inline-status';

  try {
    // Upload question paper
    const qpRes = await pdfSheetService.uploadQuestionPaper(pdfSheetState.qpaperFile, (progress) => {
      status.textContent = `Uploading question paper... ${(progress * 100).toFixed(0)}%`;
    });

    document.getElementById('qpaper-pages').textContent = `${qpRes.page_count} pages`;

    status.textContent = 'Uploading answer sheet...';
    const asRes = await pdfSheetService.uploadAnswerSheet(pdfSheetState.asheetFile, (progress) => {
      status.textContent = `Uploading answer sheet... ${(progress * 100).toFixed(0)}%`;
    });

    document.getElementById('asheet-pages').textContent = `${asRes.page_count} pages`;
    document.getElementById('asheet-ocr').textContent = asRes.ocr_used ? `Yes (${(asRes.extraction_confidence * 100).toFixed(0)}%)` : 'No';

    status.textContent = 'Evaluating answers...';

    // Perform evaluation
    const evalRes = await pdfSheetService.evaluate({
      question_paper_path: qpRes.file_path,
      answer_sheet_path: asRes.file_path,
      questions_text: null,
      answers_text: null
    });

    pdfSheetState.evaluation = evalRes;
    renderPDFEvaluationResults(evalRes);
    status.textContent = 'Evaluation complete.';

  } catch (error) {
    status.textContent = error instanceof ApiError ? error.message : 'Evaluation failed.';
    status.className = 'inline-status warning';
  } finally {
    pdfSheetState.loading = false;
  }
}

function renderPDFEvaluationResults(evalData) {
  const resultsContainer = document.createElement('div');
  resultsContainer.style.marginTop = '24px';
  resultsContainer.style.gridColumn = '1/-1';

  // Overall metrics
  const metricsHtml = `
    <div class="card">
      <div class="card-head">
        <div>
          <h2>Evaluation Results</h2>
          <p class="card-subtitle">Overall performance and question-wise breakdown</p>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:24px">
        <div style="padding:12px;background:var(--surface-2);border-radius:9px;text-align:center">
          <div style="font-size:28px;font-weight:700;color:var(--accent)">${evalData.total_marks}/${evalData.max_marks}</div>
          <small style="color:var(--muted)">Marks obtained</small>
        </div>
        <div style="padding:12px;background:var(--surface-2);border-radius:9px;text-align:center">
          <div style="font-size:28px;font-weight:700;color:var(--accent)">${evalData.percentage}%</div>
          <small style="color:var(--muted)">Percentage</small>
        </div>
        <div style="padding:12px;background:var(--surface-2);border-radius:9px;text-align:center">
          <div style="font-size:28px;font-weight:700;color:var(--accent)">${evalData.questions_evaluated}</div>
          <small style="color:var(--muted)">Questions evaluated</small>
        </div>
        <div style="padding:12px;background:var(--surface-2);border-radius:9px;text-align:center">
          <div style="font-size:28px;font-weight:700;color:${evalData.manual_review_count > 0 ? 'var(--warning)' : 'var(--success)'}">${evalData.manual_review_count}</div>
          <small style="color:var(--muted)">Flagged for review</small>
        </div>
      </div>

      <div style="margin-bottom:24px">
        <h3 style="font-size:14px;font-weight:700;margin-bottom:12px">Question-wise Results</h3>
        <div id="pdf-results-list" style="display:flex;flex-direction:column;gap:12px"></div>
      </div>

      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button class="button secondary" id="pdf-expand-all">Expand all</button>
        <button class="button secondary" id="pdf-collapse-all">Collapse all</button>
        <button class="button primary" id="pdf-download-report">Download report</button>
        <button class="button secondary" id="pdf-clear-files">Clear files</button>
      </div>
    </div>
  `;

  resultsContainer.innerHTML = metricsHtml;

  // Render question results
  const resultsList = resultsContainer.querySelector('#pdf-results-list');
  evalData.results.forEach((result, idx) => {
    const card = document.createElement('div');
    card.style.border = '1px solid var(--line)';
    card.style.borderRadius = '9px';
    card.style.overflow = 'hidden';
    card.style.background = 'var(--surface)';

    const header = document.createElement('button');
    header.type = 'button';
    header.style.width = '100%';
    header.style.padding = '12px';
    header.style.border = 'none';
    header.style.background = 'transparent';
    header.style.cursor = 'pointer';
    header.style.display = 'flex';
    header.style.justifyContent = 'space-between';
    header.style.alignItems = 'center';
    header.style.textAlign = 'left';
    header.style.color = 'var(--ink)';

    const headerContent = document.createElement('div');
    headerContent.style.display = 'flex';
    headerContent.style.justifyContent = 'space-between';
    headerContent.style.alignItems = 'center';
    headerContent.style.width = '100%';
    headerContent.style.gap = '12px';

    const qNum = document.createElement('strong');
    qNum.textContent = result.question_number;
    qNum.style.minWidth = '40px';

    const qText = document.createElement('div');
    qText.textContent = result.question.substring(0, 60) + (result.question.length > 60 ? '...' : '');
    qText.style.flex = '1';
    qText.style.fontSize = '13px';
    qText.style.color = 'var(--muted)';

    const marks = document.createElement('div');
    marks.style.display = 'flex';
    marks.style.alignItems = 'center';
    marks.style.gap = '8px';
    marks.style.minWidth = '100px';
    marks.style.justifyContent = 'flex-end';

    const markValue = document.createElement('strong');
    markValue.textContent = `${result.estimated_marks}/${result.max_marks}`;
    markValue.style.color = result.estimated_marks === result.max_marks ? 'var(--success)' : 'var(--accent)';
    marks.appendChild(markValue);

    const reviewFlag = document.createElement('span');
    if (result.requires_review) {
      reviewFlag.textContent = '⚠';
      reviewFlag.style.color = 'var(--warning)';
      reviewFlag.title = 'Flagged for manual review';
    }
    marks.appendChild(reviewFlag);

    const toggle = document.createElement('span');
    toggle.textContent = '▼';
    toggle.style.color = 'var(--muted)';
    toggle.style.fontSize = '12px';
    toggle.style.minWidth = '16px';

    headerContent.appendChild(qNum);
    headerContent.appendChild(qText);
    headerContent.appendChild(marks);
    headerContent.appendChild(toggle);
    header.appendChild(headerContent);

    const content = document.createElement('div');
    content.style.display = 'none';
    content.style.padding = '12px';
    content.style.borderTop = '1px solid var(--line)';
    content.style.background = 'var(--surface-2)';

    const contentHtml = `
      <div style="margin-bottom:12px">
        <strong style="font-size:12px;color:var(--muted);display:block;margin-bottom:4px">Full Question</strong>
        <p style="font-size:13px;line-height:1.5;margin:0">${escapeHtml(result.question)}</p>
      </div>
      <div style="margin-bottom:12px">
        <strong style="font-size:12px;color:var(--muted);display:block;margin-bottom:4px">Extracted Answer</strong>
        <p style="font-size:13px;line-height:1.5;margin:0">${escapeHtml(result.answer_extracted) || '<em style="color:var(--muted)">No answer provided</em>'}</p>
      </div>
      <div style="margin-bottom:12px">
        <strong style="font-size:12px;color:var(--muted);display:block;margin-bottom:6px">Evaluation</strong>
        <p style="font-size:13px;line-height:1.5;margin:0;margin-bottom:8px">${escapeHtml(result.feedback)}</p>
        ${result.matched_concepts?.length ? `<div style="margin-bottom:6px"><small style="color:var(--success)">✓ Concepts found: ${result.matched_concepts.map(c => escapeHtml(c)).join(', ')}</small></div>` : ''}
        ${result.missing_concepts?.length ? `<div><small style="color:var(--danger)">− Missing: ${result.missing_concepts.map(c => escapeHtml(c)).join(', ')}</small></div>` : ''}
      </div>
      ${result.requires_review ? `<div style="padding:8px;background:var(--surface);border-left:3px solid var(--warning);border-radius:4px"><small style="color:var(--warning)"><strong>⚠ Manual Review Needed</strong><br>This answer should be reviewed by an instructor.</small></div>` : ''}
    `;
    content.innerHTML = contentHtml;

    header.addEventListener('click', () => {
      const isOpen = content.style.display !== 'none';
      content.style.display = isOpen ? 'none' : 'block';
      toggle.textContent = isOpen ? '▶' : '▼';
    });

    card.appendChild(header);
    card.appendChild(content);
    resultsList.appendChild(card);
  });

  // Attach to form or below it
  const form = document.getElementById('pdf-sheet-form');
  if (form && form.parentElement) {
    form.parentElement.appendChild(resultsContainer);
  }

  // Bind action buttons
  document.getElementById('pdf-expand-all')?.addEventListener('click', () => {
    resultsList.querySelectorAll('div[style*="display: none"]').forEach(content => {
      content.style.display = 'block';
      content.previousElementSibling.querySelector('span:last-child').textContent = '▼';
    });
  });

  document.getElementById('pdf-collapse-all')?.addEventListener('click', () => {
    resultsList.querySelectorAll('div').forEach(content => {
      if (content.style.borderTop) {
        content.style.display = 'none';
        content.previousElementSibling.querySelector('span:last-child').textContent = '▶';
      }
    });
  });

  document.getElementById('pdf-download-report')?.addEventListener('click', async () => {
    try {
      const report = await pdfSheetService.generateReport(pdfSheetState.evaluation.evaluation_id);
      const link = document.createElement('a');
      link.href = report.report_path;
      link.download = report.filename;
      link.click();
      notice('evaluate', 'Report downloaded.');
    } catch (error) {
      notice('evaluate', error instanceof ApiError ? error.message : 'Report generation failed.');
    }
  });

  document.getElementById('pdf-clear-files')?.addEventListener('click', () => {
    pdfSheetState.qpaperFile = null;
    pdfSheetState.asheetFile = null;
    pdfSheetState.evaluation = null;
    document.getElementById('qpaper-input').value = '';
    document.getElementById('asheet-input').value = '';
    updatePDFFileDisplay('qpaper-input', 'qpaperFile');
    updatePDFFileDisplay('asheet-input', 'asheetFile');
    if (resultsContainer.parentElement) resultsContainer.parentElement.removeChild(resultsContainer);
    updatePDFEvaluateButton();
    notice('evaluate', 'Files cleared.');
  });
}

function mlopsPage(page) { const data = { mlflow: ['MLflow', 'Track experiments, compare runs, and inspect registered models.', 'MLflow tracking is not exposed as a FastAPI route in this repository. Live information is not fabricated.', configuredAction(integrations.mlflow.dashboardUrl, 'Open MLflow')], dvc: ['DVC & Data', 'Understand dataset versions and reproducibility without exposing raw data.', 'The repository includes dvc.yaml, dvc.lock, and data/hobby_learning.dvc. Use the links below for the configured repository or documentation.', `${configuredAction(integrations.dvc.repositoryUrl, 'Open repository')} ${configuredAction(integrations.dvc.documentationUrl, 'DVC documentation')}`], artifacts: ['Artifacts', 'Model artifacts, evaluation reports, OCR outputs, and metadata.', 'Artifact storage is repository-managed today. A dedicated artifact API is not present, so view/download actions remain disabled until a contract exists.', configuredAction(integrations.artifacts.storageDashboardUrl, 'Open storage')], docker: ['Docker & Deployment', 'Keep deployment details clear without exposing environment secrets.', 'Dockerfile and render.yaml are present. Deployment URLs and logs are configuration-dependent.', `${configuredAction(integrations.docker.documentationUrl, 'Docker documentation')} ${configuredAction(integrations.deployment.backendUrl, 'Backend deployment')} ${configuredAction(integrations.deployment.frontendUrl, 'Frontend deployment')}`], health: ['System Health', 'Actual API liveness, readiness, and model readiness from the existing backend.', 'Use refresh to query /health, /ready, and existing monitoring routes. Monitoring may require X-Monitoring-Key.', `<button class="button primary" id="refresh-health">Refresh health</button>`] }; const [title, subtitle, desc, action] = data[page]; return `${card(title, `<div class="integration-hero"><span class="integration-symbol">${page === 'health' ? '♥' : '◈'}</span><div><h3>${subtitle}</h3><p>${desc}</p></div></div><div id="integration-result" class="integration-result"><div class="not-configured">${page === 'health' ? 'Click refresh to query the backend.' : 'External integrations are intentionally shown as not configured until a public URL is supplied.'}</div></div><div class="button-row">${action}</div>`)}`; }

function render() { const page = state.page; let content = page === 'home' ? homePage() : page === 'assistant' ? assistantPage() : ({ quizzes: quizPage, summaries: summaryPage, plan: planPage, evaluate: evaluatePage, hobby: hobbyPage, models: modelsPage, monitoring: monitoringPage, review: reviewPage, profile: profilePage, library: libraryPage }[page]?.() || mlopsPage(page)); layout(content); bindPage(); mountComponents(); }
function bindPage() { document.querySelectorAll('[data-prompt]').forEach(button => button.addEventListener('click', () => { state.page = 'assistant'; state.pendingPrompt = button.dataset.prompt; render(); setTimeout(() => { const input = document.getElementById('chat-input'); if (input) { input.value = `${button.dataset.prompt}: `; input.focus(); } }, 0); })); document.getElementById('chat-form')?.addEventListener('submit', sendChat); document.getElementById('chat-input')?.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); document.getElementById('chat-form').requestSubmit(); } }); document.getElementById('new-chat')?.addEventListener('click', createNewConversation); document.getElementById('chat-history')?.addEventListener('click', showConversationHistory); document.getElementById('rename-conv')?.addEventListener('click', async (e) => { const title = prompt('New conversation title:', ''); if (title) { try { await persistenceService.renameConversation(state.currentConversationId, title); const conv = state.conversations.find(c => c.id === state.currentConversationId); if (conv) conv.title = title; render(); } catch (error) { notice('assistant', 'Failed to rename conversation'); } } }); document.getElementById('delete-conv')?.addEventListener('click', async (e) => { if (confirm('Delete this conversation?')) { try { await persistenceService.deleteConversation(state.currentConversationId); state.conversations = state.conversations.filter(c => c.id !== state.currentConversationId); state.currentConversationId = null; state.messages = []; render(); } catch (error) { notice('assistant', 'Failed to delete conversation'); } } }); document.getElementById('chat-file')?.addEventListener('change', e => { state.selectedFile = e.target.files[0] || null; render(); }); document.querySelectorAll('.source').forEach(button => button.addEventListener('click', () => { document.querySelectorAll('.source').forEach(item => item.classList.remove('active')); button.classList.add('active'); })); document.getElementById('quiz-form')?.addEventListener('submit', generateQuiz); document.getElementById('quiz-source')?.addEventListener('change', (e) => { const section = document.getElementById('quiz-materials-section'); if (section) section.style.display = e.target.value === 'Uploaded materials' ? 'block' : 'none'; }); const quizUploadZone = document.getElementById('quiz-upload-zone'); if (quizUploadZone) { ['dragover', 'dragenter'].forEach(evt => quizUploadZone.addEventListener(evt, (e) => { e.preventDefault(); quizUploadZone.style.borderColor = 'var(--accent)'; quizUploadZone.style.background = 'var(--accent-soft)'; })); ['dragleave', 'drop'].forEach(evt => quizUploadZone.addEventListener(evt, (e) => { e.preventDefault(); quizUploadZone.style.borderColor = ''; quizUploadZone.style.background = ''; })); quizUploadZone.addEventListener('drop', (e) => { const files = e.dataTransfer.files; if (files.length) handleQuizFileSelection(files); }); quizUploadZone.addEventListener('click', () => document.getElementById('quiz-file-input')?.click()); } document.getElementById('quiz-file-input')?.addEventListener('change', (e) => { if (e.target.files.length) handleQuizFileSelection(e.target.files); }); if (state.page === 'quizzes') { loadQuizMaterials(); const section = document.getElementById('quiz-materials-section'); if (section && document.getElementById('quiz-source')?.value === 'Uploaded materials') section.style.display = 'block'; } document.getElementById('summary-form')?.addEventListener('submit', generateSummary); document.getElementById('plan-form')?.addEventListener('submit', generatePlan); document.getElementById('refresh-health')?.addEventListener('click', refreshHealth); document.getElementById('confirm-memory')?.addEventListener('click', async () => { try { await profileService.feedback({ preference: 'confirmed_preferences', value: 'student confirmed visible preferences', explicit: true }); notice('profile', 'Preferences confirmed and saved.'); } catch (error) { notice('profile', error.message); } }); document.getElementById('clear-history')?.addEventListener('click', async () => { try { await profileService.clearMemory(); notice('profile', 'Learned memory cleared.'); } catch (error) { notice('profile', error.message); } }); document.getElementById('reset-profile')?.addEventListener('click', async () => { try { await profileService.clearMemory(); notice('profile', 'Learning profile memory reset.'); } catch (error) { notice('profile', error.message); } }); document.getElementById('personalisation')?.addEventListener('click', e => { e.target.classList.toggle('on'); e.target.textContent = e.target.classList.contains('on') ? 'On' : 'Off'; }); document.querySelectorAll('[data-edit-pref]').forEach(button => button.addEventListener('click', () => { const value = prompt(`Update ${button.dataset.editPref}`, button.textContent.replace(' ✎', '')); if (value) button.textContent = `${value} ✎`; })); document.getElementById('library-upload')?.addEventListener('click', () => { const picker = document.createElement('input'); picker.type = 'file'; picker.accept = '.pdf,.docx,.pptx,.txt'; picker.onchange = async () => { try { await libraryService.upload(picker.files[0]); notice('library', 'Material uploaded and queued for processing.'); loadLibrary(); } catch (error) { notice('library', error.message); } }; picker.click(); }); if (state.page === 'evaluate') { setupUploadZone('qpaper-zone', 'qpaper-input', 'file', 'qpaperFile'); setupUploadZone('asheet-zone', 'asheet-input', 'file', 'asheetFile'); document.getElementById('pdf-sheet-form')?.addEventListener('submit', handlePDFSheetEvaluation); document.getElementById('qpaper-remove')?.addEventListener('click', (e) => { e.preventDefault(); pdfSheetState.qpaperFile = null; document.getElementById('qpaper-input').value = ''; updatePDFFileDisplay('qpaper-input', 'qpaperFile'); updatePDFEvaluateButton(); }); document.getElementById('asheet-remove')?.addEventListener('click', (e) => { e.preventDefault(); pdfSheetState.asheetFile = null; document.getElementById('asheet-input').value = ''; updatePDFFileDisplay('asheet-input', 'asheetFile'); updatePDFEvaluateButton(); }); } if (state.page === 'library') loadLibrary(); if (state.page === 'summaries') loadMaterialsForSummary(); if (state.page === 'assistant') initializeConversations(); }
async function loadLibrary() { const target = document.getElementById('library-items'); if (!target) return; try { const response = await libraryService.list(); target.innerHTML = response.materials?.length ? response.materials.map(item => `<div class="preference"><div><strong>${escapeHtml(item.filename)}</strong><small>${escapeHtml(item.file_type)} · ${escapeHtml(item.created_at)}</small></div><span class="tag ${item.processing_status === 'Ready' ? 'success' : ''}">${escapeHtml(item.processing_status)}</span></div>`).join('') : empty('Your library is empty', 'Upload your first study material.'); } catch (error) { target.innerHTML = `<div class="not-configured warning">${escapeHtml(error.message)}</div>`; } }
async function loadQuizMaterials() { const select = document.getElementById('quiz-material-select'); if (!select) return; try { const response = await libraryService.list(); const materials = response.materials || []; select.innerHTML = `<option value="">Select a document…</option>${materials.map(m => `<option value="${m.id}">${escapeHtml(m.filename)}</option>`).join('')}`; } catch (error) { select.innerHTML = `<option value="">Error loading materials</option>`; } }
async function loadMaterialsForSummary() { const select = document.getElementById('summary-material-select'); if (!select) return; try { const response = await libraryService.list(); const materials = response.materials || []; select.innerHTML = `<option value="">Select a document…</option>${materials.map(m => `<option value="${m.id}">${escapeHtml(m.filename)}</option>`).join('')}`; if (materials.length === 0) { select.innerHTML = `<option value="">No documents uploaded yet. Add materials to your library first.</option>`; } } catch (error) { select.innerHTML = `<option value="">Error loading materials</option>`; } }
function notice(page, text) { const el = document.querySelector(`#${page === 'profile' ? 'personalisation' : 'library-items'}`)?.closest('.card') || document.getElementById('app'); const note = document.createElement('div'); note.className = 'toast'; note.textContent = text; el.appendChild(note); setTimeout(() => note.remove(), 4000); }
async function initializeConversations() {
  try {
    const response = await persistenceService.recentConversations();
    state.conversations = response.conversations || [];
  } catch (error) {
    console.error('Failed to load conversations:', error);
  }
}

async function createNewConversation() {
  try {
    const response = await persistenceService.newConversation();
    state.currentConversationId = response.id;
    state.messages = [];
    state.conversations.unshift({ id: response.id, title: response.title, updated_at: new Date().toISOString() });
    render();
  } catch (error) {
    notice('assistant', 'Failed to create conversation');
  }
}

async function loadConversation(conversationId) {
  try {
    const response = await persistenceService.getConversation(conversationId);
    state.currentConversationId = conversationId;
    state.messages = response.messages.map(m => ({ role: m.role, text: m.content, sources: m.sources }));
    render();
  } catch (error) {
    notice('assistant', 'Failed to load conversation');
  }
}

async function sendChatPersistent(e) {
  e.preventDefault();
  const input = document.getElementById('chat-input');
  const text = input.value.trim();
  if (!text) return;

  const sourceMode = document.querySelector('.source.active')?.dataset.source || 'materials';

  // Ensure we have a conversation
  if (!state.currentConversationId) {
    await createNewConversation();
  }

  // Add user message to UI
  state.messages.push({ role: 'user', text });
  input.value = '';
  render();

  try {
    // Save user message to backend
    await persistenceService.addMessage(state.currentConversationId, 'user', text, []);

    // Handle file upload if present
    let materialIds = [];
    if (state.selectedFile) {
      const uploaded = await persistenceService.uploadFile(state.selectedFile);
      if (uploaded?.id) materialIds = [uploaded.id];
      state.selectedFile = null;
    }

    // Get AI response
    const response = await assistantService.chat({
      message: text,
      source_mode: sourceMode,
      material_ids: materialIds,
    });

    const assistantText = response.message?.content || 'The assistant returned no text.';
    const sources = response.message?.sources || [];

    // Add assistant message to UI
    state.messages.push({ role: 'assistant', text: assistantText, sources });

    // Save assistant message to backend
    await persistenceService.addMessage(state.currentConversationId, 'assistant', assistantText, sources);

    render();
  } catch (error) {
    const errorText = error instanceof ApiError ? error.message : 'The assistant request failed.';
    state.messages.push({ role: 'assistant', text: errorText });
    await persistenceService.addMessage(state.currentConversationId, 'assistant', errorText, []);
    render();
  }
}

async function showConversationHistory() {
  try {
    const response = await persistenceService.listConversations();
    const convs = response.conversations || [];

    if (convs.length === 0) {
      notice('assistant', 'No conversations yet');
      return;
    }

    const historyHTML = `<div style="position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:24px;max-width:500px;max-height:70vh;overflow-y:auto;z-index:1000"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px"><h3>Conversation History</h3><button class="text-button" onclick="document.querySelector('[data-modal=history]').remove()">✕</button></div><div style="display:flex;flex-direction:column;gap:8px">${convs.map(c => `<button class="button secondary" style="text-align:left;padding:12px" onclick="loadConversation(${c.id}); document.querySelector('[data-modal=history]').remove(); render()"><strong>${escapeHtml(c.title)}</strong><br><small style="color:var(--muted)">${new Date(c.updated_at).toLocaleDateString()}</small></button>`).join('')}</div></div>`;

    const modal = document.createElement('div');
    modal.setAttribute('data-modal', 'history');
    modal.innerHTML = historyHTML;
    document.getElementById('app').appendChild(modal);
  } catch (error) {
    notice('assistant', 'Failed to load history');
  }
}

async function sendChat(e) {
  await sendChatPersistent(e);
}

function handleQuizFileSelection(files) { if (!state.quizFiles) state.quizFiles = []; const list = document.getElementById('quiz-files-list'); const allowedExts = new Set(['pdf', 'ppt', 'pptx', 'doc', 'docx', 'txt']); const maxSizeMb = 50; for (const file of files) { const ext = file.name.split('.').pop()?.toLowerCase(); if (!allowedExts.has(ext)) { notice('quizzes', `${file.name}: Unsupported file type. Allowed: ${Array.from(allowedExts).join(', ')}`); continue; } if (file.size > maxSizeMb * 1024 * 1024) { notice('quizzes', `${file.name}: File exceeds ${maxSizeMb}MB limit.`); continue; } const existing = state.quizFiles.find(f => f.name === file.name); if (!existing) { state.quizFiles.push({ file, id: null, status: 'pending' }); } } renderQuizFilesList(); } function renderQuizFilesList() { const list = document.getElementById('quiz-files-list'); if (!state.quizFiles || state.quizFiles.length === 0) { list.innerHTML = '<p style="color:var(--muted);font-size:12px">No files selected</p>'; return; } list.innerHTML = `<div style="display:flex;flex-direction:column;gap:8px">${state.quizFiles.map((item, idx) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:10px;background:var(--surface-2);border-radius:8px;font-size:12px"><div><strong>${escapeHtml(item.file.name)}</strong><br><small style="color:var(--muted)">${(item.file.size / 1024 / 1024).toFixed(1)}MB · ${item.status === 'uploaded' ? '✓ Ready' : item.status === 'uploading' ? '⟳ Uploading…' : 'Pending'}</small></div><button type="button" class="text-button" data-quiz-remove="${idx}" style="color:var(--danger)">✕ Remove</button></div>`).join('')}</div>`; document.querySelectorAll('[data-quiz-remove]').forEach(btn => btn.addEventListener('click', (e) => { e.preventDefault(); const idx = Number(btn.dataset.quizRemove); state.quizFiles.splice(idx, 1); renderQuizFilesList(); })); } async function uploadQuizFiles() { if (!state.quizFiles) return []; const materialIds = []; for (const item of state.quizFiles) { if (item.status === 'uploaded' && item.id) { materialIds.push(item.id); continue; } if (item.status === 'uploading' || item.status === 'uploaded') continue; item.status = 'uploading'; renderQuizFilesList(); try { const uploaded = await libraryService.upload(item.file); item.id = uploaded.id; item.status = 'uploaded'; materialIds.push(uploaded.id); } catch (error) { item.status = 'error'; renderQuizFilesList(); throw new Error(`Failed to upload ${item.file.name}: ${error.message}`); } } renderQuizFilesList(); return materialIds; } async function generateQuiz(e) { e.preventDefault(); const subject = document.getElementById('quiz-subject').value.trim(); const status = document.getElementById('quiz-status'); if (!subject) { status.textContent = 'Enter a subject to generate a quiz.'; status.className = 'inline-status warning'; return; } status.textContent = 'Generating quiz…'; status.className = 'inline-status'; try { let materialId = null; const sourceMode = document.getElementById('quiz-source').value; if (sourceMode === 'Uploaded materials') { const selectedMaterialId = document.getElementById('quiz-material-select')?.value; if (selectedMaterialId && selectedMaterialId !== '') { materialId = Number(selectedMaterialId); } else if (state.quizFiles?.length > 0) { try { const uploadedIds = await uploadQuizFiles(); materialId = uploadedIds.length > 0 ? uploadedIds[0] : null; } catch (error) { status.textContent = error.message; status.className = 'inline-status warning'; return; } } else { status.textContent = 'Select or upload materials to generate a quiz from your materials.'; status.className = 'inline-status warning'; return; } } const response = await quizService.generate({ subject: subject, topic: document.getElementById('quiz-topic').value.trim(), difficulty: document.getElementById('quiz-difficulty').value, number_of_questions: Number(document.getElementById('quiz-count').value), question_types: [...document.querySelectorAll('#quiz-form input[type="checkbox"]:checked')].map(item => item.value), material_id: materialId, source_mode: sourceMode === 'Web research' ? 'web' : sourceMode === 'Combined' ? 'combined' : 'materials' }); state.quiz = { id: response.id, questions: response.questions || [] }; const quizHtml = `<div class="quiz-container"><div class="quiz-header"><h3>${escapeHtml(response.subject || 'Quiz')}: ${escapeHtml(response.title || '')}</h3><span class="quiz-meta">${response.questions?.length || 0} questions</span></div><form id="quiz-submit-form" class="quiz-form">${(response.questions || []).map((q, idx) => `<fieldset class="question-block"><legend>${idx + 1}. ${escapeHtml(q.question || '')}</legend>${(q.options || []).length > 0 ? (q.options || []).map((opt, optIdx) => `<label class="check"><input type="radio" name="q-${q.id}" value="${escapeHtml(opt)}" required> ${escapeHtml(opt)}</label>`).join('') : `<label>Short answer:<input type="text" name="q-${q.id}" required></label>`}</fieldset>`).join('')}<button type="submit" class="button primary">Submit answers →</button></form></div>`; document.getElementById('quiz-result').innerHTML = quizHtml; document.getElementById('quiz-submit-form')?.addEventListener('submit', submitQuiz); status.textContent = 'Quiz ready. Answer all questions and submit.'; } catch (error) { status.textContent = error.message; status.className = 'inline-status warning'; } }
async function submitQuiz(e) { e.preventDefault(); if (!state.quiz?.id) return; const status = document.getElementById('quiz-status'); status.textContent = 'Submitting quiz…'; try { const formData = new FormData(e.target); const answers = {}; for (const [key, value] of formData.entries()) { answers[key] = value; } const response = await quizService.submit(state.quiz.id, { answers }); const resultHtml = `<div class="quiz-results"><div class="score-banner"><strong>${response.correct} / ${response.total}</strong><span>${response.score}%</span></div><div class="feedback-list">${(response.feedback || []).map(fb => `<div class="feedback-item"><strong>Q${fb.id}:</strong> ${fb.correct ? '✓ Correct' : '✗ Incorrect'}<br><small>Correct answer: ${escapeHtml(fb.correct_answer || '')}</small><p>${escapeHtml(fb.explanation || '')}</p></div>`).join('')}</div><button class="button secondary" onclick="state.quiz=null; state.page='quizzes'; render();">Back to quizzes</button></div>`; document.getElementById('quiz-result').innerHTML = resultHtml; status.textContent = `Quiz submitted. Score: ${response.score}%`; } catch (error) { status.textContent = error instanceof ApiError ? error.message : 'Quiz submission failed.'; status.className = 'inline-status warning'; } }
async function generateSummary(e) { e.preventDefault(); const materialSelect = document.querySelector('#summary-form select'); const materialId = materialSelect?.value ? parseInt(materialSelect.value) : null; const status = document.getElementById('summary-status'); const result = document.getElementById('summary-result'); if (!materialId || materialId === 0) { status.textContent = 'Select an uploaded material before generating a summary.'; status.className = 'inline-status warning'; return; } status.textContent = 'Generating summary…'; try { const response = await summaryService.generate({ material_id: materialId, subject: document.getElementById('summary-subject')?.value.trim() || '', length: document.querySelector('#summary-form select:nth-of-type(2)')?.value || 'Medium', style: document.querySelector('#summary-form select:nth-of-type(3)')?.value || 'Concise' }); result.innerHTML = `<div class="summary-content"><h3>${escapeHtml(response.title || 'Summary')}</h3><div class="summary-body">${(response.content?.headings || []).map(h => `<div><strong>${escapeHtml(h.heading || '')}</strong><p>${escapeHtml(h.content || '')}</p></div>`).join('')}</div><div class="summary-meta"><strong>Key definitions:</strong> ${(response.content?.key_definitions || []).map(d => escapeHtml(d)).join(', ')}</div></div>`; status.textContent = 'Summary generated and saved.'; } catch (error) { status.textContent = error instanceof ApiError ? error.message : 'Summary generation failed.'; status.className = 'inline-status warning'; } }
async function generatePlan(e) { e.preventDefault(); const status = document.getElementById('plan-status'); status.textContent = 'Generating plan…'; try { const response = await studyPlanService.generate({ subjects: document.getElementById('plan-subjects').value.split(',').map(item => item.trim()).filter(Boolean), topics: document.getElementById('plan-topics').value.split(',').map(item => item.trim()).filter(Boolean), exam_date: document.getElementById('plan-date').value || null, available_hours: Number(document.getElementById('plan-hours').value), session_duration_minutes: Number.parseInt(document.getElementById('plan-duration').value, 10), preparation_level: document.getElementById('plan-level').value }); document.getElementById('plan-result').innerHTML = `<div class="progress-list">${(response.plan_data?.tasks || []).map(task => `<div><span>${escapeHtml(task.date || '')} · ${escapeHtml(task.topic || task.subject || 'Study task')}</span><strong>${escapeHtml(task.duration_minutes || '')} min</strong></div>`).join('') || '<p class="muted">The backend returned no tasks.</p>'}</div>`; status.textContent = 'Study plan saved.'; } catch (error) { status.textContent = error.message; status.className = 'inline-status warning'; } }
async function evaluateAnswer(e) { e.preventDefault(); const text = document.getElementById('answer-text').value.trim(); const result = document.getElementById('eval-result'); const status = document.getElementById('eval-status'); if (!text) { status.textContent = 'Paste answer text or upload a sheet. The existing backend contract accepts segmented answer text, not file uploads.'; status.className = 'inline-status warning'; return; } status.textContent = 'Evaluating with the existing answer-feedback endpoint…'; try { const qid = 'Q21'; const data = await evaluationService.evaluate({ assessment_id: document.getElementById('assessment-id').value.trim(), answers: { [qid]: text }, ocr_confidence: { [qid]: 0.95 } }); const item = data.data?.results?.[0] || {}; result.innerHTML = `<div class="score"><strong>${item.estimated_mark ?? '—'}</strong><span>/ ${item.max_mark ?? '—'} estimated marks</span></div><p>${escapeHtml(item.feedback_text || 'Evaluation returned without feedback text.')}</p><div class="tag-row">${(item.matched_points || []).map(point => `<span class="tag success">✓ ${escapeHtml(point)}</span>`).join('')}${(item.missing_points || []).map(point => `<span class="tag danger">− ${escapeHtml(point)}</span>`).join('')}</div><p class="muted">${item.human_review_required ? 'Human review required.' : 'AI estimate returned; teacher approval remains authoritative.'}</p>`; status.textContent = 'Evaluation returned from the existing backend.'; } catch (error) { status.textContent = error instanceof ApiError ? error.message : 'Evaluation failed.'; status.className = 'inline-status warning'; } }
async function refreshHealth() { const result = document.getElementById('integration-result'); result.innerHTML = '<div class="loading">Checking health and readiness…</div>'; try { const health = await systemService.health(); let ready = null; try { ready = await systemService.readiness(); } catch (error) { ready = { status: 'not_ready', detail: error.message }; } result.innerHTML = `<div class="health-list"><div><span>Liveness</span><strong class="good">${escapeHtml(health.status || 'ok')}</strong></div><div><span>Model readiness</span><strong class="${ready.status === 'ready' ? 'good' : 'warn'}">${escapeHtml(ready.status || 'not_ready')}</strong></div><div><span>Backend</span><strong>${escapeHtml(integrations.api.baseUrl)}</strong></div></div>`; } catch (error) { result.innerHTML = `<div class="not-configured warning">${escapeHtml(error.message)}<br><small>Nothing has been simulated.</small></div>`; } }

render();
