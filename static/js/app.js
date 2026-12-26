/* ════════════════════════════════════════════════════════════
   BARRIBOT — app.js
   Recomanacions directament al xat. Sense APIs externes.
   ════════════════════════════════════════════════════════════ */

'use strict';

/* ── Estat global ── */
const STATE = {
  user:             localStorage.getItem('bb_user') || null,
  pref:             localStorage.getItem('bb_pref') || "M'és igual (Vi i Cervesa)",
  ultimaSorpresaId: null,
};

/* ── Texts del typing indicator ── */
const TYPING_MSGS = [
  'Avaluant el maridatge...',
  'Consultant la bodega...',
  'Seleccionant el millor vi...',
  'Preparant la recomanació...',
];
let typingInterval = null;

/* ══════════════════════════════════════════════════
   INICIALITZACIÓ
   ══════════════════════════════════════════════════ */
document.addEventListener('DOMContentLoaded', () => {
  initParticles();

  if (!STATE.user) {
    window.location.href = '/';
    return;
  }

  loadUserData();
  setupInput();
  setupSuggestions();
  setupCookTags();
  setupBudgetFilters();

  appendBotMessage(
    `Hola, **${STATE.user}**! 🍷 Soc el **Barribot**, el teu sommelier personal.\n\nExplica'm **quin plat faràs avui** i et trobaré el maridatge perfecte.\n\n*Prova amb «Avui faré carn a la brasa» o escriu «Sorprèn-me!» 🎲*`
  );
});

/* ══════════════════════════════════════════════════
   CÀRREGA DE DADES DE L'USUARI
   ══════════════════════════════════════════════════ */
async function loadUserData() {
  document.getElementById('avatar-circle').textContent = STATE.user.charAt(0).toUpperCase();
  document.getElementById('avatar-name').textContent   = STATE.user;
  document.getElementById('avatar-pref').textContent   = STATE.pref;

  try {
    const res  = await fetch(`/api/usuari?usuari=${encodeURIComponent(STATE.user)}`, { credentials: 'include' });
    const data = await res.json();
    if (data.error) return;

    STATE.pref = data.preferencia;
    document.getElementById('avatar-pref').textContent = data.preferencia;
    localStorage.setItem('bb_pref', data.preferencia);

    renderCeller(data.celler || '');
    renderHistory(data.historial || []);
    document.getElementById('celler-textarea').value = data.celler || '';
  } catch (e) {
    console.warn('No s\'han pogut carregar les dades:', e);
  }
}

/* ── Celler ── */
function renderCeller(text) {
  const list = document.getElementById('celler-list');
  const ampolles = text
    ? text.split(/[,.\n;]+/).map(s => s.trim()).filter(s => s.length > 2)
    : [];
  list.innerHTML = ampolles.length
    ? ampolles.map(a => `<span class="bottle-badge">🍾 ${a}</span>`).join('')
    : '<span class="bottle-empty">Cap ampolla registrada.</span>';
}

function toggleEditCeller() {
  document.getElementById('edit-celler-wrap').classList.toggle('open');
}

async function saveCeller() {
  const nou = document.getElementById('celler-textarea').value.trim();
  try {
    await fetch('/api/celler', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify({ usuari: STATE.user, celler: nou }),
    });
    renderCeller(nou);
    document.getElementById('edit-celler-wrap').classList.remove('open');
    showToast('🍾 Celler actualitzat!');
  } catch (e) { showToast('Error en guardar el celler.'); }
}

/* ── Historial ── */
function renderHistory(historial) {
  const list = document.getElementById('history-list');
  if (!historial.length) {
    list.innerHTML = '<span class="history-empty">Encara no tens maridatges guardats.</span>';
    return;
  }
  list.innerHTML = historial.map(e => {
    const emoji = e.tipus === 'Cervesa' ? '🍺' : '🍷';
    return `
<div class="history-item" onclick="openModal(${JSON.stringify(e).replace(/"/g,'&quot;')})">
  <div class="history-item-name">${emoji} ${escapeHtml(e.beguda || '—')}</div>
  <div class="history-item-sub">${escapeHtml(e.plat || '—')} · ${e.data || ''}</div>
</div>`;
  }).join('');
}

function logout() {
  localStorage.removeItem('bb_user');
  localStorage.removeItem('bb_pref');
  window.location.href = '/';
}

/* ══════════════════════════════════════════════════
   CHAT — ENVIAR MISSATGE
   ══════════════════════════════════════════════════ */
