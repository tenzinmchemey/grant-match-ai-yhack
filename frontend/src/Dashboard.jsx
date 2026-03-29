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
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-blue-50/30 to-zinc-100 text-zinc-900 font-sans">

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
              <p className="text-[11px] text-zinc-400 mt-0.5">My Grant Dashboard</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={() => onNavigate('app')}
              className="flex items-center gap-1.5 text-xs font-medium text-zinc-600 hover:text-blue-600 bg-zinc-50 border border-zinc-200 px-3 py-1.5 rounded-full transition-colors"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              Back to Finder
            </button>
            <div className="flex items-center gap-2 text-xs font-medium text-zinc-500 bg-zinc-50 border border-zinc-200 px-3 py-1.5 rounded-full">
              <div className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
              {session?.user?.email}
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

      <main className="max-w-5xl mx-auto px-6 py-8">

        {/* Page heading */}
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 bg-blue-50 rounded-xl flex items-center justify-center">
              <LayoutDashboard className="w-5 h-5 text-blue-600" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-zinc-900">Saved Grants</h2>
              <p className="text-xs text-zinc-400">{grants.length} total · {applyingCount} marked to apply</p>
            </div>
          </div>
          <button
            onClick={fetchGrants}
            className="flex items-center gap-1.5 text-xs font-medium text-zinc-500 hover:text-zinc-900 bg-white border border-zinc-200 px-3 py-1.5 rounded-lg transition-colors"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>
        </div>

        {/* Card with tabs */}
        <div className="bg-white rounded-2xl border border-zinc-200/80 shadow-sm overflow-hidden">

          {/* Tabs */}
          <div className="flex border-b border-zinc-100 bg-zinc-50/50">
            {[
              { id: 'all',      label: 'All Grants',  count: grants.length },
              { id: 'applying', label: 'Applying To', count: applyingCount },
            ].map(tab => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex-1 flex items-center justify-center gap-2 py-3.5 px-4 text-sm font-medium transition-all border-b-2 ${
                  activeTab === tab.id
                    ? 'border-blue-600 text-blue-700 bg-white'
                    : 'border-transparent text-zinc-400 hover:text-zinc-600 hover:bg-white/60'
                }`}
              >
                {tab.id === 'applying'
                  ? <BookmarkCheck className="w-4 h-4" />
                  : <LayoutDashboard className="w-4 h-4" />
                }
                {tab.label}
                <span className={`px-1.5 py-0.5 rounded-full text-[10px] font-bold ${activeTab === tab.id ? 'bg-blue-100 text-blue-700' : 'bg-zinc-200 text-zinc-500'}`}>
                  {tab.count}
                </span>
              </button>
            ))}
          </div>

          <div className="p-6">

            {/* Loading */}
            {loading && (
              <div className="flex items-center justify-center py-20 gap-3 text-zinc-400">
                <Loader2 className="w-5 h-5 animate-spin" />
                <span className="text-sm">Loading your grants…</span>
              </div>
            )}

            {/* Error */}
            {!loading && error && (
              <div className="flex flex-col items-center justify-center py-20 gap-3">
                <AlertCircle className="w-8 h-8 text-red-400" />
                <p className="text-sm text-red-500">{error}</p>
                <button onClick={fetchGrants} className="text-xs text-blue-600 underline">Try again</button>
              </div>
            )}

            {/* Empty state */}
            {!loading && !error && displayed.length === 0 && (
              <div className="flex flex-col items-center justify-center py-20 gap-3 text-zinc-300">
                {activeTab === 'applying' ? <BookmarkPlus className="w-10 h-10" /> : <LayoutDashboard className="w-10 h-10" />}
                <p className="text-sm text-zinc-400">
                  {activeTab === 'applying'
                    ? 'No grants marked to apply yet. Click the bookmark icon on any grant.'
                    : 'No saved grants yet. Run the grant finder to get started.'}
                </p>
                {activeTab === 'all' && (
                  <button
                    onClick={() => onNavigate('app')}
                    className="mt-2 text-xs font-medium text-blue-600 hover:text-blue-800 bg-blue-50 border border-blue-200 px-4 py-2 rounded-lg transition-colors"
                  >
                    Go to Grant Finder
                  </button>
                )}
              </div>
            )}

            {/* Grant list */}
            {!loading && !error && displayed.length > 0 && (
              <div className="space-y-4">
                {displayed.map((grant) => {
                  const style = ELIGIBILITY_STYLES[grant.eligibility] ?? ELIGIBILITY_STYLES['maybe'];
                  const isToggling = togglingId === grant.id;
                  return (
                    <div key={grant.id} className="group border border-zinc-200 rounded-xl overflow-hidden hover:border-blue-300 hover:shadow-md transition-all bg-white">
                      <div className={`h-1 w-full ${style.bar}`} />
                      <div className="p-5">

                        {/* Row: name + badges */}
                        <div className="flex items-start justify-between gap-3 mb-3">
                          <div>
                            <h3 className="font-bold text-zinc-900 group-hover:text-blue-700 transition-colors leading-snug">
                              {grant.grant_name}
                            </h3>
                            <p className="text-zinc-400 text-xs mt-0.5">{grant.grant_funder}</p>
                          </div>
                          <div className="flex items-center gap-2 shrink-0">
                            <span className={`text-xs font-semibold px-2.5 py-1 rounded-full ${style.badge}`}>
                              {style.label}
                            </span>
                            {/* Apply toggle */}
                            <button
                              onClick={() => toggleApplying(grant)}
                              disabled={isToggling}
                              title={grant.applying ? 'Remove from applying list' : 'Mark as applying'}
                              className={`p-1.5 rounded-lg border transition-all ${
                                grant.applying
                                  ? 'bg-blue-50 border-blue-200 text-blue-600 hover:bg-red-50 hover:border-red-200 hover:text-red-500'
                                  : 'bg-zinc-50 border-zinc-200 text-zinc-400 hover:bg-blue-50 hover:border-blue-200 hover:text-blue-600'
                              }`}
                            >
                              {isToggling
                                ? <Loader2 className="w-4 h-4 animate-spin" />
                                : grant.applying
                                  ? <BookmarkCheck className="w-4 h-4" />
                                  : <BookmarkPlus className="w-4 h-4" />
                              }
                            </button>
                          </div>
                        </div>

                        {/* Stats */}
                        <div className="grid grid-cols-3 gap-3 mb-3 p-3 bg-zinc-50 rounded-lg">
                          <div>
                            <p className="text-[10px] text-zinc-400 uppercase tracking-wider font-semibold mb-0.5">Amount</p>
                            <p className="font-semibold text-zinc-800 text-xs">{grant.grant_amount_text ?? '—'}</p>
                          </div>
                          <div>
                            <p className="text-[10px] text-zinc-400 uppercase tracking-wider font-semibold mb-0.5">Readiness</p>
                            <div className="flex items-center gap-1.5">
                              <div className="flex-1 bg-zinc-200 rounded-full h-1.5 overflow-hidden">
                                <div
                                  className={`h-full rounded-full ${(grant.readiness_score ?? 0) > 75 ? 'bg-emerald-500' : (grant.readiness_score ?? 0) > 40 ? 'bg-amber-400' : 'bg-red-400'}`}
                                  style={{ width: `${grant.readiness_score ?? 0}%` }}
                                />
                              </div>
                              <span className="text-xs font-bold text-zinc-700">{grant.readiness_score ?? 0}</span>
                            </div>
                          </div>
                          <div>
                            <p className="text-[10px] text-zinc-400 uppercase tracking-wider font-semibold mb-0.5">Status</p>
                            <p className="font-semibold text-zinc-800 text-xs">{grant.applying ? '✓ Applying' : 'Not started'}</p>
                          </div>
                        </div>

                        {/* Verdict */}
                        {grant.verdict && (
                          <p className="text-xs text-zinc-500 flex gap-1.5 items-start mb-3">
                            <ChevronRight className="w-3.5 h-3.5 text-blue-400 shrink-0 mt-0.5" />
                            {grant.verdict}
                          </p>
                        )}

                        {/* Hard blockers */}
                        {grant.hard_blockers?.length > 0 && (
                          <div className="mb-3">
                            <p className="text-[10px] font-bold uppercase tracking-widest text-red-500 mb-1.5 flex items-center gap-1">
                              <AlertTriangle className="w-3 h-3" /> Hard Blockers
                            </p>
                            <div className="space-y-1">
                              {grant.hard_blockers.map((b, i) => (
                                <div key={i} className="text-xs bg-red-50 text-red-800 px-3 py-1.5 rounded-lg border border-red-100">{b}</div>
                              ))}
                            </div>
                          </div>
                        )}

                        {/* Draft preview */}
                        {grant.draft && (
                          <details className="mt-1">
                            <summary className="text-xs font-medium text-blue-600 cursor-pointer hover:text-blue-800 flex items-center gap-1 list-none">
                              <ChevronRight className="w-3.5 h-3.5" /> View draft proposal
                            </summary>
                            <div className="mt-2 p-3 bg-zinc-50 rounded-lg border border-zinc-100 text-xs text-zinc-600 leading-relaxed whitespace-pre-wrap max-h-60 overflow-y-auto">
                              {grant.draft}
                            </div>
                          </details>
                        )}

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
