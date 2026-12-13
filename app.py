
import threading
import uuid
import time
import io
from contextlib import redirect_stdout

from flask import Flask, request, jsonify, render_template_string

from pipeline import run_research_pipeline


app = Flask(__name__)

# In-memory job storage
jobs = {}
jobs_lock = threading.Lock()
active_job_lock = threading.Lock()
active_job = None


# ==========================================
# PROGRESS CAPTURE
# ==========================================

class ProgressStream(io.TextIOBase):

    def __init__(self, job_id):
        self.job_id = job_id
        self.buffer = ""

    def write(self, text):
        if not text:
            return 0

        self.buffer += text

        while "\n" in self.buffer:
            line, self.buffer = self.buffer.split("\n", 1)
            line = line.strip()

            if line:
                with jobs_lock:
                    job = jobs.get(self.job_id)

                    if job:
                        job["logs"].append(line)
                        job["logs"] = job["logs"][-80:]

                        upper = line.upper()

                        if "STEP 1" in upper or "SEARCH AGENT" in upper:
                            job["stage"] = "search"

                        elif "STEP 2" in upper or "READER AGENT" in upper:
                            job["stage"] = "reader"

                        elif "STEP 3" in upper or "WRITER" in upper:
                            job["stage"] = "writer"

                        elif "STEP 4" in upper or "CRITIC" in upper:
                            job["stage"] = "critic"

        return len(text)

    def flush(self):
        pass


# ==========================================
# RESEARCH WORKER
# ==========================================

def research_worker(job_id, topic):

    try:
        stream = ProgressStream(job_id)

        with redirect_stdout(stream):
            result = run_research_pipeline(topic)

        with jobs_lock:
            jobs[job_id]["status"] = "completed"
            jobs[job_id]["stage"] = "completed"
            jobs[job_id]["report"] = str(result.get("report", ""))
            jobs[job_id]["feedback"] = str(result.get("feedback", ""))
            jobs[job_id]["search_results"] = str(
                result.get("search_results", "")
            )
            jobs[job_id]["scraped_content"] = str(
                result.get("scraped_content", "")
            )
            jobs[job_id]["completed_at"] = time.time()

    except Exception as e:

        with jobs_lock:
            jobs[job_id]["status"] = "failed"
            jobs[job_id]["error"] = str(e)
            jobs[job_id]["stage"] = "failed"


# ==========================================
# API: START RESEARCH
# ==========================================

@app.route("/api/research", methods=["POST"])
def start_research():

    global active_job

    data = request.get_json(silent=True) or {}
    topic = data.get("topic", "").strip()

    if not topic:
        return jsonify({"error": "Please enter a research topic."}), 400

    with active_job_lock:

        if active_job is not None:
            with jobs_lock:
                current = jobs.get(active_job)

                if current and current["status"] == "running":
                    return jsonify({
                        "error": "Another research task is already running."
                    }), 409

        job_id = str(uuid.uuid4())

        with jobs_lock:
            jobs[job_id] = {
                "id": job_id,
                "topic": topic,
                "status": "running",
                "stage": "search",
                "logs": ["Initializing your research agents..."],
                "report": "",
                "feedback": "",
                "search_results": "",
                "scraped_content": "",
                "error": None,
                "created_at": time.time()
            }

        active_job = job_id

    thread = threading.Thread(
        target=research_worker,
        args=(job_id, topic),
        daemon=True
    )

    thread.start()

    return jsonify({
        "job_id": job_id,
        "message": "Research started successfully."
    })


# ==========================================
# API: GET RESEARCH STATUS
# ==========================================

@app.route("/api/status/<job_id>", methods=["GET"])
def research_status(job_id):

    with jobs_lock:
        job = jobs.get(job_id)

        if not job:
            return jsonify({"error": "Research job not found."}), 404

        return jsonify(job)


# ==========================================
# API: MODEL STATUS
# ==========================================

@app.route("/api/health", methods=["GET"])
def health():

    return jsonify({
        "application": "Multi-Agent AI Research System",
        "model": "Qwen 3.5 4B",
        "engine": "Ollama",
        "status": "online"
    })