function setupInput() {
  const input = document.getElementById('chat-input');
  const btn   = document.getElementById('btn-send');

  input.addEventListener('input', () => {
    input.style.height = 'auto';
    input.style.height = Math.min(input.scrollHeight, 120) + 'px';
  });

  btn.addEventListener('click', sendMessage);
  input.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); }
  });
}

async function sendMessage() {
  const input = document.getElementById('chat-input');
  const text  = input.value.trim();
  if (!text) return;

  input.value = ''; input.style.height = 'auto';
  document.getElementById('btn-send').disabled = true;

  appendUserMessage(text);
  showTyping();

  try {
    const res  = await fetch('/api/chat', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify({
        missatge:           text,
        usuari:             STATE.user,
        ultima_sorpresa_id: STATE.ultimaSorpresaId,
      }),
    });
    const data = await res.json();
    hideTyping();
    handleResponse(data);
  } catch (e) {
    hideTyping();
    appendBotMessage('⚠️ Error de connexió. Comprova que Flask estigui actiu.');
  } finally {
    document.getElementById('btn-send').disabled = false;
    document.getElementById('chat-input').focus();
  }
}

/* ── Processa resposta ── */
function handleResponse(data) {
  if (data.error) { appendBotMessage(`❌ ${data.error}`); return; }

  // Missatge de text del bot
  if (data.resposta) appendBotMessage(data.resposta);

  // DO boost aplicat
  if (data.tags_origen?.length) {
    const noms = data.tags_origen.map(t => t.replace('_', ' ')).join(', ');
    appendBotMessage(`📍 *Aplicant boost per zona: ${noms}*`);
  }

  // Anti-repetició sorpresa
  if (data.ultima_sorpresa_id) STATE.ultimaSorpresaId = data.ultima_sorpresa_id;

  // Recomanacions directament al xat
  if (data.recomanacions?.length) {
    appendRecommendations(data.recomanacions, {
      cellerMatch: data.celler_match,
      esSorpresa:  data.es_sorpresa,
    });
  }

  setTimeout(loadUserData, 700);
}

/* ══════════════════════════════════════════════════
   RECOMANACIONS DIRECTAMENT AL XAT
   ══════════════════════════════════════════════════ */
function appendRecommendations(recs, { cellerMatch = null, esSorpresa = false } = {}) {
  const wrap = document.createElement('div');
  wrap.className = 'msg bot';

  const avatar = document.createElement('div');
  avatar.className = 'msg-avatar';
  avatar.textContent = '🍷';

  const body = document.createElement('div');
  body.className = 'msg-bubble recs-bubble';

  // Millor opció
  const titleEl = document.createElement('div');
  titleEl.className = 'recs-title';
  titleEl.textContent = esSorpresa ? '✨ Recomanació especial' : '🥇 Millor opció';
  body.appendChild(titleEl);
  body.appendChild(buildCardEl(recs[0], true, cellerMatch));

  // Alternatives
  if (recs.length > 1) {
    const altTitle = document.createElement('div');
    altTitle.className = 'recs-alt-title';
    altTitle.textContent = 'Altres opcions';
    body.appendChild(altTitle);
    recs.slice(1).forEach(rec => body.appendChild(buildCardEl(rec, false, cellerMatch)));
  }

  wrap.appendChild(avatar);
  wrap.appendChild(body);
  document.getElementById('messages').appendChild(wrap);
  scrollMessages();
}

