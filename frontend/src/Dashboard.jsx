import React, { useState, useEffect } from 'react';
import {
  Sparkles, LogOut, LayoutDashboard, Loader2, AlertCircle,
  AlertTriangle, ChevronRight, BookmarkPlus, BookmarkCheck, RefreshCw,
  ArrowLeft,
} from 'lucide-react';
import { supabase } from './supabaseClient';

const ELIGIBILITY_STYLES = {
  likely_eligible: { bar: 'bg-emerald-400', badge: 'bg-emerald-100 text-emerald-700', label: 'Likely Eligible' },
  maybe:           { bar: 'bg-amber-400',   badge: 'bg-amber-100 text-amber-700',     label: 'Maybe'          },
  not_eligible:    { bar: 'bg-red-400',     badge: 'bg-red-100 text-red-700',         label: 'Not Eligible'   },
};

export default function Dashboard({ session, onNavigate }) {
  const [grants, setGrants] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [activeTab, setActiveTab] = useState('all');
  const [togglingId, setTogglingId] = useState(null);

  const fetchGrants = async () => {
    setLoading(true);
    setError(null);
    const { data, error } = await supabase
      .from('grant_readiness')
      .select('*')
      .eq('user_id', session.user.id)
      .order('created_at', { ascending: false });

    if (error) {
      setError(error.message);
    } else {
      setGrants(data ?? []);
    }
    setLoading(false);
  };

  useEffect(() => {
    fetchGrants();
  }, []);

  const toggleApplying = async (grant) => {
    const next = !grant.applying;
    setTogglingId(grant.id);
    const { error } = await supabase
      .from('grant_readiness')
      .update({ applying: next })
      .eq('id', grant.id);

    if (!error) {
      setGrants(prev => prev.map(g => g.id === grant.id ? { ...g, applying: next } : g));
    }
    setTogglingId(null);
  };

  const displayed = activeTab === 'applying' ? grants.filter(g => g.applying) : grants;
  const applyingCount = grants.filter(g => g.applying).length;

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-blue-50/30 to-zinc-100 text-zinc-900 font-sans selection:bg-blue-200">

      {/* Header */}
      <header className="bg-white/80 backdrop-blur-md border-b border-zinc-200/80 sticky top-0 z-20 shadow-sm">
        <div className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="bg-gradient-to-br from-blue-500 to-blue-700 p-2 rounded-xl text-white shadow-md shadow-blue-500/20">
              <Sparkles className="w-4 h-4" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight leading-none">
                GrantMatch<span className="text-blue-600">.ai</span>
              </h1>
              <p className="text-[11px] text-zinc-500 font-medium mt-0.5 uppercase tracking-wider">My Dashboard</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={() => onNavigate('app')}
              className="flex items-center gap-1.5 text-xs font-semibold text-zinc-600 hover:text-blue-700 bg-white border border-zinc-200 px-3.5 py-1.5 rounded-full transition-all hover:border-blue-200 hover:shadow-sm"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              Back to Finder
            </button>
            <div className="hidden sm:flex items-center gap-2 text-xs font-medium text-zinc-600 bg-zinc-100/80 border border-zinc-200/80 px-3 py-1.5 rounded-full">
              <div className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse shadow-[0_0_8px_rgba(16,185,129,0.6)]" />
              {session?.user?.email ?? 'User'}
            </div>
            <button
              onClick={() => supabase.auth.signOut()}
              title="Sign out"
              className="flex items-center gap-1.5 text-xs font-semibold text-zinc-600 hover:text-red-600 bg-white border border-zinc-200 px-3.5 py-1.5 rounded-full transition-all hover:border-red-200 hover:bg-red-50"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Sign out</span>
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-6 py-8">

        {/* Page heading */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-8">
          <div className="flex items-center gap-4">
            <div className="w-12 h-12 bg-white rounded-2xl border border-zinc-200 flex items-center justify-center shadow-sm">
              <LayoutDashboard className="w-6 h-6 text-blue-600" />
            </div>
            <div>
              <h2 className="text-xl font-bold text-zinc-900 tracking-tight">Saved Grants</h2>
              <p className="text-sm text-zinc-500 mt-0.5">{grants.length} total saved · <span className="text-blue-600 font-medium">{applyingCount} marked to apply</span></p>
            </div>
          </div>
          <button
            onClick={fetchGrants}
            className="flex items-center gap-2 text-sm font-semibold text-zinc-700 hover:text-zinc-900 bg-white border border-zinc-200 px-4 py-2 rounded-xl transition-all shadow-sm hover:shadow-md active:scale-95"
          >
            <RefreshCw className="w-4 h-4" />
            Refresh List
          </button>
        </div>

        {/* Main Content Card */}
        <div className="bg-white rounded-3xl border border-zinc-200/80 shadow-sm overflow-hidden flex flex-col min-h-[500px]">

          {/* Tabs */}
          <div className="flex border-b border-zinc-100 bg-zinc-50/50 p-2 gap-2">
            {[
              { id: 'all',      label: 'All Saved Grants',  count: grants.length, icon: LayoutDashboard },
              { id: 'applying', label: 'Applying To', count: applyingCount, icon: BookmarkCheck },
            ].map(tab => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex-1 flex items-center justify-center gap-2 py-3 px-4 text-sm font-semibold rounded-xl transition-all ${
                  activeTab === tab.id
                    ? 'bg-white text-blue-700 shadow-sm border border-zinc-200/60'
                    : 'text-zinc-500 hover:text-zinc-700 hover:bg-zinc-100/50'
                }`}
              >
                <tab.icon className={`w-4 h-4 ${activeTab === tab.id ? 'text-blue-600' : 'text-zinc-400'}`} />
                {tab.label}
                <span className={`ml-1 px-2 py-0.5 rounded-full text-[11px] font-bold ${activeTab === tab.id ? 'bg-blue-100 text-blue-700' : 'bg-zinc-200 text-zinc-500'}`}>
                  {tab.count}
                </span>
              </button>
            ))}
          </div>

          <div className="p-6 md:p-8 flex-1 bg-zinc-50/30">

            {/* Loading State */}
            {loading && (
              <div className="h-full flex flex-col items-center justify-center py-20 gap-4">
                <Loader2 className="w-8 h-8 animate-spin text-blue-500" />
                <span className="text-sm font-medium text-zinc-500">Syncing your grants...</span>
              </div>
            )}

            {/* Error State */}
            {!loading && error && (
              <div className="h-full flex flex-col items-center justify-center py-20 gap-4 max-w-md mx-auto text-center">
                <div className="w-12 h-12 bg-red-50 rounded-full flex items-center justify-center mb-2">
                  <AlertCircle className="w-6 h-6 text-red-500" />
                </div>
                <h3 className="text-lg font-bold text-zinc-900">Connection Error</h3>
                <p className="text-sm text-zinc-500 leading-relaxed">{error}</p>
                <button onClick={fetchGrants} className="mt-2 text-sm font-semibold text-white bg-zinc-900 px-5 py-2.5 rounded-xl hover:bg-zinc-800 transition-colors">
                  Try Again
                </button>
              </div>
            )}

            {/* Empty State */}
            {!loading && !error && displayed.length === 0 && (
              <div className="h-full flex flex-col items-center justify-center py-20 gap-4 max-w-md mx-auto text-center">
                <div className="w-16 h-16 bg-blue-50/50 rounded-3xl flex items-center justify-center mb-2 border border-blue-100">
                  {activeTab === 'applying' ? <BookmarkPlus className="w-8 h-8 text-blue-400" /> : <LayoutDashboard className="w-8 h-8 text-blue-400" />}
                </div>
                <h3 className="text-lg font-bold text-zinc-900">
                  {activeTab === 'applying' ? 'No applications started' : 'Your dashboard is empty'}
                </h3>
                <p className="text-sm text-zinc-500 leading-relaxed">
                  {activeTab === 'applying'
                    ? 'You haven\'t marked any grants as "Applying To". Click the bookmark icon on a saved grant to move it here.'
                    : 'You haven\'t saved any grants yet. Run the Grant Finder to discover and save opportunities.'}
                </p>
                {activeTab === 'all' && (
                  <button
                    onClick={() => onNavigate('app')}
                    className="mt-4 flex items-center gap-2 text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 px-6 py-3 rounded-xl transition-all shadow-md shadow-blue-600/20"
                  >
                    <Search className="w-4 h-4" /> Go to Grant Finder
                  </button>
                )}
              </div>
            )}

            {/* Grant List */}
            {!loading && !error && displayed.length > 0 && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                {displayed.map((grant) => {
                  const style = ELIGIBILITY_STYLES[grant.eligibility] ?? ELIGIBILITY_STYLES['maybe'];
                  const isToggling = togglingId === grant.id;
                  
                  return (
                    <div key={grant.id} className="group flex flex-col border border-zinc-200/80 rounded-2xl overflow-hidden hover:border-blue-300 hover:shadow-xl hover:shadow-blue-500/5 transition-all bg-white">
                      <div className={`h-1.5 w-full ${style.bar}`} />
                      <div className="p-6 flex-1 flex flex-col">

                        {/* Header Row */}
                        <div className="flex items-start justify-between gap-4 mb-5">
                          <div>
                            <span className={`inline-block mb-2 text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-md ${style.badge}`}>
                              {style.label}
                            </span>
                            <h3 className="text-base font-bold text-zinc-900 group-hover:text-blue-700 transition-colors leading-snug">
                              {grant.grant_name}
                            </h3>
                            <p className="text-zinc-500 text-xs mt-1 font-medium">{grant.grant_funder}</p>
                          </div>
                          
                          {/* Apply Toggle Button */}
                          <button
                            onClick={() => toggleApplying(grant)}
                            disabled={isToggling}
                            title={grant.applying ? 'Remove from applying list' : 'Mark as applying'}
                            className={`shrink-0 p-2.5 rounded-xl border transition-all active:scale-90 ${
                              grant.applying
                                ? 'bg-blue-50 border-blue-200 text-blue-600 shadow-inner'
                                : 'bg-white border-zinc-200 text-zinc-400 hover:bg-zinc-50 hover:text-zinc-600 hover:border-zinc-300 shadow-sm'
                            }`}
                          >
                            {isToggling
                              ? <Loader2 className="w-5 h-5 animate-spin" />
                              : grant.applying
                                ? <BookmarkCheck className="w-5 h-5" />
                                : <BookmarkPlus className="w-5 h-5" />
                            }
                          </button>
                        </div>

                        {/* Stats Grid */}
                        <div className="grid grid-cols-2 gap-px bg-zinc-100 rounded-xl overflow-hidden border border-zinc-100 mb-5">
                          <div className="bg-zinc-50 p-3">
                            <p className="text-[10px] text-zinc-400 uppercase tracking-widest font-bold mb-1">Amount</p>
                            <p className="font-semibold text-zinc-900 text-sm">{grant.grant_amount_text ?? 'Variable'}</p>
                          </div>
                          <div className="bg-zinc-50 p-3">
                            <p className="text-[10px] text-zinc-400 uppercase tracking-widest font-bold mb-1">Readiness</p>
                            <div className="flex items-center gap-2">
                              <div className="flex-1 bg-zinc-200 rounded-full h-1.5 overflow-hidden">
                                <div
                                  className={`h-full rounded-full transition-all duration-1000 ${(grant.readiness_score ?? 0) > 75 ? 'bg-emerald-500' : (grant.readiness_score ?? 0) > 40 ? 'bg-amber-400' : 'bg-red-400'}`}
                                  style={{ width: `${grant.readiness_score ?? 0}%` }}
                                />
                              </div>
                              <span className="text-xs font-bold text-zinc-700">{grant.readiness_score ?? 0}%</span>
                            </div>
                          </div>
                        </div>

                        {/* Blockers & Details (Pushed to bottom) */}
                        <div className="mt-auto space-y-3">
                          {grant.verdict && (
                            <div className="flex items-start gap-2 text-xs text-zinc-600 bg-zinc-50 p-3 rounded-xl border border-zinc-100">
                              <ChevronRight className="w-4 h-4 text-blue-500 shrink-0" />
                              <span className="leading-relaxed">{grant.verdict}</span>
                            </div>
                          )}

                          {grant.hard_blockers?.length > 0 && (
                            <div className="bg-red-50 border border-red-100 p-3 rounded-xl">
                              <p className="text-[10px] font-bold uppercase tracking-widest text-red-600 mb-2 flex items-center gap-1.5">
                                <AlertTriangle className="w-3.5 h-3.5" /> Hard Blockers
                              </p>
                              <div className="flex flex-col gap-1.5">
                                {grant.hard_blockers.map((b, i) => (
                                  <div key={i} className="text-xs font-medium text-red-800 flex items-start gap-1.5">
                                    <span className="w-1 h-1 rounded-full bg-red-400 mt-1.5 shrink-0" />
                                    {b}
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}

                          {grant.draft && (
                            <details className="group/draft">
                              <summary className="text-xs font-bold text-blue-600 cursor-pointer hover:text-blue-800 flex items-center gap-1.5 list-none p-2 rounded-lg hover:bg-blue-50 transition-colors w-fit">
                                <FileText className="w-4 h-4" /> 
                                View AI Draft Proposal
                              </summary>
                              <div className="mt-2 p-4 bg-zinc-900 rounded-xl border border-zinc-800 text-xs text-zinc-300 leading-relaxed whitespace-pre-wrap max-h-48 overflow-y-auto font-mono">
                                {grant.draft}
                              </div>
                            </details>
                          )}
                        </div>

                      </div>
                    </div>
                  );
                })}
              </div>
            )}

          </div>
        </div>
      </main>
    </div>
  );
}
