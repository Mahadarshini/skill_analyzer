/* ═══════════════════════════════════════════════════════════════════════ */
/* DeveloperDNA AI — Dashboard Logic                                      */
/* ═══════════════════════════════════════════════════════════════════════ */

const COLORS = ['#6366f1','#22d3ee','#f472b6','#10b981','#f59e0b','#8b5cf6','#ef4444','#06b6d4'];

// ── State ──────────────────────────────────────────────────────────────────
let students = [];
let currentId = null;

// ── DOM refs ───────────────────────────────────────────────────────────────
const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);

const sidebar = $('#sidebar');
const searchInput = $('#search');
const studentList = $('#student-list');
const emptyState = $('#empty-state');
const loadingState = $('#loading-state');
const dashboard = $('#dashboard');
const loadingText = $('#loading-text');

// ── Init ───────────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', init);

async function init() {
  // Mobile sidebar toggle
  $('#sidebar-toggle').addEventListener('click', () => sidebar.classList.toggle('open'));

  // Search
  searchInput.addEventListener('input', () => filterStudents(searchInput.value));

  // Actions
  $('#btn-regenerate').addEventListener('click', regenerate);
  $('#btn-analyze-all').addEventListener('click', analyzeAll);

  await loadStudents();
}

// ── Data loading ───────────────────────────────────────────────────────────
async function loadStudents() {
  try {
    const resp = await fetch('/api/students');
    students = await resp.json();
    renderSidebar(students);
    if (students.length > 0) {
      selectStudent(students[0].id);
    }
  } catch (e) {
    studentList.innerHTML = '<div class="text-center text-red-400 text-sm py-8">Failed to load students</div>';
  }
}

function filterStudents(query) {
  const q = query.toLowerCase().trim();
  const filtered = q ? students.filter(s => s.name.toLowerCase().includes(q)) : students;
  renderSidebar(filtered);
}

// ── Sidebar rendering ──────────────────────────────────────────────────────
function renderSidebar(list) {
  if (!list.length) {
    studentList.innerHTML = '<div class="text-center text-gray-400 text-sm py-8">No students found</div>';
    return;
  }

  const avatarColors = ['#6366f1','#22d3ee','#f472b6','#10b981','#f59e0b','#8b5cf6','#ef4444','#ec4899','#14b8a6','#84cc16','#f97316','#6366f1'];

  studentList.innerHTML = list.map((s, i) => {
    const initials = s.name.split(' ').map(w => w[0]).join('').slice(0, 2).toUpperCase();
    const color = avatarColors[i % avatarColors.length];
    const score = s.overall_score;
    const scoreColor = score >= 70 ? '#10b981' : score >= 50 ? '#f59e0b' : '#ef4444';
    const scoreRing = score !== null ? `background: conic-gradient(${scoreColor} ${score * 3.6}deg, #f3f4f6 ${score * 3.6}deg);` : '';
    const platforms = [s.github ? 'GH' : null, s.leetcode ? 'LC' : null, s.kaggle ? 'KG' : null, s.hackerrank ? 'HR' : null, s.geeksforgeeks ? 'GFG' : null].filter(Boolean).join(' ');

    return `
      <div class="student-item ${s.id === currentId ? 'active' : ''}" data-id="${s.id}" onclick="selectStudent('${s.id}')">
        <div class="student-avatar" style="background:${color}">${initials}</div>
        <div class="student-info">
          <div class="student-name">${esc(s.name)}</div>
          <div class="student-meta">
            <span>${platforms}</span>
            ${s.report_ready ? '<span class="text-green-500">&#9679; Ready</span>' : '<span class="text-gray-300">&#9679; Pending</span>'}
          </div>
        </div>
        ${score !== null ? `
          <div class="student-score-badge" style="background:${scoreRing}">
            <span style="font-size:10px;color:${scoreColor}">${score}</span>
          </div>
        ` : '<div class="student-score-badge" style="background:#f3f4f6"><span style="font-size:10px;color:#9ca3af">--</span></div>'}
      </div>
    `;
  }).join('');
}