/* ── Construir element d'una targeta ── */
function buildCardEl(rec, isPrimary, cellerMatch = null) {
  const esCeller = cellerMatch && rec.nom === cellerMatch;
  const color    = colorForTipus(rec.tipus, rec.tipus_beguda);
  const flag     = banderaFor(rec.do);
  const compat   = rec.compatibilitat || 0;
  const compatC  = compatColor(compat);
  const pressBadge = rec.pressupost === 'alt' ? '💎 Premium' : '💰 Econòmic';
  const emoji    = rec.tipus_beguda === 'Cervesa' ? '🍺' : '🍷';
  const doLine   = rec.do
    ? `<span class="meta-item">📍 ${flag} ${escapeHtml(rec.do)}</span>` : '';
  const raimLine = rec.raim?.length
    ? `<span class="meta-item">🍇 ${escapeHtml(rec.raim.slice(0,2).join(', '))}</span>` : '';
  const subParts = [rec.do, rec.raim?.slice(0,1).join('')].filter(Boolean);
  const cellerBadge = esCeller
    ? `<span class="celler-card-badge">🍾 Al teu celler</span>` : '';

  const el = document.createElement('div');
  el.className = `bev-card ${isPrimary ? 'primary-card' : 'alt-card'}${esCeller ? ' celler-card' : ''}`;
  el.innerHTML = `
    <div class="card-band" style="background:${esCeller ? '#C9A84C' : color}"></div>
    <div class="card-header">
      <div>
        <div class="card-name">${isPrimary ? '🥇 ' : ''}${escapeHtml(rec.nom)}</div>
        <div class="card-sub">${escapeHtml(subParts.join(' · '))}</div>
      </div>
      <div class="card-badges">
        ${cellerBadge}
        <span class="card-badge" style="background:${color}">${emoji} ${escapeHtml(rec.tipus || rec.tipus_beguda)}</span>
      </div>
    </div>
    <div class="card-body">
      <div class="card-desc">${escapeHtml(rec.caracteristiques || '')}</div>
      <div class="card-meta">${doLine}${raimLine}<span class="meta-item">${pressBadge}</span></div>
      <div class="card-reasoning">💡 ${escapeHtml(rec.raonament || '')}</div>
      <div class="compat-label">Compatibilitat: <strong style="color:${compatC}">${compat}%</strong></div>
      <div class="compat-track">
        <div class="compat-fill" style="width:0%;background:${compatC}" data-pct="${compat}"></div>
      </div>
    </div>`;

  // Animar barra
  requestAnimationFrame(() => {
    setTimeout(() => {
      const bar = el.querySelector('.compat-fill');
      if (bar) bar.style.width = compat + '%';
    }, 120);
  });

  return el;
}

/* ══════════════════════════════════════════════════
   MISSATGES
   ══════════════════════════════════════════════════ */
function appendUserMessage(text) {
  const el = document.createElement('div');
  el.className = 'msg user';
  el.innerHTML = `<div class="msg-avatar">👤</div><div class="msg-bubble">${escapeHtml(text)}</div>`;
  document.getElementById('messages').appendChild(el);
  scrollMessages();
}

function appendBotMessage(text) {
  const el = document.createElement('div');
  el.className = 'msg bot';
  el.innerHTML = `<div class="msg-avatar">🍷</div><div class="msg-bubble">${mdToHtml(text)}</div>`;
  document.getElementById('messages').appendChild(el);
  scrollMessages();
}

function scrollMessages() {
  const box = document.getElementById('messages');
  box.scrollTo({ top: box.scrollHeight, behavior: 'smooth' });
}

/* ── Typing indicator ── */
function showTyping() {
  const el = document.createElement('div');
  el.id = 'typing-indicator'; el.className = 'msg bot typing-wrap';
  let idx = 0;
  el.innerHTML = `
    <div class="msg-avatar">🍷</div>
    <div class="typing-bubble">
      <div class="typing-dots"><span></span><span></span><span></span></div>
      <span class="typing-text" id="typing-text">${TYPING_MSGS[0]}</span>
    </div>`;
  document.getElementById('messages').appendChild(el);
  scrollMessages();
  typingInterval = setInterval(() => {
    idx = (idx + 1) % TYPING_MSGS.length;
    const t = document.getElementById('typing-text');
    if (t) t.textContent = TYPING_MSGS[idx];
  }, 820);
}

function hideTyping() {
  clearInterval(typingInterval);
  const el = document.getElementById('typing-indicator');
  if (el) el.remove();
}

/* ══════════════════════════════════════════════════
   SUGGESTIONS + COOK TAGS + BUDGET FILTERS
   Tots afegeixen al camp d'input sense enviar.
   ══════════════════════════════════════════════════ */
function _appendToInput(text) {
  const input = document.getElementById('chat-input');
  const cur   = input.value.trim();
  input.value = cur ? `${cur}, ${text}` : text;
  input.dispatchEvent(new Event('input'));
  input.focus();
}

function setupSuggestions() {
  document.querySelectorAll('.chip').forEach(chip => {
    chip.addEventListener('click', () => _appendToInput(chip.dataset.text));
  });
}

function setupCookTags() {
  document.querySelectorAll('.btn-cook').forEach(btn => {
    btn.addEventListener('click', () => _appendToInput(btn.dataset.cook));
  });
}

function setupBudgetFilters() {
  document.querySelectorAll('.btn-budget').forEach(btn => {
    btn.addEventListener('click', () => _appendToInput(btn.dataset.budget));
  });
}

