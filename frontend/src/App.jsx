import React, { useState, useEffect, useRef } from 'react';
import { Send, CheckCircle2, Loader2, AlertCircle, FileText, Search, Copy, Terminal, Sparkles, ChevronRight, AlertTriangle } from 'lucide-react';

export default function App() {
  // --- State Management ---
  const [inputText, setInputText] = useState('');
  const [isProcessing, setIsProcessing] = useState(false);
  const [activeTab, setActiveTab] = useState('grants');
  
  // Agent Data State
  const [agentLogs, setAgentLogs] = useState([]);
  const [grants, setGrants] = useState(null); // null means hasn't run yet
  const [readiness, setReadiness] = useState(null);
  const [draftSections, setDraftSections] = useState([]);
  
  const logsEndRef = useRef(null);

  // Auto-scroll the terminal logs
  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [agentLogs]);

  // --- API / Spec Logic ---
  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!inputText.trim()) return;

    // Reset UI for a fresh run
    setIsProcessing(true);
    setAgentLogs([]);
    setGrants(null);
    setReadiness(null);
    setDraftSections([]);
    setActiveTab('grants'); // Default back to the first tab

    try {
      // 1. POST to orchestrator (matches your spec)
      const response = await fetch('http://localhost:8000/api/match', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ description: inputText }),
      });
      
      const { job_id } = await response.json();

      // 2. Open SSE stream using job_id
      const eventSource = new EventSource(`http://localhost:8000/api/stream/${job_id}`);

      eventSource.onmessage = (event) => {
        const data = JSON.parse(event.data);
        
        // Push every event to the terminal log
        setAgentLogs((prev) => [...prev, data]);

        // Route the 'done' payloads to the correct UI components
        if (data.status === 'done' && data.result) {
          if (data.agent === 'Grant Finder') {
            setGrants(data.result);
          } else if (data.agent === 'Readiness Checker') {
            setReadiness(Array.isArray(data.result) ? data.result[0] : data.result);
            setActiveTab('readiness'); // Auto-switch to show them the blockers
          } else if (data.agent === 'Grant Writer') {
            setDraftSections((prev) => [...prev, data.result]);
            setActiveTab('draft'); // Auto-switch to show the typing text
          }
        }

        // Clean up connection
        if (data.agent === 'Grant Writer' && data.status === 'done') {
          eventSource.close();
          setIsProcessing(false);
        }
      };

      eventSource.onerror = (error) => {
        console.error("SSE Connection lost:", error);
        eventSource.close();
        setIsProcessing(false);
      };

    } catch (error) {
      console.error("Failed to start orchestrator:", error);
      setIsProcessing(false);
    }
  };

  const copyToClipboard = () => {
    navigator.clipboard.writeText(draftSections.join('\n\n'));
    alert('Draft copied to clipboard!');
  };

  return (
    <div className="min-h-screen bg-zinc-50 text-zinc-900 font-sans selection:bg-blue-200">
      
      {/* Navbar / Header */}
      <header className="bg-white border-b border-zinc-200 sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="bg-blue-600 p-1.5 rounded-lg text-white">
              <Sparkles className="w-5 h-5" />
            </div>
            <h1 className="text-xl font-bold tracking-tight text-zinc-900">GrantMatch.ai</h1>
          </div>
          <div className="flex items-center gap-4 text-sm font-medium text-zinc-500">
            <span className="flex items-center gap-1.5"><div className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" /> System Online</span>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-6 py-8 grid grid-cols-1 lg:grid-cols-12 gap-8">
        
        {/* LEFT COLUMN: Input & Orchestrator Logs */}
        <div className="lg:col-span-4 flex flex-col gap-6">
          
          {/* Input Panel */}
          <div className="bg-white rounded-2xl border border-zinc-200 shadow-sm overflow-hidden flex flex-col">
            <div className="p-5 border-b border-zinc-100 bg-zinc-50/50">
              <h2 className="font-semibold text-zinc-800">Project Profile</h2>
              <p className="text-sm text-zinc-500 mt-1">Describe your initiative to kick off the agent pipeline.</p>
            </div>
            <form onSubmit={handleSubmit} className="p-5 flex flex-col gap-4 bg-white">
              <textarea
                className="w-full p-4 bg-zinc-50 border border-zinc-200 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-blue-500 focus:bg-white outline-none resize-none h-40 text-sm transition-all"
                placeholder="E.g., I'm starting a community garden in New Haven, CT, nonprofit status pending, budget around $5k, focused on food security for low-income families..."
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                disabled={isProcessing}
              />
              <button
                type="submit"
                disabled={isProcessing || !inputText.trim()}
                className="w-full bg-zinc-900 hover:bg-zinc-800 text-white font-medium py-3 rounded-xl flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed transition-all shadow-sm"
              >
                {isProcessing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                {isProcessing ? 'Agents Orchestrating...' : 'Run Pipeline'}
              </button>
            </form>
          </div>

          {/* Live Agent Terminal */}
          <div className="bg-zinc-950 rounded-2xl border border-zinc-800 shadow-xl overflow-hidden flex flex-col h-[380px]">
            <div className="flex items-center gap-2 px-4 py-3 border-b border-zinc-800 bg-zinc-900/50">
              <Terminal className="w-4 h-4 text-zinc-400" />
              <span className="text-xs font-medium text-zinc-400 uppercase tracking-wider">Agent Thought Process</span>
              {isProcessing && <Loader2 className="w-3 h-3 text-blue-400 animate-spin ml-auto" />}
            </div>
            <div className="p-4 overflow-y-auto flex-1 font-mono text-sm flex flex-col gap-2">
              {agentLogs.length === 0 && !isProcessing && (
                <div className="text-zinc-600 flex items-center justify-center h-full text-xs">Waiting for payload...</div>
              )}
              {agentLogs.map((log, index) => (
                <div key={index} className="flex flex-col gap-1 animate-in fade-in slide-in-from-bottom-2 duration-300">
                  <div className="flex items-start gap-2">
                    <span className="text-zinc-500 shrink-0">[{log.agent}]</span>
                    <span className={log.status === 'done' ? 'text-emerald-400' : 'text-blue-300/90'}>
                      {log.message || (log.status === 'done' ? 'Task completed.' : 'Processing...')}
                    </span>
                    {log.status === 'done' && <CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0 ml-1 mt-0.5" />}
                  </div>
                </div>
              ))}
              <div ref={logsEndRef} className="h-4" />
            </div>
          </div>
        </div>

        {/* RIGHT COLUMN: Tabbed Results */}
        <div className="lg:col-span-8 bg-white rounded-2xl border border-zinc-200 shadow-sm overflow-hidden flex flex-col min-h-[700px]">
          
          {/* Custom Tabs */}
          <div className="flex p-2 gap-2 bg-zinc-50 border-b border-zinc-100">
            {[
              { id: 'grants', icon: Search, label: 'Matched Grants', count: grants?.length },
              { id: 'readiness', icon: AlertCircle, label: 'Eligibility Check' },
              { id: 'draft', icon: FileText, label: 'Drafted Proposal' }
            ].map((tab) => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex-1 flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg text-sm font-medium transition-all ${
                  activeTab === tab.id 
                    ? 'bg-white text-blue-700 shadow-sm ring-1 ring-zinc-200' 
                    : 'text-zinc-500 hover:text-zinc-700 hover:bg-zinc-200/50'
                }`}
              >
                <tab.icon className="w-4 h-4" />
                {tab.label}
                {tab.count !== undefined && grants !== null && (
                  <span className={`ml-1 px-2 py-0.5 rounded-full text-xs ${activeTab === tab.id ? 'bg-blue-100 text-blue-700' : 'bg-zinc-200 text-zinc-600'}`}>
                    {tab.count}
                  </span>
                )}
              </button>
            ))}
          </div>

          {/* Tab Content Area */}
          <div className="p-8 flex-1 overflow-y-auto bg-white">
            
            {/* TAB 1: GRANTS (Agent 2 Output) */}
            {activeTab === 'grants' && (
              <div className="space-y-4">
                {isProcessing && !grants && (
                  <div className="space-y-4 animate-pulse">
                    {[1, 2, 3].map(i => (
                      <div key={i} className="h-32 bg-zinc-100 rounded-xl border border-zinc-200"></div>
                    ))}
                  </div>
                )}
                {!isProcessing && !grants && (
                  <div className="h-full flex flex-col items-center justify-center text-zinc-400 mt-24">
                    <Search className="w-12 h-12 mb-3 opacity-20" />
                    <p>Run the pipeline to discover grants.</p>
                  </div>
                )}
                {grants && grants.map((grant, idx) => (
                  <div key={idx} className="group relative border border-zinc-200 rounded-xl p-6 hover:border-blue-400 hover:shadow-md transition-all bg-white">
                    <div className="flex justify-between items-start gap-4 mb-4">
                      <div>
                        <h3 className="font-bold text-lg text-zinc-900 group-hover:text-blue-700 transition-colors">{grant.name}</h3>
                        <p className="text-zinc-500 text-sm mt-1">{grant.funder} • <span className="capitalize">{grant.grant_type}</span></p>
                      </div>
                      <div className="flex flex-col items-end">
                        <span className="bg-emerald-50 text-emerald-700 text-sm font-bold px-3 py-1 rounded-full ring-1 ring-emerald-200 shadow-sm">
                          {grant.fit_score}% Fit
                        </span>
                      </div>
                    </div>
                    
                    <div className="grid grid-cols-2 gap-4 mb-4 p-4 bg-zinc-50 rounded-lg border border-zinc-100">
                      <div><p className="text-xs text-zinc-500 uppercase tracking-wider font-semibold">Amount</p><p className="font-medium text-zinc-900">{grant.amount_text}</p></div>
                      <div><p className="text-xs text-zinc-500 uppercase tracking-wider font-semibold">Deadline</p><p className="font-medium text-zinc-900">{grant.deadline}</p></div>
                    </div>
                    
                    <p className="text-sm text-zinc-600 flex gap-2">
                      <ChevronRight className="w-4 h-4 text-blue-500 shrink-0 mt-0.5" />
                      {grant.fit_reason}
                    </p>
                  </div>
                ))}
              </div>
            )}

            {/* TAB 2: READINESS (Agent 3 Output) */}
            {activeTab === 'readiness' && (
              <div className="max-w-2xl mx-auto h-full">
                {!readiness ? (
                   <div className="h-full flex flex-col items-center justify-center text-zinc-400 mt-24">
                   {isProcessing ? <Loader2 className="w-8 h-8 animate-spin text-blue-500" /> : <AlertCircle className="w-12 h-12 mb-3 opacity-20" />}
                   <p className="mt-4">{isProcessing ? "Agent 3 is analyzing eligibility..." : "Awaiting Agent 3 output."}</p>
                 </div>
                ) : (
                  <div className="space-y-8 animate-in fade-in duration-500">
                    {/* Header Score Card */}
                    <div className="bg-white p-8 rounded-2xl border border-zinc-200 shadow-sm text-center">
                      <h2 className="text-sm font-bold uppercase tracking-widest text-zinc-400 mb-4">Application Readiness</h2>
                      <div className="flex items-center justify-center gap-4 mb-4">
                        <span className="text-5xl font-black text-zinc-900">{readiness.readiness_score}</span>
                        <span className="text-2xl text-zinc-300">/ 100</span>
                      </div>
                      <div className="w-full bg-zinc-100 rounded-full h-3 mb-6 overflow-hidden">
                        <div 
                          className={`h-full rounded-full transition-all duration-1000 ${readiness.readiness_score > 75 ? 'bg-emerald-500' : readiness.readiness_score > 40 ? 'bg-amber-500' : 'bg-red-500'}`} 
                          style={{ width: `${readiness.readiness_score}%` }}
                        />
                      </div>
                      <p className={`inline-flex items-center gap-2 px-4 py-2 rounded-full font-medium text-sm ${
                        readiness.eligibility === 'likely_eligible' ? 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200' : 'bg-amber-50 text-amber-700 ring-1 ring-amber-200'
                      }`}>
                        {readiness.verdict}
                      </p>
                    </div>

                    {/* Blockers */}
                    {readiness.hard_blockers?.length > 0 && (
                      <div>
                        <h3 className="font-bold text-zinc-900 mb-4 flex items-center gap-2">
                          <AlertTriangle className="w-5 h-5 text-amber-500" /> Critical Blockers
                        </h3>
                        <div className="space-y-3">
                          {readiness.hard_blockers.map((blocker, idx) => (
                            <div key={idx} className="flex gap-3 text-sm bg-amber-50/50 text-amber-900 p-4 rounded-xl border border-amber-200 shadow-sm">
                              <div className="w-2 h-2 rounded-full bg-amber-500 mt-1.5 shrink-0" />
                              <p className="leading-relaxed">{blocker}</p>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}

            {/* TAB 3: DRAFT (Agent 4 Output) */}
            {activeTab === 'draft' && (
              <div className="h-full">
                {draftSections.length === 0 ? (
                  <div className="h-full flex flex-col items-center justify-center text-zinc-400 mt-24">
                    {isProcessing ? <Loader2 className="w-8 h-8 animate-spin text-blue-500" /> : <FileText className="w-12 h-12 mb-3 opacity-20" />}
                    <p className="mt-4">{isProcessing ? "Agent 4 is drafting proposal..." : "Awaiting Agent 4 output."}</p>
                  </div>
                ) : (
                  <div className="space-y-8 animate-in fade-in duration-500 max-w-3xl mx-auto pb-12">
                    <div className="flex justify-between items-center border-b border-zinc-200 pb-4 sticky top-0 bg-white z-10">
                      <h3 className="font-bold text-zinc-900">Generated Proposal</h3>
                      <button onClick={copyToClipboard} className="text-sm font-medium flex items-center gap-2 text-zinc-600 hover:text-zinc-900 bg-zinc-100 hover:bg-zinc-200 px-4 py-2 rounded-lg transition-all">
                        <Copy className="w-4 h-4" /> Copy to Clipboard
                      </button>
                    </div>
                    
                    {/* Render Markdown-style blocks */}
                    <div className="prose prose-zinc prose-headings:font-bold prose-headings:text-zinc-900 prose-p:text-zinc-700 prose-p:leading-relaxed max-w-none text-[15px]">
                      {draftSections.map((section, idx) => (
                        <div key={idx} className="mb-6 animate-in fade-in slide-in-from-bottom-4 duration-700">
                          {/* We assume the agent sends raw text. If it sends Markdown, this handles it cleanly. */}
                          <div dangerouslySetInnerHTML={{ __html: section.replace(/\n/g, '<br/>') }} />
                        </div>
                      ))}
                      {isProcessing && (
                        <div className="flex gap-1 text-blue-500 mt-4">
                          <span className="animate-bounce">●</span><span className="animate-bounce delay-100">●</span><span className="animate-bounce delay-200">●</span>
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}

          </div>
        </div>
      </main>
    </div>
  );
}