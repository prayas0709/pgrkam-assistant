const form = document.getElementById('auth-form');
const error = document.getElementById('auth-error');
const submit = document.getElementById('submit');
let mode = 'login';

function setMode(next) {
  mode = next;
  document.getElementById('tab-login').classList.toggle('on', next === 'login');
  document.getElementById('tab-signup').classList.toggle('on', next === 'signup');
  submit.textContent = next === 'login' ? 'Sign in' : 'Create account';
  error.textContent = '';
}

document.getElementById('tab-login').onclick = () => setMode('login');
document.getElementById('tab-signup').onclick = () => setMode('signup');

async function post(url, body) {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body || {}),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'something went wrong');
  return data;
}

form.onsubmit = async (event) => {
  event.preventDefault();
  error.textContent = '';
  submit.disabled = true;
  try {
    const payload = {
      email: document.getElementById('email').value.trim(),
      password: document.getElementById('password').value,
    };
    await post(mode === 'login' ? '/api/auth/login' : '/api/auth/signup', payload);
    window.location.href = '/app';
  } catch (err) {
    error.textContent = err.message;
  } finally {
    submit.disabled = false;
  }
};

document.getElementById('guest').onclick = async () => {
  error.textContent = '';
  try {
    await post('/api/guest');
    window.location.href = '/app';
  } catch (err) {
    error.textContent = err.message;
  }
};

fetch('/api/corpus').then((r) => r.json()).then((data) => {
  const box = document.getElementById('corpus-chips');
  const items = [
    ...data.listings.slice(0, 6).map((l) => l.title),
    ...data.rules.map((r) => r.title),
  ];
  for (const label of items) {
    const chip = document.createElement('span');
    chip.className = 'chip';
    chip.textContent = label;
    box.appendChild(chip);
  }
});