# ==========================================
# FRONTEND
# ==========================================

HTML = r"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">

<title>ResearchOS — AI Research Workspace</title>

<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>

<link href="https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=DM+Sans:wght@400;500;600;700;800&family=Space+Grotesk:wght@400;500;600;700&display=swap" rel="stylesheet">

<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/dompurify@3.2.6/dist/purify.min.js"></script>

<style>

:root {
    --bg: #090b12;
    --surface: #10131e;
    --surface2: #151a29;
    --border: rgba(255,255,255,.075);
    --text: #f0f1fa;
    --muted: #858ca3;
    --purple: #9275ff;
    --blue: #62a5ff;
    --green: #4ee0ad;
    --red: #ff718b;
}

* {
    box-sizing: border-box;
    margin: 0;
    padding: 0;
}

body {
    background:
        radial-gradient(ellipse at 20% 0%, rgba(116,79,255,.13), transparent 38%),
        radial-gradient(ellipse at 95% 40%, rgba(39,126,255,.07), transparent 30%),
        var(--bg);
    color: var(--text);
    font-family: 'DM Sans', sans-serif;
    min-height: 100vh;
}

button, input {
    font: inherit;
}

.app {
    display: flex;
    min-height: 100vh;
}

/* SIDEBAR */

.sidebar {
    width: 248px;
    background: rgba(11,13,22,.88);
    border-right: 1px solid var(--border);
    padding: 27px 18px;
    display: flex;
    flex-direction: column;
    flex-shrink: 0;
}

.brand {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-bottom: 50px;
    padding: 0 8px;
}