// ── Select student ─────────────────────────────────────────────────────────
async function selectStudent(id) {
  if (currentId === id && !dashboard.classList.contains('hidden')) return;
  currentId = id;

  // Update sidebar active state
  $$('.student-item').forEach(el => el.classList.toggle('active', el.dataset.id === id));

  // Show loading
  emptyState.classList.add('hidden');
  dashboard.classList.add('hidden');
  loadingState.classList.remove('hidden');
  loadingText.textContent = 'Fetching student report...';

  try {
    const resp = await fetch(`/api/students/${id}`);
    if (!resp.ok) {
      const err = await resp.json();
      throw new Error(err.detail || 'Failed to load report');
    }
    const data = await resp.json();
    loadingText.textContent = 'Rendering dashboard...';
    renderDashboard(data);
    loadingState.classList.add('hidden');
    dashboard.classList.remove('hidden');

    // Close mobile sidebar
    sidebar.classList.remove('open');
  } catch (e) {
    loadingState.classList.add('hidden');
    emptyState.classList.remove('hidden');
    emptyState.innerHTML = `<div class="text-center text-red-500"><p class="font-semibold mb-1">Error</p><p class="text-sm">${esc(e.message)}</p></div>`;
  }
}

// ── Dashboard rendering ────────────────────────────────────────────────────
function renderDashboard(data) {
  const { student, summary, ai, warnings, html_url, pdf_url } = data;
  const gh = summary.github;
  const lc = summary.leetcode;
  const kg = summary.kaggle;
  const hr = summary.hackerrank;
  const gfg = summary.geeksforgeeks;

  // Header
  const initials = student.name.split(' ').map(w => w[0]).join('').slice(0, 2).toUpperCase();
  $('#avatar').textContent = initials;
  $('#student-name').textContent = student.name;

  // Readiness badge
  const readiness = ai.interview_readiness || {};
  const readinessLevel = readiness.level || 'Junior Ready';
  const readinessClass = readinessLevel.toLowerCase().includes('intern') ? 'readiness-intern'
    : readinessLevel.toLowerCase().includes('senior') ? 'readiness-senior'
    : readinessLevel.toLowerCase().includes('mid') ? 'readiness-mid'
    : 'readiness-junior';
  $('#readiness-badge').className = `px-2.5 py-0.5 rounded-full text-xs font-semibold ${readinessClass}`;
  $('#readiness-badge').textContent = readinessLevel;

  // Last updated
  if (student.last_updated) {
    const d = new Date(student.last_updated);
    $('#last-updated').textContent = `Updated ${d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}`;
  }

  // PDF link
  if (pdf_url) $('#btn-pdf').href = pdf_url;

  // Warnings
  const existingWarnings = dashboard.querySelector('.warning-box');
  if (existingWarnings) existingWarnings.remove();
  if (warnings && warnings.length) {
    const wDiv = document.createElement('div');
    wDiv.className = 'warning-box';
    wDiv.innerHTML = `<strong>Data notes:</strong> ${warnings.map(w => esc(w)).join(' &middot; ')}`;
    dashboard.querySelector('#score-cards').before(wDiv);
  }

  // Score cards
  const scoreData = [
    { value: ai.overall_engineering_score?.value ?? '--', label: 'Overall Score', color: '#6366f1' },
    { value: gh ? gh.original_repos : 0, label: 'Original Repos', color: '#22d3ee' },
    { value: lc ? lc.total_solved : 0, label: 'LC Solved', color: '#10b981' },
    { value: hr ? hr.total_solved : 0, label: 'HR Solved', color: '#f472b6' },
    { value: gfg ? gfg.problems_solved : 0, label: 'GFG Solved', color: '#f59e0b' },
    { value: kg ? (kg.dataset_count + kg.kernel_count) : 0, label: 'Kaggle Assets', color: '#8b5cf6' },
    { value: readinessLevel.split(' ')[0], label: 'Readiness', color: '#ef4444' },
  ];
  $('#score-cards').innerHTML = scoreData.map(s => `
    <div class="stat-card">
      <div class="stat-value" style="color:${s.color}">${s.value}</div>
      <div class="stat-label">${s.label}</div>
    </div>
  `).join('');

  // Executive summary
  $('#exec-summary').textContent = ai.executive_summary || 'No summary available.';

  // Skill bars
  const skills = ai.skill_scores || [];
  $('#skill-bars').innerHTML = skills.length ? skills.map((s, i) => {
    const colorClass = s.value >= 70 ? 'green' : s.value >= 50 ? 'blue' : s.value >= 30 ? 'amber' : 'red';
    return `
      <div class="skill-row">
        <div class="skill-name">${esc(s.name)}</div>
        <div class="skill-bar">
          <div class="progress-bar">
            <div class="progress-fill ${colorClass}" style="width:${s.value}%"></div>
          </div>
        </div>
        <div class="skill-value">${s.value}</div>
      </div>
    `;
  }).join('') : '<div class="text-sm text-gray-400">No skill data</div>';

  // GitHub stats
  if (gh) {
    $('#github-stats').innerHTML = [
      { v: gh.total_stars, l: 'Stars', c: '#f59e0b' },
      { v: gh.total_forks, l: 'Forks', c: '#6366f1' },
      { v: gh.years_active?.length || 0, l: 'Years Active', c: '#10b981' },
      { v: Object.keys(gh.repo_maturity || {}).filter(k => k === 'Production-grade').length, l: 'Prod Repos', c: '#22d3ee' },
    ].map(s => `<div class="stat-card"><div class="stat-value" style="color:${s.c}">${s.v}</div><div class="stat-label">${s.l}</div></div>`).join('');

    let ghDetails = '';
    if (gh.top_languages?.length) {
      ghDetails += `<div><span class="text-xs font-medium text-gray-500 uppercase">Languages:</span><div class="flex flex-wrap gap-1 mt-1">${gh.top_languages.slice(0, 6).map(l => `<span class="tag tag-blue">${esc(l)}</span>`).join('')}</div></div>`;
    }
    if (gh.frameworks?.length) {
      ghDetails += `<div><span class="text-xs font-medium text-gray-500 uppercase">Frameworks:</span><div class="flex flex-wrap gap-1 mt-1">${gh.frameworks.slice(0, 8).map(f => `<span class="tag tag-purple">${esc(f)}</span>`).join('')}</div></div>`;
    }
    if (gh.years_active?.length) {
      ghDetails += `<div><span class="text-xs font-medium text-gray-500 uppercase">Years Active:</span><span class="text-sm text-gray-600 ml-2">${gh.years_active.join(', ')}</span></div>`;
    }
    if (gh.repo_maturity && Object.keys(gh.repo_maturity).length) {
      ghDetails += `<div><span class="text-xs font-medium text-gray-500 uppercase">Repo Maturity:</span><div class="flex flex-wrap gap-2 mt-1">${Object.entries(gh.repo_maturity).map(([k, v]) => `<span class="tag tag-amber">${esc(k)}: ${v}</span>`).join('')}</div></div>`;
    }
    $('#github-details').innerHTML = ghDetails;
  } else {
    $('#github-stats').innerHTML = '';
    $('#github-details').innerHTML = '<div class="text-sm text-gray-400">No GitHub data available</div>';
  }

  // LeetCode stats
  if (lc) {
    $('#leetcode-stats').innerHTML = [
      { v: lc.total_solved, l: 'Total Solved', c: '#10b981' },
      { v: lc.problems_solved?.Easy || 0, l: 'Easy', c: '#22d3ee' },
      { v: lc.problems_solved?.Medium || 0, l: 'Medium', c: '#f59e0b' },
      { v: lc.problems_solved?.Hard || 0, l: 'Hard', c: '#ef4444' },
    ].map(s => `<div class="stat-card"><div class="stat-value" style="color:${s.c}">${s.v}</div><div class="stat-label">${s.l}</div></div>`).join('');

    let lcDetails = '';
    if (lc.ranking) {
      lcDetails += `<div class="text-xs text-gray-500 mb-2">Rank: <span class="font-semibold text-gray-700">#${lc.ranking.toLocaleString()}</span></div>`;
    }
    const strong = lc.topic_strength?.strong || [];
    const weak = lc.topic_strength?.weak || [];
    const missing = lc.topic_strength?.missing || [];
    if (strong.length) {
      lcDetails += `<div><span class="text-xs font-medium text-green-600">Strong:</span><div class="flex flex-wrap gap-1 mt-1">${strong.slice(0, 6).map(t => `<span class="tag tag-green">${esc(t.topic)}</span>`).join('')}</div></div>`;
    }
    if (weak.length) {
      lcDetails += `<div><span class="text-xs font-medium text-amber-600">Weak:</span><div class="flex flex-wrap gap-1 mt-1">${weak.slice(0, 6).map(t => `<span class="tag tag-amber">${esc(t.topic)}</span>`).join('')}</div></div>`;
    }
    if (missing.length) {
      lcDetails += `<div><span class="text-xs font-medium text-red-600">Missing:</span><div class="flex flex-wrap gap-1 mt-1">${missing.slice(0, 8).map(t => `<span class="tag tag-red">${esc(t)}</span>`).join('')}</div></div>`;
    }
    $('#leetcode-details').innerHTML = lcDetails;
  } else {
    $('#leetcode-stats').innerHTML = '';
    $('#leetcode-details').innerHTML = '<div class="text-sm text-gray-400">No LeetCode data available</div>';
  }

  // Kaggle stats
  if (kg) {
    const medals = kg.medal_totals || {};
    $('#kaggle-stats').innerHTML = [
      { v: kg.dataset_count, l: 'Datasets', c: '#6366f1' },
      { v: kg.kernel_count, l: 'Notebooks', c: '#22d3ee' },
      { v: kg.competition_count, l: 'Competitions', c: '#f472b6' },
      { v: `${medals.Gold || 0}/${medals.Silver || 0}/${medals.Bronze || 0}`, l: 'G/S/B', c: '#f59e0b' },
    ].map(s => `<div class="stat-card"><div class="stat-value" style="color:${s.c}">${s.v}</div><div class="stat-label">${s.l}</div></div>`).join('');

    let kgDetails = '';
    if (kg.tier) kgDetails += `<div class="text-xs text-gray-500">Tier: <span class="font-semibold text-gray-700">${esc(kg.tier)}</span></div>`;
    if (kg.detected_ml_domains?.length) {
      kgDetails += `<div class="flex flex-wrap gap-1 mt-1">${kg.detected_ml_domains.map(d => `<span class="tag tag-purple">${esc(d)}</span>`).join('')}</div>`;
    }
    if (!kgDetails) kgDetails = '<div class="text-sm text-gray-400">Limited Kaggle data</div>';
    $('#kaggle-details').innerHTML = kgDetails;
  } else {
    $('#kaggle-stats').innerHTML = '';
    $('#kaggle-details').innerHTML = '<div class="text-sm text-gray-400 italic">No Kaggle data available</div>';
  }

  // HackerRank stats
  if (hr) {
    $('#hackerrank-stats').innerHTML = [
      { v: hr.total_solved, l: 'Total Solved', c: '#f472b6' },
      { v: hr.badges?.length || 0, l: 'Badges', c: '#6366f1' },
      { v: hr.ranking ? `#${hr.ranking.toLocaleString()}` : '--', l: 'Ranking', c: '#10b981' },
      { v: hr.streak || 0, l: 'Day Streak', c: '#f59e0b' },
    ].map(s => `<div class="stat-card"><div class="stat-value" style="color:${s.c}">${s.v}</div><div class="stat-label">${s.l}</div></div>`).join('');

    let hrDetails = '';
    if (hr.languages?.length) {
      hrDetails += `<div><span class="text-xs font-medium text-gray-500 uppercase">Languages:</span><div class="flex flex-wrap gap-1 mt-1">${hr.languages.slice(0, 6).map(l => `<span class="tag tag-purple">${esc(l)}</span>`).join('')}</div></div>`;
    }
    if (hr.badges?.length) {
      hrDetails += `<div><span class="text-xs font-medium text-gray-500 uppercase">Badges:</span><div class="flex flex-wrap gap-1 mt-1">${hr.badges.slice(0, 8).map(b => `<span class="tag tag-blue">${esc(b)}</span>`).join('')}</div></div>`;
    }
    const domains = hr.solved_by_domain || {};
    if (Object.keys(domains).length) {
      hrDetails += `<div><span class="text-xs font-medium text-gray-500 uppercase">Domains:</span><div class="flex flex-wrap gap-1 mt-1">${Object.entries(domains).slice(0, 6).map(([k, v]) => `<span class="tag tag-amber">${esc(k)}: ${v}</span>`).join('')}</div></div>`;
    }
    if (!hrDetails) hrDetails = '<div class="text-sm text-gray-400">Limited HackerRank data</div>';
    $('#hackerrank-details').innerHTML = hrDetails;
  } else {
    $('#hackerrank-stats').innerHTML = '';
    $('#hackerrank-details').innerHTML = '<div class="text-sm text-gray-400 italic">No HackerRank data available</div>';
  }

  // GeeksForGeeks stats
  if (gfg) {
    $('#gfg-stats').innerHTML = [
      { v: gfg.problems_solved, l: 'Problems Solved', c: '#f59e0b' },
      { v: gfg.coding_score, l: 'Coding Score', c: '#10b981' },
      { v: gfg.institute_rank ? `#${gfg.institute_rank.toLocaleString()}` : '--', l: 'Institute Rank', c: '#6366f1' },
      { v: gfg.streak || 0, l: 'Day Streak', c: '#f472b6' },
    ].map(s => `<div class="stat-card"><div class="stat-value" style="color:${s.c}">${s.v}</div><div class="stat-label">${s.l}</div></div>`).join('');

    let gfgDetails = '';
    if (gfg.languages?.length) {
      gfgDetails += `<div><span class="text-xs font-medium text-gray-500 uppercase">Languages:</span><div class="flex flex-wrap gap-1 mt-1">${gfg.languages.slice(0, 6).map(l => `<span class="tag tag-purple">${esc(l)}</span>`).join('')}</div></div>`;
    }
    const diff = gfg.difficulty || {};
    const diffEntries = Object.entries(diff).filter(([, v]) => v > 0);
    if (diffEntries.length) {
      gfgDetails += `<div><span class="text-xs font-medium text-gray-500 uppercase">Difficulty:</span><div class="flex flex-wrap gap-1 mt-1">${diffEntries.map(([k, v]) => `<span class="tag tag-${k === 'Hard' ? 'red' : k === 'Medium' ? 'amber' : 'green'}">${esc(k)}: ${v}</span>`).join('')}</div></div>`;
    }
    if (gfg.badges?.length) {
      gfgDetails += `<div><span class="text-xs font-medium text-gray-500 uppercase">Badges:</span><div class="flex flex-wrap gap-1 mt-1">${gfg.badges.slice(0, 8).map(b => `<span class="tag tag-blue">${esc(b)}</span>`).join('')}</div></div>`;
    }
    if (!gfgDetails) gfgDetails = '<div class="text-sm text-gray-400">Limited GFG data</div>';
    $('#gfg-details').innerHTML = gfgDetails;
  } else {
    $('#gfg-stats').innerHTML = '';
    $('#gfg-details').innerHTML = '<div class="text-sm text-gray-400 italic">No GeeksForGeeks data available</div>';
  }

  // Strengths
  const strengths = ai.strengths || [];
  $('#strengths-list').innerHTML = strengths.length
    ? `<ul class="bullet-list bullet-green">${strengths.map(s => `<li>${esc(s)}</li>`).join('')}</ul>`
    : '<div class="text-sm text-gray-400">No strengths identified</div>';

  // Weaknesses
  const weaknesses = ai.weaknesses || [];
  $('#weaknesses-list').innerHTML = weaknesses.length
    ? `<ul class="bullet-list bullet-red">${weaknesses.map(w => `<li>${esc(w)}</li>`).join('')}</ul>`
    : '<div class="text-sm text-gray-400">No weaknesses identified</div>';

  // Career fit
  const careers = ai.career_predictions || [];
  $('#career-fit').innerHTML = careers.length ? careers.map(c => `
    <div class="career-bar-row">
      <div class="career-role">${esc(c.role)}</div>
      <div class="career-bar">
        <div class="career-fill" style="width:${c.fit_score}%">
          <span class="career-score">${c.fit_score}%</span>
        </div>
      </div>
      <div class="career-reason">${esc(c.reason || '')}</div>
    </div>
  `).join('') : '<div class="text-sm text-gray-400">No career predictions</div>';

  // Learning roadmap
  const roadmap = ai.learning_roadmap || [];
  $('#roadmap').innerHTML = roadmap.length ? roadmap.map((r, i) => {
    const priClass = r.priority === 'High' ? 'tag-red' : r.priority === 'Medium' ? 'tag-amber' : 'tag-green';
    return `
      <div class="roadmap-row">
        <div class="w-6 h-6 rounded-full bg-brand-100 text-brand-700 flex items-center justify-center text-xs font-bold flex-shrink-0">${i + 1}</div>
        <div class="flex-1">
          <div class="flex items-center gap-2">
            <span class="text-sm font-medium text-gray-800">${esc(r.skill)}</span>
            <span class="tag ${priClass}">${r.priority}</span>
          </div>
          <div class="text-xs text-gray-500 mt-0.5">${esc(r.why || '')} &middot; ~${r.estimated_weeks || '?'} weeks</div>
        </div>
      </div>
    `;
  }).join('') : '<div class="text-sm text-gray-400">No roadmap generated</div>';

  // Recruiter summary
  const recruitParts = [];
  recruitParts.push(ai.executive_summary || '');
  if (readinessLevel) recruitParts.push(`Interview readiness: ${readinessLevel}.`);
  if (careers.length) recruitParts.push(`Best fit: ${careers[0].role} (${careers[0].fit_score}%).`);
  if (strengths.length) recruitParts.push(`Key strengths: ${strengths.slice(0, 2).join('; ')}.`);
  $('#recruiter-summary').textContent = recruitParts.filter(Boolean).join(' ');

  // Notable repos
  const repos = gh?.top_repos || [];
  $('#repos').innerHTML = repos.length ? repos.map(r => `
    <div class="repo-card">
      <div class="repo-card-title">${esc(r.name)} <span class="tag tag-amber ml-1">${esc(r.maturity || '')}</span></div>
      <div class="repo-card-meta">${r.lang || '--'} &middot; ${r.stars || 0}&#9733; &middot; ${r.forks || 0} forks${r.topics?.length ? ' &middot; ' + r.topics.slice(0, 3).map(t => esc(t)).join(', ') : ''}</div>
    </div>
  `).join('') : '<div class="text-sm text-gray-400">No repository data</div>';
}

