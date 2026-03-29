import { useState, useEffect, useRef } from 'react';
import { Send, CheckCircle2, Loader2, AlertCircle, FileText, Search, Copy, Terminal, Sparkles, ChevronRight, AlertTriangle, Building2, MapPin, Target, DollarSign, Shield, ExternalLink, LogOut, LayoutDashboard, ClipboardList, CheckSquare, Square, RefreshCw, Circle, XCircle } from 'lucide-react';
import { supabase } from './supabaseClient';

const AGENT_COLORS = {
  'Profile Parser':    'text-violet-400',
  'Document Advisor':  'text-purple-400',
  'Grant Finder':      'text-blue-400',
  'Readiness Checker': 'text-amber-400',
  'Grant Writer':      'text-emerald-400',
  'pipeline':          'text-zinc-500',
};


export default function App({ session, onNavigate }) {
  // --- State Management ---
  const [isProcessing, setIsProcessing] = useState(false);
  const [activeTab, setActiveTab] = useState('grants');

  const [formData, setFormData] = useState({
    orgName: '', projectName: '', orgType: '', orgStage: '', yearFounded: '', teamSize: '',
    city: '', state: '',
    mission: '', industry: '', targetCommunity: '',
    fundingAmount: '', fundingPurpose: '', annualRevenue: '',
    hasEIN: '', has501c3: '', certifications: [],
  });

  // --- Agent Data State ---
  const [agentLogs, setAgentLogs]     = useState([]);
  const [grants, setGrants]           = useState(null);
  const [readiness, setReadiness]     = useState(null);
  const [applicationResult, setApplicationResult] = useState(null); // {grant_name, eligibility, questions, ...}

  // --- Document Advisor State ---
  const [jobId, setJobId]             = useState(null);
  const [docChecklist, setDocChecklist] = useState(null);
  const [confirmedDocs, setConfirmedDocs] = useState([]);
  const [isReassessing, setIsReassessing] = useState(false);
  const [isPipelinePaused, setIsPipelinePaused] = useState(false);

  // --- Error State ---
  const [pipelineError, setPipelineError] = useState(null); // {agent, message}

  const logsEndRef = useRef(null);

  // Persist confirmedDocs to localStorage keyed by jobId
  useEffect(() => {
    if (jobId) localStorage.setItem(`confirmedDocs_${jobId}`, JSON.stringify(confirmedDocs));
  }, [confirmedDocs, jobId]);

  // Restore confirmedDocs when jobId is set (e.g. after page refresh — jobId comes from state init so this only fires if jobId changes from null)
  useEffect(() => {
    if (!jobId) return;
    const saved = localStorage.getItem(`confirmedDocs_${jobId}`);
    if (saved) setConfirmedDocs(JSON.parse(saved));
  }, [jobId]);

  // --- Form Helpers ---
  const setField = (field, value) => setFormData(prev => ({ ...prev, [field]: value }));

  const toggleCert = (cert) => setFormData(prev => ({
    ...prev,
    certifications: prev.certifications.includes(cert)
      ? prev.certifications.filter(c => c !== cert)
      : [...prev.certifications, cert],
  }));

  const toggleDoc = (docName) => setConfirmedDocs(prev =>
    prev.includes(docName) ? prev.filter(d => d !== docName) : [...prev, docName]
  );

  const buildDescription = () => {
    const f = formData;
    const parts = [];
    if (f.orgName)          parts.push(`Organization name: ${f.orgName}`);
    if (f.projectName)      parts.push(`Project name: ${f.projectName}`);
    if (f.orgType)          parts.push(`Organization type: ${f.orgType}`);
    if (f.orgStage)         parts.push(`Stage: ${f.orgStage}`);
    if (f.yearFounded)      parts.push(`Year founded: ${f.yearFounded}`);
    if (f.teamSize)         parts.push(`Team size: ${f.teamSize} employees`);
    if (f.city || f.state)  parts.push(`Location: ${[f.city, f.state].filter(Boolean).join(', ')}`);
    if (f.mission)          parts.push(`Mission: ${f.mission}`);
    if (f.industry)         parts.push(`Industry/sector: ${f.industry}`);
    if (f.targetCommunity)  parts.push(`Target community: ${f.targetCommunity}`);
    if (f.fundingAmount)    parts.push(`Funding needed: $${f.fundingAmount}`);
    if (f.fundingPurpose)   parts.push(`Use of funds: ${f.fundingPurpose}`);
    if (f.annualRevenue)    parts.push(`Annual revenue: ${f.annualRevenue}`);
    if (f.hasEIN)           parts.push(`EIN status: ${f.hasEIN}`);
    if (f.has501c3)         parts.push(`501(c)(3) status: ${f.has501c3}`);
    if (f.certifications.length > 0) parts.push(`Certifications: ${f.certifications.join(', ')}`);
    return parts.join('. ');
  };

  // --- Profile completeness ---
  const requiredFields = [
    { label: 'Org type',  filled: !!formData.orgType },
    { label: 'Location',  filled: !!(formData.city || formData.state) },
    { label: 'Mission',   filled: !!formData.mission },
  ];
  const filledCount  = requiredFields.filter(f => f.filled).length;
  const isFormValid  = filledCount === requiredFields.length;

  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [agentLogs]);

  // --- Core pipeline runner (shared by submit + retry) ---
  const startPipeline = async () => {
    setIsProcessing(true);
    setIsPipelinePaused(false);
    setAgentLogs([]);
    setGrants(null);
    setReadiness(null);
    setApplicationResult(null);
    setDocChecklist(null);
    setConfirmedDocs([]);
    setJobId(null);
    setPipelineError(null);
    setActiveTab('grants');

    try {
      const response = await fetch('http://localhost:8000/api/match', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ description: buildDescription(), user_id: session.user.id }),
      });

      if (!response.ok) throw new Error(`Server error ${response.status}`);

      const { job_id } = await response.json();
      setJobId(job_id);

      const eventSource = new EventSource(`http://localhost:8000/api/stream/${job_id}`);

      eventSource.onmessage = (event) => {
        const data = JSON.parse(event.data);
        setAgentLogs(prev => [...prev, data]);

        // Capture the first fatal error to show in the panel
        if (data.status === 'error') {
          setPipelineError(prev => prev ?? { agent: data.agent, message: data.message });
        }

        if (data.status === 'done' && data.result) {
          if (data.agent === 'Document Advisor') {
            setDocChecklist(data.result);
          } else if (data.agent === 'Grant Finder') {
            setGrants(data.result);
          }
        }

        // Pipeline paused — grants + checklist are ready, waiting for user input
        if (data.agent === 'pipeline' && data.status === 'paused') {
          setIsProcessing(false);
          setIsPipelinePaused(true);
          setActiveTab('documents');
          eventSource.close();
        }

        if (data.agent === 'pipeline' && data.status === 'done') {
          eventSource.close();
          setIsProcessing(false);
        }
      };

      eventSource.onerror = () => {
        eventSource.close();
        setIsProcessing(false);
        setPipelineError(prev => prev ?? { agent: 'pipeline', message: 'Connection to server lost.' });
      };

    } catch (error) {
      setIsProcessing(false);
      setPipelineError({ agent: 'pipeline', message: error.message });
    }
  };

  const handleSubmit = (e) => { e.preventDefault(); if (isFormValid) startPipeline(); };
  const handleRetry  = () => startPipeline();

  // --- Phase 2: Reassess + continue pipeline (Agent 3 → Agent 4) ---
  const handleReassess = async () => {
    if (!jobId) return;

    setIsReassessing(true);
    setIsPipelinePaused(false);
    setGrants(null);
    setReadiness(null);
    setApplicationResult(null);
    setPipelineError(null);

    try {
      const response = await fetch(`http://localhost:8000/api/jobs/${jobId}/reassess`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ confirmed_documents: confirmedDocs }),
      });

      if (!response.ok) throw new Error(`Reassess failed: ${response.status}`);

      const { reassess_job_id } = await response.json();
      const eventSource = new EventSource(`http://localhost:8000/api/stream/${reassess_job_id}`);

      eventSource.onmessage = (event) => {
        const data = JSON.parse(event.data);
        setAgentLogs(prev => [...prev, data]);

        if (data.status === 'error') {
          setPipelineError(prev => prev ?? { agent: data.agent, message: data.message });
        }

        if (data.status === 'done' && data.result) {
          if (data.agent === 'Grant Finder') {
            setGrants(data.result);
            setActiveTab('grants');
          } else if (data.agent === 'Readiness Checker') {
            setReadiness(Array.isArray(data.result) ? data.result : [data.result]);
            setActiveTab('readiness');
          }
        }

        // Grant Writer emits a single done event with grant info + questions
        if (data.agent === 'Grant Writer' && data.status === 'done' && data.result) {
          setApplicationResult(data.result);
          setActiveTab('draft');
        }

        if (data.agent === 'pipeline' && data.status === 'done') {
          eventSource.close();
          setIsReassessing(false);
        }
        // Fallback close
        if (data.agent === 'Grant Writer' && data.status === 'done') {
          eventSource.close();
          setIsReassessing(false);
        }
      };

      eventSource.onerror = () => {
        eventSource.close();
        setIsReassessing(false);
        setPipelineError(prev => prev ?? { agent: 'pipeline', message: 'Connection lost during phase 2.' });
      };

    } catch (error) {
      setIsReassessing(false);
      setPipelineError({ agent: 'Grant Finder', message: error.message });
    }
  };

  const copyToClipboard = () => {
    if (!applicationResult) return;
    const { grant_name, grant_funder, eligibility_label, qa_pairs, questions_source } = applicationResult;
    const source = questions_source === 'scraped' ? 'Scraped from grant page' : 'Standard application questions';
    const text = `Grant: ${grant_name}\nFunder: ${grant_funder}\nEligibility: ${eligibility_label}\n\nAPPLICATION Q&A (${source})\n\n`
      + (qa_pairs || []).map((pair, i) => `Q${i + 1}: ${pair.question}\nA${i + 1}: ${pair.answer}`).join('\n\n');
    navigator.clipboard.writeText(text);
    alert('Copied to clipboard!');
  };

  // --- Tab Config ---
  const tabs = [
    { id: 'grants',    icon: Search,        label: 'Matched Grants',     count: grants?.length },
    { id: 'documents', icon: ClipboardList, label: 'Document Checklist', count: docChecklist ? (docChecklist.required_documents?.length ?? 0) : null },
    { id: 'readiness', icon: AlertCircle,   label: 'Eligibility',        count: readiness?.length },
    { id: 'draft',     icon: FileText,      label: 'Application',        count: applicationResult ? (applicationResult.qa_pairs?.length ?? null) : null },
  ];

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-blue-50/30 to-zinc-100 text-zinc-900 font-sans selection:bg-blue-200">

      {/* Header */}
      <header className="bg-white/80 backdrop-blur-sm border-b border-zinc-200/80 sticky top-0 z-20 shadow-sm">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="bg-gradient-to-br from-blue-500 to-blue-700 p-2 rounded-xl text-white shadow-md">
              <Sparkles className="w-4 h-4" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight leading-none">
                GrantMatch<span className="text-blue-600">.ai</span>
              </h1>
              <p className="text-[11px] text-zinc-400 mt-0.5">Grant ops for local businesses</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={() => onNavigate('dashboard')}
              className="flex items-center gap-1.5 text-xs font-medium text-zinc-600 hover:text-blue-600 bg-zinc-50 border border-zinc-200 px-3 py-1.5 rounded-full transition-colors"
            >
              <LayoutDashboard className="w-3.5 h-3.5" />
              My Grants
            </button>
            <div className="flex items-center gap-2 text-xs font-medium text-zinc-500 bg-zinc-50 border border-zinc-200 px-3 py-1.5 rounded-full">
              <div className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
              {session?.user?.email ?? 'System Online'}
            </div>
            <button
              onClick={() => supabase.auth.signOut()}
              title="Sign out"
              className="flex items-center gap-1 text-xs font-medium text-zinc-500 hover:text-red-500 bg-zinc-50 border border-zinc-200 px-3 py-1.5 rounded-full transition-colors"
            >
              <LogOut className="w-3.5 h-3.5" />
              Sign out
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-6 py-7 grid grid-cols-1 lg:grid-cols-12 gap-6">

        {/* LEFT COLUMN */}
        <div className="lg:col-span-4 flex flex-col gap-5">

          {/* Form Card */}
          <div className="bg-white rounded-2xl border border-zinc-200/80 shadow-sm overflow-hidden">
            <div className="px-5 py-4 border-b border-zinc-100 flex items-center gap-3">
              <div className="w-8 h-8 bg-blue-50 rounded-lg flex items-center justify-center shrink-0">
                <Building2 className="w-4 h-4 text-blue-600" />
              </div>
              <div>
                <h2 className="font-semibold text-zinc-900 text-sm">Business Profile</h2>
                <p className="text-[11px] text-zinc-400">Fields marked <span className="text-red-400 font-medium">*</span> are required to run</p>
              </div>
            </div>

            <form onSubmit={handleSubmit} className="overflow-y-auto max-h-[72vh] divide-y divide-zinc-50">

              {/* Organization */}
              <div className="px-5 py-4 flex flex-col gap-2.5">
                <div className="flex items-center gap-1.5 mb-0.5">
                  <Building2 className="w-3 h-3 text-blue-400" />
                  <p className="text-[10px] font-bold uppercase tracking-widest text-blue-500">Organization</p>
                </div>
                <input className="w-full px-3 py-2 bg-zinc-50 border border-zinc-200 rounded-lg text-sm placeholder-zinc-400 focus:ring-2 focus:ring-blue-500/30 focus:border-blue-400 outline-none transition-colors" placeholder="Organization / Business name" value={formData.orgName} onChange={e => setField('orgName', e.target.value)} disabled={isProcessing} />
                <input className="w-full px-3 py-2 bg-zinc-50 border border-zinc-200 rounded-lg text-sm placeholder-zinc-400 focus:ring-2 focus:ring-blue-500/30 focus:border-blue-400 outline-none transition-colors" placeholder="Project name (e.g. Clean Water Initiative)" value={formData.projectName} onChange={e => setField('projectName', e.target.value)} disabled={isProcessing} />
                <select className="w-full px-3 py-2 bg-zinc-50 border border-zinc-200 rounded-lg text-sm text-zinc-700 focus:ring-2 focus:ring-blue-500/30 focus:border-blue-400 outline-none transition-colors" value={formData.orgType} onChange={e => setField('orgType', e.target.value)} disabled={isProcessing}>
                  <option value="">Organization type *</option>
                  <option>Nonprofit (501c3)</option>
                  <option>Nonprofit (pending 501c3)</option>
                  <option>Small business</option>
                  <option>Startup</option>
                  <option>Sole proprietor</option>
                  <option>LLC</option>
                  <option>Cooperative</option>
                  <option>Individual</option>
                  <option>Other</option>
                </select>
                <select className="w-full px-3 py-2 bg-zinc-50 border border-zinc-200 rounded-lg text-sm text-zinc-700 focus:ring-2 focus:ring-blue-500/30 focus:border-blue-400 outline-none transition-colors" value={formData.orgStage} onChange={e => setField('orgStage', e.target.value)} disabled={isProcessing}>
                  <option value="">Organization stage</option>
                  <option value="idea">Idea / concept stage</option>
                  <option value="pre-launch">Pre-launch (not yet operating)</option>
                  <option value="early-stage">Early-stage (1–3 years)</option>
                  <option value="established">Established (3+ years)</option>
                </select>
                <div className="grid grid-cols-2 gap-2">
                  <input className="px-3 py-2 bg-zinc-50 border border-zinc-200 rounded-lg text-sm placeholder-zinc-400 focus:ring-2 focus:ring-blue-500/30 focus:border-blue-400 outline-none transition-colors" placeholder="Year founded" type="number" min="1800" max="2026" value={formData.yearFounded} onChange={e => setField('yearFounded', e.target.value)} disabled={isProcessing} />
                  <input className="px-3 py-2 bg-zinc-50 border border-zinc-200 rounded-lg text-sm placeholder-zinc-400 focus:ring-2 focus:ring-blue-500/30 focus:border-blue-400 outline-none transition-colors" placeholder="# employees" type="number" min="0" value={formData.teamSize} onChange={e => setField('teamSize', e.target.value)} disabled={isProcessing} />
                </div>
              </div>

              {/* Location */}
              <div className="px-5 py-4 flex flex-col gap-2.5">
                <div className="flex items-center gap-1.5 mb-0.5">
                  <MapPin className="w-3 h-3 text-blue-400" />
                  <p className="text-[10px] font-bold uppercase tracking-widest text-blue-500">Location <span className="text-red-400">*</span></p>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <input className="px-3 py-2 bg-zinc-50 border border-zinc-200 rounded-lg text-sm placeholder-zinc-400 focus:ring-2 focus:ring-blue-500/30 focus:border-blue-400 outline-none transition-colors" placeholder="City" value={formData.city} onChange={e => setField('city', e.target.value)} disabled={isProcessing} />
                  <input className="px-3 py-2 bg-zinc-50 border border-zinc-200 rounded-lg text-sm placeholder-zinc-400 focus:ring-2 focus:ring-blue-500/30 focus:border-blue-400 outline-none transition-colors" placeholder="State (e.g. TX)" value={formData.state} onChange={e => setField('state', e.target.value)} disabled={isProcessing} />
                </div>
              </div>

              {/* Mission */}
              <div className="px-5 py-4 flex flex-col gap-2.5">
                <div className="flex items-center gap-1.5 mb-0.5">
                  <Target className="w-3 h-3 text-blue-400" />
                  <p className="text-[10px] font-bold uppercase tracking-widest text-blue-500">Mission & Focus <span className="text-red-400">*</span></p>
                </div>
                <textarea className="w-full px-3 py-2 bg-zinc-50 border border-zinc-200 rounded-lg text-sm placeholder-zinc-400 focus:ring-2 focus:ring-blue-500/30 focus:border-blue-400 outline-none resize-none h-20 transition-colors" placeholder="What does your organization do and why? (2–4 sentences)" value={formData.mission} onChange={e => setField('mission', e.target.value)} disabled={isProcessing} />
                <input className="w-full px-3 py-2 bg-zinc-50 border border-zinc-200 rounded-lg text-sm placeholder-zinc-400 focus:ring-2 focus:ring-blue-500/30 focus:border-blue-400 outline-none transition-colors" placeholder="Industry / sector (e.g. food security, clean energy)" value={formData.industry} onChange={e => setField('industry', e.target.value)} disabled={isProcessing} />
                <input className="w-full px-3 py-2 bg-zinc-50 border border-zinc-200 rounded-lg text-sm placeholder-zinc-400 focus:ring-2 focus:ring-blue-500/30 focus:border-blue-400 outline-none transition-colors" placeholder="Who do you serve? (e.g. low-income families, veterans)" value={formData.targetCommunity} onChange={e => setField('targetCommunity', e.target.value)} disabled={isProcessing} />
              </div>

              {/* Financials */}
              <div className="px-5 py-4 flex flex-col gap-2.5">
                <div className="flex items-center gap-1.5 mb-0.5">
                  <DollarSign className="w-3 h-3 text-blue-400" />
                  <p className="text-[10px] font-bold uppercase tracking-widest text-blue-500">Financials</p>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div className="relative">
                    <span className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-400 text-sm font-medium">$</span>
                    <input className="w-full pl-6 pr-3 py-2 bg-zinc-50 border border-zinc-200 rounded-lg text-sm placeholder-zinc-400 focus:ring-2 focus:ring-blue-500/30 focus:border-blue-400 outline-none transition-colors" placeholder="Funding needed" type="number" value={formData.fundingAmount} onChange={e => setField('fundingAmount', e.target.value)} disabled={isProcessing} />
                  </div>
                  <select className="px-3 py-2 bg-zinc-50 border border-zinc-200 rounded-lg text-sm text-zinc-700 focus:ring-2 focus:ring-blue-500/30 focus:border-blue-400 outline-none transition-colors" value={formData.annualRevenue} onChange={e => setField('annualRevenue', e.target.value)} disabled={isProcessing}>
                    <option value="">Annual revenue</option>
                    <option>Pre-revenue ($0)</option>
                    <option>Under $50k</option>
                    <option>$50k – $250k</option>
                    <option>$250k – $1M</option>
                    <option>Over $1M</option>
                  </select>
                </div>
                <textarea className="w-full px-3 py-2 bg-zinc-50 border border-zinc-200 rounded-lg text-sm placeholder-zinc-400 focus:ring-2 focus:ring-blue-500/30 focus:border-blue-400 outline-none resize-none h-16 transition-colors" placeholder="What will funds be used for? (e.g. equipment, staffing, outreach)" value={formData.fundingPurpose} onChange={e => setField('fundingPurpose', e.target.value)} disabled={isProcessing} />
              </div>

              {/* Legal */}
              <div className="px-5 py-4 flex flex-col gap-2.5">
                <div className="flex items-center gap-1.5 mb-0.5">
                  <Shield className="w-3 h-3 text-blue-400" />
                  <p className="text-[10px] font-bold uppercase tracking-widest text-blue-500">Legal & Documents</p>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <select className="px-3 py-2 bg-zinc-50 border border-zinc-200 rounded-lg text-sm text-zinc-700 focus:ring-2 focus:ring-blue-500/30 focus:border-blue-400 outline-none transition-colors" value={formData.hasEIN} onChange={e => setField('hasEIN', e.target.value)} disabled={isProcessing}>
                    <option value="">EIN status</option>
                    <option value="yes">Have EIN</option>
                    <option value="applied">Applied / pending</option>
                    <option value="no">No EIN yet</option>
                  </select>
                  <select className="px-3 py-2 bg-zinc-50 border border-zinc-200 rounded-lg text-sm text-zinc-700 focus:ring-2 focus:ring-blue-500/30 focus:border-blue-400 outline-none transition-colors" value={formData.has501c3} onChange={e => setField('has501c3', e.target.value)} disabled={isProcessing}>
                    <option value="">501(c)(3) status</option>
                    <option value="yes">Approved</option>
                    <option value="pending">Pending / applied</option>
                    <option value="no">Not applicable</option>
                  </select>
                </div>
                <div>
                  <p className="text-[11px] text-zinc-400 mb-2">Certifications held</p>
                  <div className="flex flex-wrap gap-1.5">
                    {['Minority-owned', 'Women-owned', 'Veteran-owned', 'LGBTQ+-owned', 'BIPOC-led', 'HUBZone', 'SDVOSB'].map(cert => (
                      <button key={cert} type="button" onClick={() => toggleCert(cert)} disabled={isProcessing}
                        className={`px-2.5 py-1 rounded-full text-[11px] font-medium border transition-all ${formData.certifications.includes(cert) ? 'bg-blue-600 text-white border-blue-600 shadow-sm' : 'bg-white text-zinc-500 border-zinc-200 hover:border-blue-300 hover:text-blue-600'}`}>
                        {cert}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              {/* Submit + completeness indicator */}
              <div className="px-5 py-4 flex flex-col gap-3">
                {/* Required field pills */}
                <div className="flex items-center gap-3">
                  {requiredFields.map(f => (
                    <div key={f.label} className={`flex items-center gap-1 text-[11px] font-medium transition-colors ${f.filled ? 'text-emerald-600' : 'text-zinc-400'}`}>
                      {f.filled
                        ? <CheckCircle2 className="w-3 h-3 shrink-0" />
                        : <Circle className="w-3 h-3 shrink-0" />
                      }
                      {f.label}
                    </div>
                  ))}
                  <span className={`ml-auto text-[11px] font-bold ${isFormValid ? 'text-emerald-600' : 'text-zinc-400'}`}>
                    {filledCount}/{requiredFields.length} required
                  </span>
                </div>

                <button type="submit" disabled={isProcessing || !isFormValid}
                  className="w-full bg-gradient-to-r from-blue-600 to-blue-700 hover:from-blue-500 hover:to-blue-600 text-white font-semibold py-3 rounded-xl flex items-center justify-center gap-2 disabled:opacity-40 disabled:cursor-not-allowed transition-all shadow-md shadow-blue-500/20">
                  {isProcessing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                  {isProcessing ? 'Agents working…' : 'Find My Grants'}
                </button>
              </div>
            </form>
          </div>

          {/* Terminal */}
          <div className="bg-zinc-950 rounded-2xl border border-zinc-800/80 shadow-xl overflow-hidden flex flex-col h-64">
            <div className="flex items-center gap-2 px-4 py-2.5 border-b border-zinc-800 bg-zinc-900/60">
              <div className="flex gap-1.5">
                <div className="w-2.5 h-2.5 rounded-full bg-zinc-700" />
                <div className="w-2.5 h-2.5 rounded-full bg-zinc-700" />
                <div className="w-2.5 h-2.5 rounded-full bg-zinc-700" />
              </div>
              <Terminal className="w-3.5 h-3.5 text-zinc-500 ml-1" />
              <span className="text-[10px] font-medium text-zinc-500 uppercase tracking-widest">Agent Pipeline</span>
              {(isProcessing || isReassessing) && <Loader2 className="w-3 h-3 text-blue-400 animate-spin ml-auto" />}
            </div>
            <div className="p-3 overflow-y-auto flex-1 font-mono text-xs flex flex-col gap-1.5">
              {agentLogs.length === 0 && !isProcessing && (
                <div className="text-zinc-600 flex items-center justify-center h-full">awaiting input...</div>
              )}
              {agentLogs.map((log, i) => (
                <div key={i} className="flex items-start gap-2 leading-relaxed">
                  <span className={`shrink-0 font-semibold ${AGENT_COLORS[log.agent] || 'text-zinc-500'}`}>[{log.agent}]</span>
                  <span className={log.status === 'done' ? 'text-emerald-400' : log.status === 'error' ? 'text-red-400' : 'text-zinc-300'}>
                    {log.message || (log.status === 'done' ? 'Done.' : '…')}
                  </span>
                  {log.status === 'done' && <CheckCircle2 className="w-3 h-3 text-emerald-500 shrink-0 mt-0.5 ml-auto" />}
                  {log.status === 'error' && <XCircle className="w-3 h-3 text-red-500 shrink-0 mt-0.5 ml-auto" />}
                </div>
              ))}
              <div ref={logsEndRef} />
            </div>
          </div>
        </div>

        {/* RIGHT COLUMN */}
        <div className="lg:col-span-8 bg-white rounded-2xl border border-zinc-200/80 shadow-sm overflow-hidden flex flex-col min-h-[700px]">

          {/* Tabs */}
          <div className="flex border-b border-zinc-100 bg-zinc-50/50">
            {tabs.map(tab => (
              <button key={tab.id} onClick={() => setActiveTab(tab.id)}
                className={`flex-1 flex items-center justify-center gap-1.5 py-3.5 px-2 text-xs font-medium transition-all border-b-2 ${
                  activeTab === tab.id
                    ? 'border-blue-600 text-blue-700 bg-white'
                    : 'border-transparent text-zinc-400 hover:text-zinc-600 hover:bg-white/60'
                }`}>
                <tab.icon className="w-3.5 h-3.5 shrink-0" />
                <span className="hidden sm:inline">{tab.label}</span>
                {tab.count != null && (
                  <span className={`px-1.5 py-0.5 rounded-full text-[10px] font-bold ${activeTab === tab.id ? 'bg-blue-100 text-blue-700' : 'bg-zinc-200 text-zinc-500'}`}>
                    {tab.count}
                  </span>
                )}
              </button>
            ))}
          </div>

          <div className="p-7 flex-1 overflow-y-auto">

            {/* ── Error Banner ── */}
            {pipelineError && !isProcessing && !isReassessing && (
              <div className="mb-5 bg-red-50 border border-red-200 rounded-xl p-4 flex items-start gap-3">
                <XCircle className="w-4 h-4 text-red-500 shrink-0 mt-0.5" />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-semibold text-red-800">{pipelineError.agent} encountered an error</p>
                  <p className="text-xs text-red-700 mt-0.5 leading-relaxed">{pipelineError.message}</p>
                </div>
                <button
                  onClick={handleRetry}
                  disabled={!isFormValid}
                  className="shrink-0 flex items-center gap-1.5 text-xs font-semibold text-red-700 bg-red-100 hover:bg-red-200 border border-red-200 px-3 py-1.5 rounded-lg transition-all disabled:opacity-40"
                >
                  <RefreshCw className="w-3 h-3" /> Retry
                </button>
              </div>
            )}

            {/* TAB 1: GRANTS */}
            {activeTab === 'grants' && (
              <div className="space-y-4">
                {(isProcessing || isReassessing) && !grants && (
                  <div className="space-y-3 animate-pulse">
                    {[1,2,3].map(i => <div key={i} className="h-36 bg-zinc-100 rounded-xl" />)}
                  </div>
                )}
                {!isProcessing && !isReassessing && !grants && !pipelineError && (
                  <div className="flex flex-col items-center justify-center text-zinc-300 mt-20 gap-3">
                    <Search className="w-10 h-10" />
                    <p className="text-sm text-zinc-400">
                      {isPipelinePaused
                        ? 'Confirm your documents in the checklist, then click Continue to search for grants.'
                        : 'Fill in your profile and run the pipeline to discover grants.'}
                    </p>
                  </div>
                )}
                {grants && grants.map((grant, idx) => (
                  <div key={idx} className="group border border-zinc-200 rounded-xl overflow-hidden hover:border-blue-300 hover:shadow-md transition-all bg-white">
                    <div className={`h-1 w-full ${grant.fit_score >= 80 ? 'bg-gradient-to-r from-emerald-400 to-emerald-500' : grant.fit_score >= 60 ? 'bg-gradient-to-r from-amber-400 to-amber-500' : 'bg-gradient-to-r from-zinc-300 to-zinc-400'}`} />
                    <div className="p-5">
                      <div className="flex justify-between items-start gap-3 mb-3">
                        <div className="flex items-start gap-3">
                          <span className="w-6 h-6 rounded-full bg-zinc-100 text-zinc-500 text-xs font-bold flex items-center justify-center shrink-0 mt-0.5">{idx + 1}</span>
                          <div>
                            <h3 className="font-bold text-zinc-900 group-hover:text-blue-700 transition-colors leading-snug">{grant.name}</h3>
                            <p className="text-zinc-400 text-xs mt-0.5">{grant.funder} · <span className="capitalize">{grant.grant_type?.replace('_', ' ')}</span></p>
                          </div>
                        </div>
                        <span className={`shrink-0 text-sm font-bold px-2.5 py-1 rounded-full ${grant.fit_score >= 80 ? 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200' : grant.fit_score >= 60 ? 'bg-amber-50 text-amber-700 ring-1 ring-amber-200' : 'bg-zinc-100 text-zinc-600'}`}>
                          {grant.fit_score}% fit
                        </span>
                      </div>
                      <div className="grid grid-cols-2 gap-3 mb-3 p-3 bg-zinc-50 rounded-lg text-sm">
                        <div><p className="text-[10px] text-zinc-400 uppercase tracking-wider font-semibold mb-0.5">Amount</p><p className="font-semibold text-zinc-800">{grant.amount_text}</p></div>
                        <div><p className="text-[10px] text-zinc-400 uppercase tracking-wider font-semibold mb-0.5">Deadline</p><p className="font-semibold text-zinc-800">{grant.deadline ?? 'See listing'}</p></div>
                      </div>
                      <p className="text-xs text-zinc-500 flex gap-1.5 items-start">
                        <ChevronRight className="w-3.5 h-3.5 text-blue-400 shrink-0 mt-0.5" />
                        {grant.fit_reason}
                      </p>
                      {grant.url && (
                        <a href={grant.url} target="_blank" rel="noreferrer" className="mt-3 inline-flex items-center gap-1 text-xs text-blue-600 hover:text-blue-800 font-medium">
                          <ExternalLink className="w-3 h-3" /> View grant
                        </a>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* TAB 2: DOCUMENT CHECKLIST */}
            {activeTab === 'documents' && (
              <div className="max-w-2xl mx-auto space-y-6">
                {!docChecklist ? (
                  <div className="flex flex-col items-center justify-center text-zinc-300 mt-20 gap-3">
                    {isProcessing
                      ? <><Loader2 className="w-8 h-8 animate-spin text-purple-400" /><p className="text-sm text-zinc-400">Building your document checklist...</p></>
                      : <><ClipboardList className="w-10 h-10" /><p className="text-sm text-zinc-400">Run the pipeline to get your personalized document checklist.</p></>
                    }
                  </div>
                ) : (
                  <>
                    {/* Paused call-to-action banner */}
                    {isPipelinePaused && (
                      <div className="bg-blue-50 border border-blue-200 rounded-xl p-4 flex items-start gap-3">
                        <div className="w-5 h-5 rounded-full bg-blue-500 flex items-center justify-center shrink-0 mt-0.5">
                          <span className="text-white text-[10px] font-bold">2</span>
                        </div>
                        <div>
                          <p className="text-sm font-semibold text-blue-900">Grants found — your turn!</p>
                          <p className="text-xs text-blue-700 mt-0.5 leading-relaxed">Check off the documents you already have below, then click <strong>Continue &amp; Check Eligibility</strong> to run the eligibility check and generate your draft proposal.</p>
                        </div>
                      </div>
                    )}

                    <div className="bg-purple-50 border border-purple-100 rounded-xl p-4 flex items-start gap-3">
                      <ClipboardList className="w-4 h-4 text-purple-500 shrink-0 mt-0.5" />
                      <p className="text-sm text-purple-900 leading-relaxed">{docChecklist.org_summary}</p>
                    </div>

                    <div className="flex items-center justify-between">
                      <p className="text-xs text-zinc-400">Check off the documents you currently have, then continue.</p>
                      {confirmedDocs.length > 0 && (
                        <span className="text-xs font-semibold text-purple-700 bg-purple-50 border border-purple-200 px-2.5 py-1 rounded-full">
                          {confirmedDocs.length} confirmed
                        </span>
                      )}
                    </div>

                    {/* Required Documents */}
                    {docChecklist.required_documents?.length > 0 && (
                      <div>
                        <div className="flex items-center gap-2 mb-3">
                          <h3 className="text-sm font-bold text-zinc-900">Required Documents</h3>
                          <span className="text-[10px] font-semibold bg-red-50 text-red-600 border border-red-100 px-2 py-0.5 rounded-full uppercase tracking-wide">Needed for most grants</span>
                        </div>
                        <div className="space-y-2">
                          {[...docChecklist.required_documents].sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99)).map(doc => {
                            const checked = confirmedDocs.includes(doc.name);
                            return (
                              <button key={doc.name} type="button" onClick={() => toggleDoc(doc.name)}
                                className={`w-full text-left flex items-start gap-3 p-3.5 rounded-xl border transition-all ${checked ? 'bg-emerald-50 border-emerald-200 shadow-sm' : 'bg-white border-zinc-200 hover:border-zinc-300'}`}>
                                <div className="shrink-0 mt-0.5">
                                  {checked ? <CheckSquare className="w-4 h-4 text-emerald-600" /> : <Square className="w-4 h-4 text-zinc-300" />}
                                </div>
                                <div className="min-w-0 flex-1">
                                  <div className="flex items-center gap-2 flex-wrap">
                                    <span className="text-[10px] font-bold text-zinc-400">#{doc.rank}</span>
                                    <p className={`text-sm font-semibold leading-snug ${checked ? 'text-emerald-800' : 'text-zinc-800'}`}>{doc.name}</p>
                                  </div>
                                  <p className="text-xs text-zinc-500 mt-0.5 leading-relaxed">{doc.description}</p>
                                  <p className="text-[11px] text-zinc-400 mt-1 italic">{doc.reason}</p>
                                </div>
                              </button>
                            );
                          })}
                        </div>
                      </div>
                    )}

                    {/* Suggested Documents */}
                    {docChecklist.suggested_documents?.length > 0 && (
                      <div>
                        <div className="flex items-center gap-2 mb-3">
                          <h3 className="text-sm font-bold text-zinc-900">Suggested Documents</h3>
                          <span className="text-[10px] font-semibold bg-amber-50 text-amber-600 border border-amber-100 px-2 py-0.5 rounded-full uppercase tracking-wide">Some grants require these</span>
                        </div>
                        <div className="space-y-2">
                          {[...docChecklist.suggested_documents].sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99)).map(doc => {
                            const checked = confirmedDocs.includes(doc.name);
                            return (
                              <button key={doc.name} type="button" onClick={() => toggleDoc(doc.name)}
                                className={`w-full text-left flex items-start gap-3 p-3.5 rounded-xl border transition-all ${checked ? 'bg-blue-50 border-blue-200 shadow-sm' : 'bg-white border-zinc-200 hover:border-zinc-300'}`}>
                                <div className="shrink-0 mt-0.5">
                                  {checked ? <CheckSquare className="w-4 h-4 text-blue-600" /> : <Square className="w-4 h-4 text-zinc-300" />}
                                </div>
                                <div className="min-w-0 flex-1">
                                  <div className="flex items-center gap-2 flex-wrap">
                                    <span className="text-[10px] font-bold text-zinc-400">#{doc.rank}</span>
                                    <p className={`text-sm font-semibold leading-snug ${checked ? 'text-blue-800' : 'text-zinc-800'}`}>{doc.name}</p>
                                  </div>
                                  <p className="text-xs text-zinc-500 mt-0.5 leading-relaxed">{doc.description}</p>
                                  <p className="text-[11px] text-zinc-400 mt-1 italic">{doc.reason}</p>
                                </div>
                              </button>
                            );
                          })}
                        </div>
                      </div>
                    )}

                    {/* Continue / Re-assess button */}
                    {(() => {
                      const requiredDocs = docChecklist.required_documents ?? [];
                      const allRequiredConfirmed = requiredDocs.length === 0 || requiredDocs.every(d => confirmedDocs.includes(d.name));
                      const remaining = requiredDocs.filter(d => !confirmedDocs.includes(d.name)).length;
                      return (
                        <div className="pt-2 border-t border-zinc-100">
                          <button type="button" onClick={handleReassess}
                            disabled={isReassessing || isProcessing || !allRequiredConfirmed}
                            className="w-full bg-gradient-to-r from-purple-600 to-purple-700 hover:from-purple-500 hover:to-purple-600 text-white font-semibold py-3 rounded-xl flex items-center justify-center gap-2 disabled:opacity-40 disabled:cursor-not-allowed transition-all shadow-md shadow-purple-500/20">
                            {isReassessing
                              ? <><Loader2 className="w-4 h-4 animate-spin" /> Running eligibility check...</>
                              : <><RefreshCw className="w-4 h-4" /> Continue &amp; Check Eligibility</>
                            }
                          </button>
                          {isReassessing && (
                            <div className="mt-2 w-full bg-purple-100 rounded-full h-1.5 overflow-hidden">
                              <div className="h-full bg-purple-500 rounded-full"
                                style={{ width: '40%', animation: 'indeterminate 1.4s ease-in-out infinite' }} />
                            </div>
                          )}
                          {!allRequiredConfirmed && !isReassessing && (
                            <p className="text-center text-[11px] text-amber-600 mt-2 font-medium">
                              {remaining} required document{remaining !== 1 ? 's' : ''} still need{remaining === 1 ? 's' : ''} to be checked off
                            </p>
                          )}
                        </div>
                      );
                    })()}
                  </>
                )}
              </div>
            )}

            {/* TAB 3: READINESS */}
            {activeTab === 'readiness' && (
              <div className="max-w-2xl mx-auto space-y-5">
                {!readiness ? (
                  <div className="flex flex-col items-center justify-center text-zinc-300 mt-20 gap-3">
                    {isProcessing ? <Loader2 className="w-8 h-8 animate-spin text-blue-400" /> : <AlertCircle className="w-10 h-10" />}
                    <p className="text-sm text-zinc-400">{isProcessing ? 'Checking eligibility for each grant…' : 'Awaiting eligibility results.'}</p>
                  </div>
                ) : (
                  <>
                    {isReassessing && (
                      <div className="bg-purple-50 border border-purple-100 rounded-xl p-3 flex items-center gap-2">
                        <Loader2 className="w-3.5 h-3.5 text-purple-500 animate-spin shrink-0" />
                        <p className="text-xs text-purple-800">Re-assessing with your confirmed documents...</p>
                      </div>
                    )}
                    {readiness.map((r, idx) => (
                      <div key={idx} className="border border-zinc-200 rounded-xl overflow-hidden shadow-sm">
                        <div className={`h-1 ${r.eligibility === 'likely_eligible' ? 'bg-emerald-400' : r.eligibility === 'maybe' ? 'bg-amber-400' : 'bg-red-400'}`} />
                        <div className="px-5 py-4 bg-zinc-50/60 border-b border-zinc-100 flex items-center justify-between gap-3">
                          <h3 className="font-semibold text-zinc-900 text-sm leading-snug">{r.grant}</h3>
                          <span className={`shrink-0 px-2.5 py-1 rounded-full text-xs font-semibold ${r.eligibility === 'likely_eligible' ? 'bg-emerald-100 text-emerald-700' : r.eligibility === 'maybe' ? 'bg-amber-100 text-amber-700' : 'bg-red-100 text-red-700'}`}>
                            {r.eligibility === 'likely_eligible' ? 'Likely Eligible' : r.eligibility === 'maybe' ? 'Maybe' : 'Not Eligible'}
                          </span>
                        </div>
                        <div className="p-5 space-y-4">
                          <div>
                            <div className="flex justify-between text-xs mb-1.5">
                              <span className="text-zinc-400 font-medium">Readiness score</span>
                              <span className="font-bold text-zinc-900">{r.readiness_score} / 100</span>
                            </div>
                            <div className="w-full bg-zinc-100 rounded-full h-2 overflow-hidden">
                              <div className={`h-full rounded-full transition-all duration-700 ${r.readiness_score > 75 ? 'bg-emerald-500' : r.readiness_score > 40 ? 'bg-amber-400' : 'bg-red-400'}`} style={{ width: `${r.readiness_score}%` }} />
                            </div>
                          </div>
                          <p className="text-sm text-zinc-600 leading-relaxed">{r.verdict}</p>
                          {r.hard_blockers?.length > 0 && (
                            <div>
                              <p className="text-[10px] font-bold uppercase tracking-widest text-red-500 mb-2 flex items-center gap-1"><AlertTriangle className="w-3 h-3" /> Hard Blockers</p>
                              <div className="space-y-1.5">{r.hard_blockers.map((b, i) => <div key={i} className="text-xs bg-red-50 text-red-800 px-3 py-2 rounded-lg border border-red-100 leading-relaxed">{b}</div>)}</div>
                            </div>
                          )}
                          {r.soft_blockers?.length > 0 && (
                            <div>
                              <p className="text-[10px] font-bold uppercase tracking-widest text-amber-500 mb-2 flex items-center gap-1"><AlertTriangle className="w-3 h-3" /> Soft Blockers</p>
                              <div className="space-y-1.5">{r.soft_blockers.map((b, i) => <div key={i} className="text-xs bg-amber-50 text-amber-800 px-3 py-2 rounded-lg border border-amber-100 leading-relaxed">{b}</div>)}</div>
                            </div>
                          )}
                          {r.missing_documents?.length > 0 && (
                            <div>
                              <p className="text-[10px] font-bold uppercase tracking-widest text-zinc-400 mb-2 flex items-center gap-1"><FileText className="w-3 h-3" /> Missing Documents</p>
                              <div className="space-y-1.5">
                                {r.missing_documents.map((d, i) => (
                                  <div key={i} className="text-xs bg-zinc-50 text-zinc-700 px-3 py-2 rounded-lg border border-zinc-200 flex items-center gap-2">
                                    <Square className="w-3 h-3 text-zinc-300 shrink-0" />{d}
                                  </div>
                                ))}
                              </div>
                              <button type="button" onClick={() => setActiveTab('documents')}
                                className="mt-3 text-xs text-purple-600 hover:text-purple-800 font-medium flex items-center gap-1">
                                <ClipboardList className="w-3 h-3" /> Confirm these in Document Checklist
                              </button>
                            </div>
                          )}
                        </div>
                      </div>
                    ))}
                  </>
                )}
              </div>
            )}

            {/* TAB 4: APPLICATION QUESTIONS */}
            {activeTab === 'draft' && (
              <div className="max-w-2xl mx-auto pb-12">
                {!applicationResult ? (
                  <div className="flex flex-col items-center justify-center text-zinc-300 mt-20 gap-3">
                    {isReassessing ? <Loader2 className="w-8 h-8 animate-spin text-emerald-400" /> : <FileText className="w-10 h-10" />}
                    <p className="text-sm text-zinc-400">{isReassessing ? 'Agent 4 is fetching application questions…' : 'Complete eligibility check to see application questions.'}</p>
                  </div>
                ) : (
                  <>
                    {/* Grant header card */}
                    <div className="border border-zinc-200 rounded-xl overflow-hidden shadow-sm mb-6">
                      <div className={`h-1 w-full ${applicationResult.eligibility === 'likely_eligible' ? 'bg-emerald-400' : applicationResult.eligibility === 'maybe' ? 'bg-amber-400' : 'bg-red-400'}`} />
                      <div className="p-5">
                        <div className="flex items-start justify-between gap-3 mb-3">
                          <div>
                            <h3 className="font-bold text-zinc-900 leading-snug">{applicationResult.grant_name}</h3>
                            <p className="text-zinc-400 text-xs mt-0.5">{applicationResult.grant_funder} · {applicationResult.grant_amount}</p>
                          </div>
                          <span className={`shrink-0 px-2.5 py-1 rounded-full text-xs font-semibold ${applicationResult.eligibility === 'likely_eligible' ? 'bg-emerald-100 text-emerald-700' : applicationResult.eligibility === 'maybe' ? 'bg-amber-100 text-amber-700' : 'bg-red-100 text-red-700'}`}>
                            {applicationResult.eligibility_label}
                          </span>
                        </div>
                        <div className="flex items-center gap-2 mb-3">
                          <div className="flex-1 bg-zinc-100 rounded-full h-2 overflow-hidden">
                            <div className={`h-full rounded-full ${applicationResult.readiness_score > 75 ? 'bg-emerald-500' : applicationResult.readiness_score > 40 ? 'bg-amber-400' : 'bg-red-400'}`}
                              style={{ width: `${applicationResult.readiness_score}%` }} />
                          </div>
                          <span className="text-xs font-bold text-zinc-600 shrink-0">Readiness {applicationResult.readiness_score}/100</span>
                        </div>
                        {applicationResult.verdict && (
                          <p className="text-xs text-zinc-500 leading-relaxed mb-2">{applicationResult.verdict}</p>
                        )}
                        {applicationResult.hard_blockers?.length > 0 && (
                          <div className="mt-2 space-y-1">
                            <p className="text-[10px] font-bold uppercase tracking-widest text-red-500 flex items-center gap-1"><AlertTriangle className="w-3 h-3" /> Hard Blockers</p>
                            {applicationResult.hard_blockers.map((b, i) => (
                              <div key={i} className="text-xs bg-red-50 text-red-800 px-3 py-1.5 rounded-lg border border-red-100">{b}</div>
                            ))}
                          </div>
                        )}
                        {applicationResult.grant_url && (
                          <a href={applicationResult.grant_url} target="_blank" rel="noreferrer"
                            className="mt-3 inline-flex items-center gap-1 text-xs text-blue-600 hover:text-blue-800 font-medium">
                            <ExternalLink className="w-3 h-3" /> View grant page
                          </a>
                        )}
                      </div>
                    </div>

                    {/* Application Q&A */}
                    <div className="flex justify-between items-center mb-4">
                      <div>
                        <h3 className="font-bold text-zinc-900">Application Q&amp;A</h3>
                        <p className="text-[11px] text-zinc-400 mt-0.5">
                          {applicationResult.questions_source === 'scraped'
                            ? `${applicationResult.qa_pairs?.length} questions scraped from the grant page`
                            : `${applicationResult.qa_pairs?.length} standard questions (grant page had none)`}
                        </p>
                      </div>
                      <button onClick={copyToClipboard} className="text-xs font-medium flex items-center gap-1.5 text-zinc-500 hover:text-zinc-900 bg-zinc-100 hover:bg-zinc-200 px-3 py-1.5 rounded-lg transition-all">
                        <Copy className="w-3.5 h-3.5" /> Copy all
                      </button>
                    </div>

                    <div className="space-y-4">
                      {(applicationResult.qa_pairs || []).map((pair, i) => (
                        <div key={i} className="border border-zinc-200 rounded-xl overflow-hidden bg-white">
                          <div className="flex gap-3 px-4 py-3 bg-zinc-50 border-b border-zinc-100">
                            <span className="shrink-0 w-5 h-5 rounded-full bg-blue-100 text-blue-600 text-[10px] font-bold flex items-center justify-center mt-0.5">{i + 1}</span>
                            <p className="text-sm font-semibold text-zinc-800 leading-snug">{pair.question}</p>
                          </div>
                          <div className="px-4 py-3">
                            <p className="text-sm text-zinc-600 leading-relaxed">{pair.answer || <span className="text-zinc-300 italic">No answer generated.</span>}</p>
                          </div>
                        </div>
                      ))}
                    </div>
                  </>
                )}
              </div>
            )}

          </div>
        </div>
      </main>
    </div>
  );
}