.logo {
    width: 39px;
    height: 39px;
    border-radius: 12px;
    background: linear-gradient(135deg,#9a78ff,#557bff);
    display: grid;
    place-items: center;
    font-size: 21px;
    box-shadow: 0 5px 25px #7557ff44;
}

.brand-name {
    font: 700 19px 'Space Grotesk';
    letter-spacing: -.7px;
}

.brand-sub {
    font: 10px 'DM Mono';
    color: var(--muted);
    margin-top: 3px;
    letter-spacing: 1.2px;
}

.nav-label {
    color: #626a80;
    font: 10px 'DM Mono';
    letter-spacing: 1.5px;
    padding: 0 10px;
    margin-bottom: 13px;
}

.nav-item {
    display: flex;
    gap: 12px;
    padding: 13px 12px;
    border-radius: 9px;
    color: #a8aec2;
    font-size: 13px;
    margin-bottom: 5px;
}

.nav-item.active {
    background: linear-gradient(90deg,#8a6cff22,transparent);
    color: #c3b5ff;
    border-left: 2px solid var(--purple);
}

.sidebar-bottom {
    margin-top: auto;
}

.model-card {
    border: 1px solid var(--border);
    background: #151928;
    border-radius: 12px;
    padding: 15px;
}

.model-status {
    display: flex;
    align-items: center;
    gap: 7px;
    font-size: 11px;
    color: var(--green);
    margin-bottom: 12px;
}

.dot {
    height: 7px;
    width: 7px;
    background: var(--green);
    border-radius: 50%;
    box-shadow: 0 0 10px var(--green);
}

.model-name {
    font: 600 13px 'Space Grotesk';
}

.model-type {
    color: var(--muted);
    font-size: 10px;
    margin-top: 5px;
}

/* MAIN */

.main {
    flex: 1;
    min-width: 0;
    padding: 30px 5%;
    max-width: 1600px;
    margin: auto;
    width: 100%;
}

.topbar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 65px;
}

.breadcrumb {
    font-size: 12px;
    color: var(--muted);
}

.breadcrumb span {
    color: var(--text);
}

.local-badge {
    border: 1px solid #4ee0ad30;
    background: #4ee0ad0b;
    padding: 8px 13px;
    border-radius: 20px;
    color: var(--green);
    font: 10px 'DM Mono';
}

/* HERO */

.hero {
    max-width: 850px;
    margin: 0 auto 40px;
    text-align: center;
}

.eyebrow {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    border: 1px solid #9275ff44;
    background: #9275ff12;
    padding: 8px 14px;
    border-radius: 30px;
    color: #bbaaff;
    font: 10px 'DM Mono';
    letter-spacing: 1.2px;
    margin-bottom: 24px;
}

.hero h1 {
    font: 700 clamp(35px,5vw,58px) 'Space Grotesk';
    letter-spacing: -2.5px;
    line-height: 1.1;
}

.gradient-text {
    background: linear-gradient(100deg,#a88dff,#6eaaff,#64e5d0);
    -webkit-background-clip: text;
    background-clip: text;
    color: transparent;
}

.hero p {
    color: var(--muted);
    font-size: 14px;
    line-height: 1.8;
    margin: 18px auto 0;
    max-width: 560px;
}

/* INPUT */

.search-panel {
    max-width: 850px;
    margin: auto;
    padding: 20px;
    background: linear-gradient(145deg,#171b2a,#10131e);
    border: 1px solid #ffffff13;
    border-radius: 18px;
    box-shadow: 0 25px 80px #0005;
    position: relative;
}

.input-label {
    font: 10px 'DM Mono';
    letter-spacing: 1.4px;
    color: #9da5bd;
    margin-bottom: 12px;
    display: block;
}

.topic-input {
    width: 100%;
    background: #0c0f19;
    border: 1px solid #ffffff13;
    border-radius: 11px;
    padding: 17px;
    color: white;
    font-size: 14px;
    outline: none;
    transition: .2s;
}

.topic-input:focus {
    border-color: #9275ff88;
    box-shadow: 0 0 0 3px #9275ff13;
}

.input-footer {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-top: 17px;
    gap: 12px;
}

.input-hint {
    font-size: 11px;
    color: var(--muted);
}

.run-btn {
    border: none;
    color: white;
    padding: 13px 22px;
    border-radius: 9px;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
    background: linear-gradient(110deg,#8866f5,#557fff);
    box-shadow: 0 5px 25px #785bff44;
    transition: .2s;
}

.run-btn:hover {
    transform: translateY(-2px);
    box-shadow: 0 9px 35px #785bff66;
}

.run-btn:disabled {
    opacity: .5;
    cursor: wait;
    transform: none;
}

.suggestions {
    display: flex;
    gap: 9px;
    flex-wrap: wrap;
    justify-content: center;
    margin: 23px auto 0;
}

.suggestion {
    color: #a6acc1;
    background: #ffffff08;
    border: 1px solid var(--border);
    padding: 9px 13px;
    border-radius: 20px;
    font-size: 11px;
    cursor: pointer;
    transition: .2s;
}

.suggestion:hover {
    border-color: #9275ff88;
    color: #c4b6ff;
}

/* AGENTS */

.workspace {
    max-width: 1050px;
    margin: 65px auto 0;
}

.section-heading {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 17px;
}

.section-heading h3 {
    font: 600 15px 'Space Grotesk';
}

.section-heading span {
    font: 10px 'DM Mono';
    color: var(--muted);
}

.agents {
    display: grid;
    grid-template-columns: repeat(4,1fr);
    gap: 12px;
}

.agent-card {
    background: #111522;
    border: 1px solid var(--border);
    border-radius: 13px;
    padding: 18px 15px;
    transition: .3s;
}

.agent-card.running {
    border-color: #9275ff88;
    box-shadow: 0 0 25px #9275ff12;
}

.agent-icon {
    width: 35px;
    height: 35px;
    display: grid;
    place-items: center;
    background: #9275ff18;
    border-radius: 10px;
    font-size: 17px;
    margin-bottom: 15px;
}

.agent-name {
    font-size: 12px;
    font-weight: 700;
}

.agent-description {
    font-size: 10px;
    color: var(--muted);
    margin-top: 6px;
}

.agent-state {
    color: #717b92;
    font: 9px 'DM Mono';
    margin-top: 14px;
    text-transform: uppercase;
    letter-spacing: .7px;
}

.agent-card.done .agent-state {
    color: var(--green);
}

.agent-card.running .agent-state {
    color: #bbaaff;
}

/* RESULTS */

.results {
    max-width: 1050px;
    margin: 55px auto;
    display: none;
}

.results.show {
    display: block;
    animation: fadein .5s ease;
}

@keyframes fadein {
    from {opacity:0;transform:translateY(12px)}
    to {opacity:1;transform:translateY(0)}
}

.result-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 15px;
    margin-bottom: 20px;
}

.result-header h2 {
    font: 600 22px 'Space Grotesk';
}

.result-actions {
    display: flex;
    gap: 8px;
}

.small-btn {
    border: 1px solid var(--border);
    background: #ffffff08;
    color: #c1c6d7;
    padding: 9px 12px;
    border-radius: 8px;
    cursor: pointer;
    font-size: 10px;
}

.result-grid {
    display: grid;
    grid-template-columns: minmax(0,1.7fr) minmax(220px,.8fr);
    gap: 16px;
    align-items: start;
}

.panel {
    background: #111522;
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 23px;
    min-width: 0;
}

.panel-title {
    font: 600 13px 'Space Grotesk';
    margin-bottom: 20px;
}

.report {
    color: #c4c9d8;
    font-size: 13px;
    line-height: 1.9;
    overflow-wrap: anywhere;
}

.report h1,.report h2,.report h3 {
    color: #f0edff;
    font-family: 'Space Grotesk';
    margin: 24px 0 10px;
}

.report h1 {font-size:24px}
.report h2 {font-size:19px}
.report h3 {font-size:15px}
.report p {margin: 12px 0}
.report ul,.report ol {padding-left: 22px}
.report li {margin: 7px 0}
.report a {color: #a991ff}
.report code {
    background: #ffffff10;
    padding: 3px 5px;
    border-radius: 4px;
}
.report blockquote {
    border-left: 2px solid var(--purple);
    padding-left: 13px;
    color: #aab2c8;
}

.score {
    font: 700 39px 'Space Grotesk';
    color: var(--green);
    margin-bottom: 8px;
}

.score-label {
    font-size: 10px;
    color: var(--muted);
    margin-bottom: 22px;
}

.feedback {
    font-size: 12px;
    line-height: 1.8;
    color: #b9c0d3;
    overflow-wrap: anywhere;
}

.feedback h1,.feedback h2,.feedback h3 {
    font: 600 13px 'Space Grotesk';
    color: white;
    margin: 17px 0 7px;
}

.feedback ul {
    padding-left: 18px;
}

.feedback li {
    margin: 6px 0;
}

details {
    margin-top: 14px;
    background: #ffffff05;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 13px;
}

summary {
    cursor: pointer;
    font-size: 11px;
    color: #c2b5ff;
}

.detail-content {
    color: #9ea6bb;
    font-size: 11px;
    line-height: 1.8;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    max-height: 350px;
    overflow: auto;
    margin-top: 13px;
}

.error {
    display: none;
    max-width: 850px;
    margin: 18px auto;
    padding: 14px;
    border: 1px solid #ff718b44;
    background: #ff718b0c;
    color: #ff9cae;
    border-radius: 9px;
    font-size: 12px;
}

.terminal {
    max-width: 1050px;
    margin: 28px auto;
    background: #090c14;
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 17px;
}

.terminal-header {
    display: flex;
    justify-content: space-between;
    color: #8991a9;
    font: 10px 'DM Mono';
    margin-bottom: 13px;
}

.terminal-content {
    color: #8fe2be;
    font: 10px/2 'DM Mono';
    height: 120px;
    overflow: auto;
    white-space: pre-wrap;
}

.footer {
    text-align: center;
    color: #555e73;
    font: 10px 'DM Mono';
    padding: 25px 0 10px;
}

@media(max-width:900px) {
    .sidebar {width:75px;padding:20px 10px}
    .brand {justify-content:center;padding:0}
    .brand-name,.brand-sub,.nav-label,.nav-item span,
    .model-card {display:none}
    .nav-item {justify-content:center;font-size:19px}
    .agents {grid-template-columns:repeat(2,1fr)}
    .result-grid {grid-template-columns:1fr}
}

@media(max-width:600px) {
    .sidebar {display:none}
    .main {padding:20px 15px}
    .topbar {margin-bottom:45px}
    .agents {grid-template-columns:repeat(2,1fr)}
    .hero h1 {letter-spacing:-1.5px}
    .input-footer {align-items:flex-start;flex-direction:column}
    .run-btn {width:100%}
    .result-header {align-items:flex-start;flex-direction:column}
}

</style>
</head>

<body>

<div class="app">

    <aside class="sidebar">

        <div class="brand">
            <div class="logo">✳</div>
            <div>
                <div class="brand-name">ResearchOS</div>
                <div class="brand-sub">INTELLIGENCE STUDIO</div>
            </div>
        </div>

        <div class="nav-label">WORKSPACE</div>

        <div class="nav-item active">
            ◈ <span>Research Studio</span>
        </div>

        <div class="nav-item">
            ◉ <span>Multi-Agent System</span>
        </div>

        <div class="nav-item">
            ▤ <span>Reports</span>
        </div>

        <div class="sidebar-bottom">

            <div class="model-card">

                <div class="model-status">
                    <span class="dot"></span>
                    LOCAL ENGINE ONLINE
                </div>

                <div class="model-name">Qwen 3.5 · 4B</div>
                <div class="model-type">Powered by Ollama</div>

            </div>

        </div>

    </aside>


    <main class="main">

        <div class="topbar">
            <div class="breadcrumb">
                Workspace / <span>Research Studio</span>
            </div>

            <div class="local-badge">
                ● RUNNING LOCALLY
            </div>
        </div>


        <section class="hero">

            <div class="eyebrow">
                ✦ MULTI-AGENT INTELLIGENCE
            </div>

            <h1>
                Research deeper.<br>
                <span class="gradient-text">Think smarter.</span>
            </h1>

            <p>
                Your personal AI research team. Four specialized agents
                work together to discover, analyze, write and evaluate
                comprehensive research reports.
            </p>

        </section>


        <section class="search-panel">

            <label class="input-label">WHAT DO YOU WANT TO RESEARCH?</label>

            <input
                id="topic"
                class="topic-input"
                type="text"
                placeholder="e.g. The future of Agentic AI in healthcare..."
                autocomplete="off"
            >

            <div class="input-footer">

                <div class="input-hint">
                    ↳ Powered by local Ollama inference
                </div>

                <button id="runBtn" class="run-btn" onclick="startResearch()">
                    ✦ Start Research →
                </button>

            </div>

        </section>


        <div class="suggestions">
            <button class="suggestion" onclick="setTopic('The future of Agentic AI')">
                Agentic AI
            </button>
            <button class="suggestion" onclick="setTopic('Large Language Models and their applications')">
                Large Language Models
            </button>
            <button class="suggestion" onclick="setTopic('AI in healthcare')">
                AI in Healthcare
            </button>
            <button class="suggestion" onclick="setTopic('Retrieval Augmented Generation')">
                RAG Systems
            </button>
        </div>


        <div id="error" class="error"></div>


        <section class="workspace">

            <div class="section-heading">
                <h3>Your Research Team</h3>
                <span>4 SPECIALIZED AGENTS</span>
            </div>

            <div class="agents">

                <div class="agent-card" id="agent-search">
                    <div class="agent-icon">⌕</div>
                    <div class="agent-name">Search Agent</div>
                    <div class="agent-description">Discovers reliable sources</div>
                    <div class="agent-state">Waiting</div>
                </div>

                <div class="agent-card" id="agent-reader">
                    <div class="agent-icon">▤</div>
                    <div class="agent-name">Reader Agent</div>
                    <div class="agent-description">Extracts deeper insights</div>
                    <div class="agent-state">Waiting</div>
                </div>

                <div class="agent-card" id="agent-writer">
                    <div class="agent-icon">✎</div>
                    <div class="agent-name">Writer Agent</div>
                    <div class="agent-description">Creates the research report</div>
                    <div class="agent-state">Waiting</div>
                </div>

                <div class="agent-card" id="agent-critic">
                    <div class="agent-icon">✧</div>
                    <div class="agent-name">Critic Agent</div>
                    <div class="agent-description">Evaluates report quality</div>
                    <div class="agent-state">Waiting</div>
                </div>

            </div>

        </section>


        <section id="results" class="results">

            <div class="result-header">
                <div>
                    <div class="eyebrow">✦ RESEARCH COMPLETE</div>
                    <h2>Your research report</h2>
                </div>

                <div class="result-actions">
                    <button class="small-btn" onclick="copyReport()">
                        Copy report
                    </button>
                    <button class="small-btn" onclick="downloadReport()">
                        ↓ Download
                    </button>
                </div>
            </div>


            <div class="result-grid">

                <div class="panel">

                    <div class="panel-title">▤ RESEARCH DOCUMENT</div>

                    <div id="report" class="report"></div>

                    <details>
                        <summary>View original search results</summary>
                        <div id="searchResults" class="detail-content"></div>
                    </details>

                    <details>
                        <summary>View scraped research content</summary>
                        <div id="scrapedContent" class="detail-content"></div>
                    </details>

                </div>


                <div class="panel">

                    <div class="panel-title">✧ CRITIC EVALUATION</div>

                    <div id="score" class="score">—</div>
                    <div class="score-label">REPORT QUALITY SCORE</div>

                    <div id="feedback" class="feedback"></div>

                </div>

            </div>

        </section>


        <section class="terminal">

            <div class="terminal-header">
                <span>AGENT ACTIVITY LOG</span>
                <span id="terminalStatus">SYSTEM READY</span>
            </div>

            <div id="logs" class="terminal-content">
                > ResearchOS initialized.
                > Ollama local engine ready.
                > Waiting for research topic...
            </div>

        </section>


        <div class="footer">
            RESEARCHOS · LOCAL AI INTELLIGENCE · POWERED BY OLLAMA
        </div>

    </main>

</div>


<script>

let currentJob = null;
let polling = null;
let latestData = null;

const stages = [
    "search",
    "reader",
    "writer",
    "critic"
];

function setTopic(value) {
    document.getElementById("topic").value = value;
}

function showError(message) {
    const error = document.getElementById("error");
    error.textContent = message;
    error.style.display = "block";
}

function hideError() {
    document.getElementById("error").style.display = "none";
}

function updateAgents(stage, status) {

    const activeIndex = stages.indexOf(stage);

    stages.forEach((name, index) => {

        const card = document.getElementById("agent-" + name);
        const label = card.querySelector(".agent-state");

        card.classList.remove("running", "done");

        if (status === "failed") {
            if (index < activeIndex) {
                card.classList.add("done");
                label.textContent = "Completed";
            } else if (index === activeIndex) {
                card.classList.add("running");
                label.textContent = "Failed";
            } else {
                label.textContent = "Not started";
            }
            return;
        }

        if (status === "completed" || index < activeIndex) {
            card.classList.add("done");
            label.textContent = "Completed";
        } else if (index === activeIndex) {
            card.classList.add("running");
            label.textContent = "Working...";
        } else {
            label.textContent = "Waiting";
        }

    });
}

function renderMarkdown(text, element) {
    const html = marked.parse(text || "No content available.");
    element.innerHTML = DOMPurify.sanitize(html);
}

async function startResearch() {

    const topic = document.getElementById("topic").value.trim();
    const button = document.getElementById("runBtn");

    if (!topic) {
        showError("Please enter a research topic first.");
        return;
    }

    hideError();

    if (polling) {
        clearInterval(polling);
        polling = null;
    }

    currentJob = null;
    latestData = null;

    document.getElementById("results").classList.remove("show");

    document.getElementById("logs").textContent =
        "> Initializing multi-agent research pipeline...\n";

    document.getElementById("terminalStatus").textContent =
        "INITIALIZING";

    button.disabled = true;
    button.textContent = "⏳ Initializing...";

    updateAgents("search", "running");

    try {

        const response = await fetch("/api/research", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({topic})
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Unable to start research.");
        }

        currentJob = data.job_id;

        button.textContent = "⏳ Research in progress...";

        polling = setInterval(checkStatus, 1000);

        await checkStatus();

    } catch (error) {

        showError(error.message);

        button.disabled = false;
        button.textContent = "✦ Start Research →";

        updateAgents("search", "failed");

        document.getElementById("terminalStatus").textContent =
            "START FAILED";
    }
}

async function checkStatus() {

    if (!currentJob) return;

    try {

        const response = await fetch("/api/status/" + currentJob);
        const data = await response.json();

        latestData = data;

        updateAgents(data.stage, data.status);

        document.getElementById("logs").textContent =
            (data.logs || []).map(line => "> " + line).join("\n");

        const logBox = document.getElementById("logs");
        logBox.scrollTop = logBox.scrollHeight;

        if (data.status === "completed") {

            clearInterval(polling);
            polling = null;

            document.getElementById("terminalStatus").textContent =
                "RESEARCH COMPLETED";

            renderMarkdown(data.report, document.getElementById("report"));
            renderMarkdown(data.feedback, document.getElementById("feedback"));

            document.getElementById("searchResults").textContent =
                data.search_results || "No search results.";

            document.getElementById("scrapedContent").textContent =
                data.scraped_content || "No scraped content.";

            const match = (data.feedback || "").match(/Score:\s*(\d+(?:\.\d+)?)\s*\/\s*10/i);

            document.getElementById("score").textContent =
                match ? match[1] + "/10" : "Reviewed";

            document.getElementById("results").classList.add("show");

            document.getElementById("runBtn").disabled = false;
            document.getElementById("runBtn").textContent =
                "✦ Start New Research →";

            document.getElementById("results").scrollIntoView({
                behavior: "smooth",
                block: "start"
            });
        }

        if (data.status === "failed") {

            clearInterval(polling);
            polling = null;

            showError(data.error || "Research pipeline failed.");

            document.getElementById("terminalStatus").textContent =
                "PIPELINE FAILED";

            document.getElementById("runBtn").disabled = false;
            document.getElementById("runBtn").textContent =
                "✦ Try Again →";
        }

    } catch (error) {

        console.error("Status polling error:", error);

    }
}

function copyReport() {

    if (!latestData) return;

    const text = latestData.report || "";

    navigator.clipboard.writeText(text).then(() => {
        alert("Research report copied!");
    }).catch(() => {
        showError("Unable to access clipboard.");
    });
}

function downloadReport() {

    if (!latestData) return;

    const text =
        "# " + latestData.topic + "\n\n" +
        latestData.report + "\n\n" +
        "## Critic Evaluation\n\n" +
        latestData.feedback;

    const blob = new Blob([text], {
        type: "text/markdown;charset=utf-8"
    });

    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = url;
    link.download = "research-report.md";
    link.click();

    URL.revokeObjectURL(url);
}

document.getElementById("topic").addEventListener("keydown", event => {
    if (event.key === "Enter") {
        startResearch();
    }
});

</script>

</body>
</html>
"""


# ==========================================
# HOME PAGE
# ==========================================

@app.route("/")
def index():
    return render_template_string(HTML)


# ==========================================
# RUN APPLICATION
# ==========================================

if __name__ == "__main__":

    print("\n" + "=" * 55)
    print(" RESEARCHOS - MULTI AGENT AI RESEARCH SYSTEM")
    print("=" * 55)
    print(" Local URL: http://127.0.0.1:5000")
    print(" Model: Qwen 3.5 4B (Ollama)")
    print("=" * 55)

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False,
        threaded=True
    )