/* ══════════════════════════════════════════════════
   MODAL (historial)
   ══════════════════════════════════════════════════ */
function openModal(entry) {
  const emoji = entry.tipus === 'Cervesa' ? '🍺' : '🍷';
  document.getElementById('modal-title').textContent = `${emoji} ${entry.beguda || '—'}`;
  document.getElementById('modal-meta').innerHTML = `
    <span>🍽️ Maridatge amb: <strong>${escapeHtml(entry.plat || '—')}</strong></span>
    <span style="margin-top:6px;color:var(--text-muted);font-size:12px">📅 ${entry.data || '—'} · ${entry.tipus || '—'}</span>`;
  document.getElementById('modal-overlay').classList.add('open');
}

function closeModal(e) {
  if (!e || e.target === document.getElementById('modal-overlay') || !e.target) {
    document.getElementById('modal-overlay').classList.remove('open');
  }
}

/* ══════════════════════════════════════════════════
   PARTÍCULES
   ══════════════════════════════════════════════════ */
function initParticles() {
  const cv = document.getElementById('canvas-bg');
  if (!cv) return;
  const cx = cv.getContext('2d');
  let pts  = [];

  function resize() { cv.width = innerWidth; cv.height = innerHeight; }
  resize();
  window.addEventListener('resize', resize);

  function newPt() {
    return { x: Math.random()*cv.width, y: cv.height+60, r: Math.random()*2+.5,
             vx: (Math.random()-.5)*.3, vy: -(Math.random()*.5+.2),
             a: Math.random()*.08+.015, c: Math.random()<.6 ? '201,168,76':'139,0,0' };
  }
  for (let i=0;i<55;i++){const p=newPt();p.y=Math.random()*cv.height;pts.push(p);}

  (function tick() {
    cx.clearRect(0,0,cv.width,cv.height);
    pts.forEach((p,i) => {
      p.x+=p.vx; p.y+=p.vy;
      if(p.y<-20) pts[i]=newPt();
      cx.beginPath(); cx.arc(p.x,p.y,p.r,0,Math.PI*2);
      cx.fillStyle=`rgba(${p.c},${p.a})`; cx.fill();
    });
    requestAnimationFrame(tick);
  })();
}

/* ══════════════════════════════════════════════════
   HELPERS
   ══════════════════════════════════════════════════ */
function normalitzar(s) {
  return (s||'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');
}

function colorForTipus(tipus, tipusBeguda) {
  if (tipusBeguda === 'Cervesa') return '#D4690A';
  const t = normalitzar(tipus);
  if (t.includes('negre'))  return '#8B0000';
  if (t.includes('rosat'))  return '#D63090';
  if (t.includes('escumos')||t.includes('cava')||t.includes('champagne')||t.includes('corpinnat')) return '#1A9E6A';
  if (t.includes('dolc')||t.includes('fort')||t.includes('natural')) return '#7B2FBE';
  if (t.includes('blanc'))  return '#9A7B00';
  return '#8B0000';
}

function banderaFor(doStr) {
  if (!doStr) return '';
  const d = normalitzar(doStr);
  if (['rioja','ribera','priorat','penedes','rias baixas','navarra','emporda','montsant','rueda','bierzo','jerez','cava','corpinnat'].some(x=>d.includes(x))) return '🇪🇸';
  if (['champagne','bourgogne','chablis','medoc','provence','alsace','bordeaux'].some(x=>d.includes(x))) return '🇫🇷';
  if (['chianti','barolo','brunello','moscato'].some(x=>d.includes(x))) return '🇮🇹';
  if (['porto','douro','alentejo','vinho verde'].some(x=>d.includes(x))) return '🇵🇹';
  return '';
}

function compatColor(pct) {
  if (pct >= 80) return '#4CAF50';
  if (pct >= 50) return '#FF9800';
  return '#F44336';
}

function escapeHtml(str) {
  return String(str||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function mdToHtml(text) {
  return escapeHtml(text)
    .replace(/\*\*(.+?)\*\*/g,'<strong>$1</strong>')
    .replace(/\*(.+?)\*/g,'<em>$1</em>')
    .replace(/\n/g,'<br>');
}

let toastTimer = null;
function showToast(msg, ms = 2800) {
  let t = document.querySelector('.toast');
  if (t) t.remove();
  clearTimeout(toastTimer);
  t = document.createElement('div');
  t.className = 'toast'; t.textContent = msg;
  document.body.appendChild(t);
  toastTimer = setTimeout(() => t?.remove(), ms);
}