// ── Actions ────────────────────────────────────────────────────────────────
async function regenerate() {
  if (!currentId) return;
  loadingState.classList.remove('hidden');
  dashboard.classList.add('hidden');
  loadingText.textContent = 'Regenerating analysis (this may take 20-60 seconds)...';

  try {
    const resp = await fetch(`/api/students/${currentId}/regenerate`, { method: 'POST' });
    if (!resp.ok) {
      const err = await resp.json();
      throw new Error(err.detail || 'Regeneration failed');
    }
    const data = await resp.json();
    renderDashboard(data);
    loadingState.classList.add('hidden');
    dashboard.classList.remove('hidden');
    // Refresh sidebar scores
    await loadStudents();
  } catch (e) {
    loadingState.classList.add('hidden');
    dashboard.classList.remove('hidden');
    alert('Regeneration failed: ' + e.message);
  }
}

async function analyzeAll() {
  const btn = $('#btn-analyze-all');
  btn.disabled = true;
  btn.textContent = 'Analyzing...';

  for (const s of students) {
    if (s.report_ready) continue;
    try {
      selectStudent(s.id);
      await fetch(`/api/students/${s.id}`, { method: 'GET' });
    } catch (e) {
      console.error(`Failed for ${s.name}:`, e);
    }
  }

  await loadStudents();
  btn.disabled = false;
  btn.textContent = 'Analyze All';
}

// ── Helpers ────────────────────────────────────────────────────────────────
function esc(str) {
  if (!str) return '';
  const div = document.createElement('div');
  div.textContent = String(str);
  return div.innerHTML;
}
