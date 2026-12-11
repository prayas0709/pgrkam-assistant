const log = document.getElementById('log');
const count = document.getElementById('count');
const samples = document.getElementById('samples');
let asked = 0;

const SAMPLES = [
  'what can I apply for with 12th pass?',
  'staff nurse eligibility',
  'age relaxation for SC candidates',
  'what is the application fee?',
  'how do I apply?',
  'physical standards for police posts',
  'what is the salary?',
];

function turn(role, text) {
  const wrap = document.createElement('div');
  wrap.className = 'turn ' + (role === 'user' ? 'user' : 'bot');
  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  bubble.textContent = text;
  wrap.appendChild(bubble);
  log.appendChild(wrap);
  log.scrollTop = log.scrollHeight;
  return wrap;
}

function addCitations(wrap, citations) {
  if (!citations || !citations.length) return;
  const row = document.createElement('div');
  row.className = 'cites';
  for (const cite of citations) {
    const chip = document.createElement('span');
    chip.className = 'cite';
    chip.textContent = cite.id + ' · ' + cite.title;
    row.appendChild(chip);
  }
  wrap.appendChild(row);
}

async function ask(text) {
  turn('user', text);
  asked += 1;
  count.textContent = asked + (asked === 1 ? ' question' : ' questions');
  const res = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message: text }),
  });
  if (res.status === 401) { window.location.href = '/'; return; }
  const data = await res.json();
  const wrap = turn('assistant', data.answer);
  if (data.refused) wrap.classList.add('refused');
  addCitations(wrap, data.citations);
}

document.getElementById('composer').onsubmit = async (event) => {
  event.preventDefault();
  const input = document.getElementById('message');
  const text = input.value.trim();
  if (!text) return;
  input.value = '';
  await ask(text);
};

fetch('/api/me').then((r) => {
  if (r.status === 401) { window.location.href = '/'; throw new Error('signed out'); }
  return r.json();
}).then((me) => {
  document.querySelector('#who b').textContent = me.email || 'Guest session';
  document.getElementById('who-kind').textContent = me.kind === 'guest'
    ? 'no account, 3 hour session' : (me.is_admin ? 'signed in · admin' : 'signed in');
  if (me.kind === 'guest') document.getElementById('signin-link').hidden = false;
  if (me.is_admin) document.getElementById('admin-link').hidden = false;
}).catch(() => {});

fetch('/api/history').then((r) => r.json()).then((data) => {
  for (const message of data.messages) {
    const wrap = turn(message.role, message.content);
    if (message.refused) wrap.classList.add('refused');
    addCitations(wrap, message.citations);
    if (message.role === 'user') asked += 1;
  }
  count.textContent = asked + (asked === 1 ? ' question' : ' questions');
}).catch(() => {});

document.getElementById('logout').onclick = async () => {
  await fetch('/api/auth/logout', { method: 'POST' });
  window.location.href = '/';
};

for (const text of SAMPLES) {
  const chip = document.createElement('button');
  chip.type = 'button';
  chip.className = 'chip click';
  chip.textContent = text;
  chip.onclick = () => ask(text);
  samples.appendChild(chip);
}
