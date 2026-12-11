fetch('/api/admin/usage').then((r) => {
  if (r.status === 403 || r.status === 401) { window.location.href = '/'; throw new Error('no'); }
  return r.json();
}).then((data) => {
  const stats = document.getElementById('stats');
  for (const [label, value] of [
    ['accounts', data.users],
    ['guest sessions', data.guests],
    ['active sessions', data.active_sessions],
    ['questions', data.questions],
    ['refusals', data.refusals],
    ['refusal rate', (data.refusal_rate * 100).toFixed(0) + '%'],
  ]) {
    const card = document.createElement('div');
    card.className = 'stat';
    const b = document.createElement('b');
    b.textContent = value;
    const span = document.createElement('span');
    span.textContent = label;
    card.append(b, span);
    stats.appendChild(card);
  }
  const body = document.querySelector('#perday tbody');
  for (const row of data.per_day) {
    const tr = document.createElement('tr');
    const a = document.createElement('td'); a.textContent = row.day;
    const b = document.createElement('td'); b.textContent = row.questions;
    tr.append(a, b);
    body.appendChild(tr);
  }
  const recent = document.getElementById('recent');
  for (const q of data.recent_questions) {
    const li = document.createElement('li');
    li.textContent = q;
    recent.appendChild(li);
  }
}).catch(() => {});
